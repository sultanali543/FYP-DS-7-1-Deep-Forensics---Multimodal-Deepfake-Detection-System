"""Grad-CAM for the FF++ EfficientNet-B4 classifier.

The target layer is the last convolutional output (1792 channels, 10 x 10 at 300
pixels). Each channel weight is the spatial mean of the gradient of
(fake logit - real logit), the quantity that alone determines the two-class
softmax score. The weighted channels are summed and negative values removed, so
the map shows only regions that pushed the score toward FAKE.
"""
import base64

import cv2
import numpy as np
import torch

MAX_SIDE = 480


def score_with_heatmaps(model, batch):
    """Return fake probabilities and raw Grad-CAM maps from one forward pass."""
    with torch.no_grad():
        features = model.features(batch)
    features = features.detach().requires_grad_(True)
    with torch.enable_grad():
        logits = model.classifier(torch.flatten(model.avgpool(features), 1))
        # Frames are independent, so one gradient of the sum covers the batch.
        gradient, = torch.autograd.grad((logits[:, 1] - logits[:, 0]).sum(), features)
    weights = gradient.mean(dim=(2, 3), keepdim=True)
    maps = torch.relu((weights * features).sum(dim=1)).detach()
    return torch.softmax(logits.detach(), dim=1)[:, 1].numpy(), maps.numpy()


def resize_heat(heat, width, height):
    """Scale a map to 0..1 by its own maximum, then to the frame size."""
    peak = float(heat.max())
    if not np.isfinite(peak) or peak <= 0:
        return np.zeros((height, width), np.float32)
    scaled = cv2.resize((heat / peak).astype(np.float32), (width, height), interpolation=cv2.INTER_CUBIC)
    return np.clip(scaled, 0, 1)


def _data_url(image):
    ok, encoded = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 82])
    if not ok:
        raise ValueError("A heatmap image could not be encoded.")
    return "data:image/jpeg;base64," + base64.b64encode(encoded).decode("ascii")


def evidence_item(frame, heat, score, frame_index, timestamp):
    """Build one frame/overlay pair in the format the results page displays."""
    height, width = frame.shape[:2]
    scale = min(1.0, MAX_SIDE / max(height, width))
    small = cv2.resize(frame, (max(1, round(width * scale)), max(1, round(height * scale))), interpolation=cv2.INTER_AREA)
    strength = resize_heat(heat, small.shape[1], small.shape[0])
    colour = cv2.applyColorMap((strength * 255).astype(np.uint8), cv2.COLORMAP_JET)
    # Cold regions stay unchanged, so the face remains recognizable.
    alpha = (0.65 * strength)[..., None]
    overlay = (small * (1 - alpha) + colour * alpha).astype(np.uint8)
    has_signal = bool(strength.max() > 0)
    return {
        "id": f"grad-cam-{frame_index}", "kind": "grad_cam", "model": "ffpp-efficientnet-b4",
        "frame_index": int(frame_index), "timestamp": float(timestamp), "score": float(score),
        "has_signal": has_signal,
        "caption": f"Frame score {score:.0%}" + ("" if has_signal else ", no region pushed toward fake"),
        "image_url": _data_url(overlay), "base_image_url": _data_url(small),
    }
