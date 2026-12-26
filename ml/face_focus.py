"""Measure whether EfficientNet-B4's Grad-CAM heat falls on the face.

Diagnostic only: it selects no model or threshold and refuses the DFDC test split.
For each video it reports the share of heat inside the detected face box, and the
share of the frame that box covers, which is what evenly spread heat would give.

    python -m ml.face_focus --per-class 10
"""
import argparse
import json
from pathlib import Path

import numpy as np

from .common import DEFAULT_ASSETS, DEFAULT_MANIFEST, DEFAULT_RUNS, load_settings, read_json
from .data import open_video
from .faces import FaceCropper, ensure_detector
from .gradcam import resize_heat
from .predict_ffpp import load_ffpp, sample_frames, score_frames


def focus_stats(heat, box, width, height):
    """Return (heat share in box, frame share of box, whether the hottest pixel is inside)."""
    left, top, right, bottom = box
    strength = resize_heat(heat, width, height)
    total = float(strength.sum())
    if total <= 0:
        return None
    row, column = np.unravel_index(int(strength.argmax()), strength.shape)
    return (float(strength[top:bottom, left:right].sum()) / total,
            (right - left) * (bottom - top) / (width * height),
            bool(top <= row < bottom and left <= column < right))


def measure(model, cropper, video):
    frames, boxes = [], []
    for index, seconds, image in sample_frames(video):
        _, _, details = cropper.crop(image)
        if details:
            frames.append((index, seconds, image))
            boxes.append(details["box"])
    if len(frames) < 4:
        return None
    scores, heatmaps = score_frames(model, frames)
    stats = [focus_stats(heat, box, image.shape[1], image.shape[0])
             for heat, box, (_, _, image) in zip(heatmaps, boxes, frames)]
    stats = [item for item in stats if item]
    return {"score": float(scores.mean()), "frames": len(frames),
            "heat_in_face": float(np.mean([item[0] for item in stats])) if stats else None,
            "face_area": float(np.mean([item[1] for item in stats])) if stats else None,
            "peak_in_face": float(np.mean([item[2] for item in stats])) if stats else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--run", type=Path, default=DEFAULT_RUNS / "ffpp_b4")
    parser.add_argument("--split", choices=("train", "val"), default="val")
    parser.add_argument("--per-class", type=int, default=10)
    parser.add_argument("--offset", type=int, default=0, help="Skip this many videos per class, to split a long run.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    manifest = read_json(args.manifest)
    rows = [row for label in (0, 1)
            for row in [r for r in manifest["rows"] if r["split"] == args.split and r["label"] == label]
            [args.offset:args.offset + args.per_class]]
    model, cropper = load_ffpp(args.run), FaceCropper(load_settings(), ensure_detector(DEFAULT_ASSETS))
    results = []
    for row in rows:
        with open_video(manifest, row) as path:
            values = measure(model, cropper, path)
        item = {"video_id": row["video_id"], "label": "FAKE" if row["label"] else "REAL", **(values or {"skipped": "too few clear faces"})}
        results.append(item)
        print(json.dumps(item), flush=True)
    if args.output:
        args.output.write_text(json.dumps(results, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
