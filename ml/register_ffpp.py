"""Register a local FF++ checkpoint after checking its inference format."""
import argparse
import json
from pathlib import Path

import torch

from .common import file_sha256
ROOT = Path(__file__).resolve().parents[1]


def register(run):
    run = Path(run)
    checkpoint_path = run / "best.pt"
    checkpoint = torch.load(checkpoint_path, map_location="cpu", weights_only=False)
    if not isinstance(checkpoint.get("model"), dict) or "classifier.1.weight" not in checkpoint["model"]:
        raise ValueError("This file does not look like a trained EfficientNet-B4 best.pt checkpoint.")
    settings = checkpoint.get("settings", {})
    if settings.get("input") == "face_crop":
        integration = {
            "format_version": 1, "model_version": checkpoint["model_version"],
            "checkpoint_sha256": file_sha256(checkpoint_path), "epoch": int(checkpoint["epoch"]),
            "best_validation_balanced_accuracy": checkpoint["best_balanced_accuracy"],
            "training_data": f"FaceForensics++ {settings['compression']} / {', '.join(settings['manipulations'])}",
            "frames": settings["frames"], "image_size": settings["image_size"],
            "threshold": checkpoint["threshold"], "validation_bands": checkpoint["bands"],
            "inference_method": "mean of face-crop probabilities",
        }
        (run / "integration.json").write_text(json.dumps(integration, indent=2), encoding="utf-8")
        return integration
    if int(checkpoint.get("settings", {}).get("frames", 8)) != 8 or int(checkpoint.get("settings", {}).get("image_size", 300)) != 300:
        raise ValueError("Expected an 8-frame, 300-pixel FF++ training checkpoint.")
    integration = {
        "format_version": 1, "model_version": "ffpp-efficientnet-b4",
        "checkpoint_sha256": file_sha256(checkpoint_path),
        "epoch": int(checkpoint.get("epoch", 0)),
        "best_validation_balanced_accuracy": checkpoint.get("best_balanced_accuracy"),
        "training_data": "FaceForensics++ c23 / Deepfakes",
        "frames": 8, "image_size": 300, "threshold": 0.5,
        "inference_method": "mean of 8 full-frame probabilities",
    }
    (run / "integration.json").write_text(json.dumps(integration, indent=2), encoding="utf-8")
    return integration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, default=ROOT / "data/runs/ffpp_b4")
    args = parser.parse_args()
    print(json.dumps(register(args.run), indent=2))


if __name__ == "__main__":
    main()
