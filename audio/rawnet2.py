"""RawNet2 inference (ASVspoof 2019 LA), selected through data/runs/audio_active.json.

The run folder holds epoch_96.pth, model.py (the unmodified ASVspoof 2021
RawNet2 baseline), training_summary.json and threshold.json.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np

from ml.common import configure_torch
from .dataset import sha256_file
from .features import SAMPLE_RATE

MODEL_TYPE = "rawnet2"
FEATURE_VERSION = "raw-waveform-64600-v1"
SEGMENT = 64600  # about 4 seconds, the input length used in training
BATCH = 4
LIVE_BATCH = 1  # sections scored between two live updates in the app


def model_config():
    """Values from model_config_RawNet.yaml. Built fresh: RawNet edits its own config."""
    return {"nb_samp": SEGMENT, "first_conv": 1024, "in_channels": 1,
            "filts": [20, [20, 20], [20, 128], [128, 128]], "blocks": [2, 4],
            "nb_fc_node": 1024, "gru_node": 1024, "nb_gru_layer": 3, "nb_classes": 2}


def read_threshold(run):
    value = json.loads((Path(run) / "threshold.json").read_text(encoding="utf-8"))
    threshold = float(value["threshold"])
    if not np.isfinite(threshold) or not 0 < threshold < 1:
        raise ValueError("Invalid RawNet2 decision threshold.")
    return threshold, str(value.get("selected_on", "not recorded"))


def load_rawnet2(run, summary, threads=2):
    """Verify the weights and model code, then build the network on the CPU."""
    run = Path(run)
    checkpoint, code = run / summary["checkpoint_file"], run / "model.py"
    if sha256_file(checkpoint) != summary["checkpoint_sha256"]:
        raise ValueError("RawNet2 checkpoint checksum mismatch.")
    if sha256_file(code) != summary["model_code_sha256"]:
        raise ValueError("RawNet2 model.py checksum mismatch.")
    threshold, source = read_threshold(run)
    torch = configure_torch(threads)
    spec = importlib.util.spec_from_file_location("deep_forensics_rawnet2", code)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    network = module.RawNet(model_config(), "cpu")
    network.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=True), strict=True)
    network.eval()
    return {"network": network, "threshold": threshold, "threshold_source": source}


def split_segments(samples, repeat=True):
    """Cut 64,600-sample windows. Repeat short clips, as the RawNet2 training code did."""
    segments = []
    for start in range(0, len(samples), SEGMENT):
        piece = samples[start:start + SEGMENT]
        if len(piece) < SAMPLE_RATE // 2 or (start > 0 and len(piece) < SEGMENT // 2):
            continue
        if float(np.sqrt(np.mean(np.square(piece)))) < 0.0005:
            continue  # silence
        if repeat and len(piece) < SEGMENT:
            piece = np.tile(piece, SEGMENT // len(piece) + 1)[:SEGMENT]
        segments.append(piece.astype(np.float32, copy=False))
    return segments


def voice_result(summary, model, scores, warning):
    """Average the section scores and describe them in the format the app shows."""
    score = float(np.mean(scores))
    if not np.isfinite(score):
        raise ValueError("Audio model produced an invalid score.")
    score, threshold = min(max(score, 0.0), 1.0), model["threshold"]
    return {"status": "complete", "score": score,
            "verdict": "FAKE" if score >= threshold else "REAL",
            "threshold": threshold, "threshold_source": model["threshold_source"],
            "model_version": summary["model_version"], "segments": len(scores),
            "segment_scores": [round(value, 6) for value in scores], "warning": warning}


def predict_rawnet2(summary, model, samples, on_scores=None):
    segments = split_segments(samples)
    if not segments:
        return {"status": "insufficient_evidence", "score": None,
                "reason": "The audio track has too little usable signal."}
    torch = configure_torch()
    scores, size = [], LIVE_BATCH if on_scores else BATCH
    with torch.inference_mode():
        for offset in range(0, len(segments), size):
            output = model["network"](torch.from_numpy(np.stack(segments[offset:offset + size])))
            # Log-softmax output: index 0 is spoof (fake), index 1 is bona fide (real).
            scores.extend(output[:, 0].exp().tolist())
            if on_scores:
                on_scores(scores, len(segments))
    return voice_result(summary, model, scores,
                        "ASVspoof LA speech is not banking KYC audio; this signal is not a fraud probability.")
