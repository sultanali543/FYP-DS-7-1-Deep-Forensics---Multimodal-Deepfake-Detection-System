"""CPU inference adapter for the optional FaceForensics++ EfficientNet-B4 run."""
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from torch import nn
from torchvision import models, transforms


def predict_video_ffpp(run, video, cpu_threads=2):
    run = Path(run)
    checkpoint_path = run / "best.pt"
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
    settings = checkpoint.get("settings", {})
    frames = int(settings.get("frames", 8))
    image_size = int(settings.get("image_size", 300))
    threshold = 0.5
    if frames != 8 or image_size != 300:
        raise ValueError("Unsupported FF++ inference settings; expected 8 frames at 300 pixels.")
    torch.set_num_threads(cpu_threads)
    model = models.efficientnet_b4(weights=None)
    model.classifier[1] = nn.Linear(model.classifier[1].in_features, 2)
    model.load_state_dict(checkpoint["model"], strict=True)
    model.eval()
    transform = transforms.Compose([
        transforms.Resize((image_size, image_size)),
        transforms.ToTensor(),
        transforms.Normalize([.485, .456, .406], [.229, .224, .225]),
    ])
    capture = cv2.VideoCapture(str(video))
    tensors = []
    try:
        if not capture.isOpened():
            raise ValueError("The FF++ model could not open this video.")
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if total < 1:
            raise ValueError("The FF++ model could not read this video's frames.")
        for frame_index in range(frames):
            position = min(total - 1, int((frame_index + .5) * total / frames))
            capture.set(cv2.CAP_PROP_POS_FRAMES, position)
            ok, bgr = capture.read()
            if not ok or bgr is None:
                raise ValueError(f"Could not decode sampled frame {position}.")
            rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
            tensors.append(transform(Image.fromarray(rgb)))
    finally:
        capture.release()
    with torch.inference_mode():
        probabilities = torch.softmax(model(torch.stack(tensors)), dim=1)[:, 1].numpy()
    score = float(np.mean(probabilities))
    if not np.isfinite(score):
        raise ValueError("The FF++ model produced an invalid score.")
    return {
        "status": "complete", "model_name": "FF++ EfficientNet-B4",
        "model_version": "ffpp-efficientnet-b4", "score": score,
        "verdict": "FAKE" if score >= threshold else "REAL", "threshold": threshold,
        "frames_scored": frames, "method": "full_frame",
        "training_data": "FaceForensics++ c23 / Deepfakes",
        "warning": "Experimental FF++ model. Full-frame score; not bank-KYC validated.",
    }
