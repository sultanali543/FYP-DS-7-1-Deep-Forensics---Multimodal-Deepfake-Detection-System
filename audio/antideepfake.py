"""Use NII's published AntiDeepfake voice model in the app.

The run folder holds w2v_large.ckpt, training_summary.json, threshold.json and
release_decision.json. The network itself is in wav2vec.py.
"""
from __future__ import annotations

import os
from pathlib import Path

from ml.common import configure_torch
from .dataset import sha256_file
from .rawnet2 import read_threshold, split_segments, voice_result

MODEL_TYPE = "antideepfake-wav2vec2"
FEATURE_VERSION = "raw-waveform-normalized-v1"
WARNING = "Tested on public recordings, not on bank calls. Room echo can hide a fake voice. This is not a fraud probability."


def load_antideepfake(run, summary):
    run = Path(run)
    checkpoint = run / summary["checkpoint_file"]
    if sha256_file(checkpoint) != summary["checkpoint_sha256"]:
        raise ValueError("AntiDeepfake checkpoint checksum mismatch.")
    threshold, source = read_threshold(run)
    configure_torch()
    from .wav2vec import load_network
    return {"network": load_network(checkpoint), "threshold": threshold, "threshold_source": source}


def predict_antideepfake(summary, model, samples, on_scores=None):
    """Score sections of about 4 seconds. Short sections keep their own length."""
    segments = split_segments(samples, repeat=False)
    if not segments:
        return {"status": "insufficient_evidence", "score": None,
                "reason": "The audio track has too little usable signal."}
    configure_torch(min(4, os.cpu_count() or 1))  # this network is large
    from .wav2vec import fake_probability
    scores = []
    for segment in segments:
        scores.append(fake_probability(model["network"], segment))
        if on_scores:
            on_scores(scores, len(segments))
    return voice_result(summary, model, scores, WARNING)
