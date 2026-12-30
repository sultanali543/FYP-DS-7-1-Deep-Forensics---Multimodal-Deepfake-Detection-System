"""CPU inference for the FaceForensics++ EfficientNet-B4 runs.

A checkpoint trained by train_ffpp_faces.py scores face crops; the first one, from
train_ffpp.py, scores full frames. The checkpoint's own settings decide which.
"""
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from torch import nn
from torchvision import models, transforms

from .common import DEFAULT_ASSETS
from .gradcam import evidence_item, score_with_heatmaps

HEATMAP_FRAMES = 4  # highest-scoring frames shown as evidence
MODEL_FRAMES, IMAGE_SIZE = 8, 300
LIVE_FRAMES = 2  # frames scored between two live updates in the app


def uses_faces(checkpoint):
    return checkpoint.get("settings", {}).get("input") == "face_crop"


def load_ffpp(run, cpu_threads=2):
    """Load a full-frame checkpoint."""
    checkpoint = torch.load(Path(run) / "best.pt", map_location="cpu", weights_only=False)
    if uses_faces(checkpoint):
        raise ValueError("This checkpoint expects face crops, not full frames.")
    return build_network(checkpoint, cpu_threads)


def build_network(checkpoint, cpu_threads=2):
    settings = checkpoint.get("settings", {})
    if not uses_faces(checkpoint) and (int(settings.get("frames", 8)) != MODEL_FRAMES or int(settings.get("image_size", 300)) != IMAGE_SIZE):
        raise ValueError("Unsupported FF++ inference settings; expected 8 frames at 300 pixels.")
    torch.set_num_threads(cpu_threads)
    model = models.efficientnet_b4(weights=None)
    model.classifier[1] = nn.Linear(model.classifier[1].in_features, 2)
    model.load_state_dict(checkpoint["model"], strict=True)
    return model.eval()


def sample_frames(video):
    """Return the model's evenly spaced full frames as (index, seconds, BGR image)."""
    capture = cv2.VideoCapture(str(video))
    frames = []
    try:
        if not capture.isOpened():
            raise ValueError("The FF++ model could not open this video.")
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = float(capture.get(cv2.CAP_PROP_FPS))
        if total < 1 or not np.isfinite(fps) or fps <= 0:
            raise ValueError("The FF++ model could not read this video's frames.")
        for frame_index in range(MODEL_FRAMES):
            position = min(total - 1, int((frame_index + .5) * total / MODEL_FRAMES))
            capture.set(cv2.CAP_PROP_POS_FRAMES, position)
            ok, bgr = capture.read()
            if not ok or bgr is None:
                raise ValueError(f"Could not decode sampled frame {position}.")
            frames.append((position, position / fps, bgr))
    finally:
        capture.release()
    return frames


def score_batches(model, batch, on_scores=None, size=8):
    """Score frames in small groups and report the scores finished so far."""
    scores, heatmaps = [], []
    for start in range(0, len(batch), size):
        part_scores, part_maps = score_with_heatmaps(model, batch[start:start + size])
        scores.extend(part_scores)
        heatmaps.extend(part_maps)
        if on_scores:
            on_scores(scores, len(batch))
    return np.array(scores), heatmaps


def frame_scores(frames, probabilities):
    return [{"timestamp": round(float(second), 3), "frame_index": int(index), "score": round(float(score), 6)}
            for (index, second), score in zip(frames, probabilities, strict=True)]


def score_frames(model, frames, on_scores=None):
    """Return per-frame fake probabilities and raw Grad-CAM maps."""
    transform = transforms.Compose([
        transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize([.485, .456, .406], [.229, .224, .225]),
    ])
    batch = torch.stack([transform(Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))) for _, _, bgr in frames])
    return score_batches(model, batch, on_scores, LIVE_FRAMES if on_scores else MODEL_FRAMES)


def predict_faces(checkpoint, video, cpu_threads=2, assets=DEFAULT_ASSETS, on_scores=None):
    """Crop, normalize and average exactly as training and validation did."""
    from .faces import FaceCropper, ensure_detector
    from .train_ffpp_faces import MODEL_VERSION, to_tensor

    settings, threshold = checkpoint["settings"], float(checkpoint["threshold"])
    if checkpoint.get("model_version") != MODEL_VERSION or not 0 < threshold < 1:
        raise ValueError("Unsupported face-crop checkpoint.")
    crops, _ = FaceCropper(settings["face"], ensure_detector(assets)).sample_video(video)
    base = {"model_name": "FF++ EfficientNet-B4", "model_version": MODEL_VERSION, "method": "face_crop"}
    if len(crops) < settings["face"]["min_usable_frames"]:
        return {**base, "status": "unavailable", "score": None, "frames_scored": len(crops),
                "reason": "Too few frames show one clear face for the EfficientNet-B4 model.", "evidence": []}
    model = build_network(checkpoint, cpu_threads)
    batch = torch.stack([to_tensor(item["image"]) for item in crops])
    probabilities, heatmaps = score_batches(model, batch, on_scores, LIVE_FRAMES if on_scores else MODEL_FRAMES)
    score = float(probabilities.mean())
    if not np.isfinite(score):
        raise ValueError("The FF++ model produced an invalid score.")
    strongest = sorted(np.argsort(-probabilities, kind="stable")[:HEATMAP_FRAMES])
    return {
        **base, "status": "complete", "score": score, "verdict": "FAKE" if score >= threshold else "REAL",
        "threshold": threshold, "frames_scored": len(crops),
        "frame_scores": frame_scores([(item["frame_index"], item["timestamp"]) for item in crops], probabilities),
        "training_data": f"FaceForensics++ {settings['compression']} / {', '.join(settings['manipulations'])}",
        "warning": "Experimental FF++ model. Face-crop score; not bank-KYC validated.",
        "evidence": [evidence_item(crops[i]["image"], heatmaps[i], probabilities[i], crops[i]["frame_index"], crops[i]["timestamp"])
                     for i in strongest],
    }


def predict_video_ffpp(run, video, cpu_threads=2, assets=DEFAULT_ASSETS, on_scores=None):
    checkpoint = torch.load(Path(run) / "best.pt", map_location="cpu", weights_only=False)
    if uses_faces(checkpoint):
        return predict_faces(checkpoint, video, cpu_threads, assets, on_scores)
    threshold = 0.5
    model = build_network(checkpoint, cpu_threads)
    frames = sample_frames(video)
    probabilities, heatmaps = score_frames(model, frames, on_scores)
    score = float(np.mean(probabilities))
    if not np.isfinite(score):
        raise ValueError("The FF++ model produced an invalid score.")
    strongest = sorted(np.argsort(-probabilities, kind="stable")[:HEATMAP_FRAMES])
    return {
        "status": "complete", "model_name": "FF++ EfficientNet-B4",
        "model_version": "ffpp-efficientnet-b4", "score": score,
        "verdict": "FAKE" if score >= threshold else "REAL", "threshold": threshold,
        "frames_scored": len(frames), "method": "full_frame",
        "frame_scores": frame_scores([frame[:2] for frame in frames], probabilities),
        "training_data": "FaceForensics++ c23 / Deepfakes",
        "warning": "Experimental FF++ model. Full-frame score; not bank-KYC validated.",
        "evidence": [evidence_item(frames[i][2], heatmaps[i], probabilities[i], frames[i][0], frames[i][1])
                     for i in strongest],
    }
