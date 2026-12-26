"""CPU inference adapter for the optional FaceForensics++ EfficientNet-B4 run."""
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from torch import nn
from torchvision import models, transforms

from .gradcam import evidence_item, score_with_heatmaps

HEATMAP_FRAMES = 4  # highest-scoring frames shown as evidence
MODEL_FRAMES, IMAGE_SIZE = 8, 300


def load_ffpp(run, cpu_threads=2):
    checkpoint = torch.load(Path(run) / "best.pt", map_location="cpu", weights_only=False)
    settings = checkpoint.get("settings", {})
    if int(settings.get("frames", 8)) != MODEL_FRAMES or int(settings.get("image_size", 300)) != IMAGE_SIZE:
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


def score_frames(model, frames):
    """Return per-frame fake probabilities and raw Grad-CAM maps."""
    transform = transforms.Compose([
        transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize([.485, .456, .406], [.229, .224, .225]),
    ])
    batch = torch.stack([transform(Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))) for _, _, bgr in frames])
    return score_with_heatmaps(model, batch)


def predict_video_ffpp(run, video, cpu_threads=2):
    threshold = 0.5
    model = load_ffpp(run, cpu_threads)
    frames = sample_frames(video)
    probabilities, heatmaps = score_frames(model, frames)
    score = float(np.mean(probabilities))
    if not np.isfinite(score):
        raise ValueError("The FF++ model produced an invalid score.")
    strongest = sorted(np.argsort(-probabilities, kind="stable")[:HEATMAP_FRAMES])
    return {
        "status": "complete", "model_name": "FF++ EfficientNet-B4",
        "model_version": "ffpp-efficientnet-b4", "score": score,
        "verdict": "FAKE" if score >= threshold else "REAL", "threshold": threshold,
        "frames_scored": len(frames), "method": "full_frame",
        "training_data": "FaceForensics++ c23 / Deepfakes",
        "warning": "Experimental FF++ model. Full-frame score; not bank-KYC validated.",
        "evidence": [evidence_item(frames[i][2], heatmaps[i], probabilities[i], frames[i][0], frames[i][1])
                     for i in strongest],
    }
