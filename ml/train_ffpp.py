"""GPU fine-tuning experiment for FaceForensics++ c23 videos.

Run from the project root after installing torch, torchvision, opencv-python,
numpy, and scikit-learn. This is a separate experiment: it never replaces the
active DFDC checkpoint automatically.
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, roc_auc_score
from torch import nn
from torch.utils.data import DataLoader, Dataset
from torchvision import models, transforms


def source_group(name: str) -> tuple[str, ...]:
    """Tie a fake source/target pair to both original IDs."""
    return tuple(name.split("_"))


def collect(root: Path, compression: str, manipulation: str):
    real = root / "original_sequences" / "youtube" / compression / "videos"
    fake = root / "manipulated_sequences" / manipulation / compression / "videos"
    if not real.is_dir() or not fake.is_dir():
        raise FileNotFoundError(f"Expected video folders missing: {real} or {fake}")
    rows = [(p, 0, source_group(p.stem)) for p in sorted(real.glob("*.mp4"))]
    rows += [(p, 1, source_group(p.stem)) for p in sorted(fake.glob("*.mp4"))]
    if not rows or not any(y == 0 for _, y, _ in rows) or not any(y == 1 for _, y, _ in rows):
        raise ValueError("Both original and manipulated MP4 videos are required")
    return rows


def grouped_split(rows, seed: int):
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        if parent[x] != x:
            parent[x] = find(parent[x])
        return parent[x]

    for _, _, ids in rows:
        for x in ids[1:]:
            parent[find(x)] = find(ids[0])
    groups = sorted({find(ids[0]) for _, _, ids in rows})
    random.Random(seed).shuffle(groups)
    n = len(groups)
    if n < 10:
        raise ValueError("Need at least 10 independent source groups")
    assignment = {g: "train" if i < int(.8*n) else "val" if i < int(.9*n) else "test"
                  for i, g in enumerate(groups)}
    result = {split: [] for split in ("train", "val", "test")}
    for path, label, ids in rows:
        result[assignment[find(ids[0])]].append((path, label))
    for split, items in result.items():
        if {label for _, label in items} != {0, 1}:
            raise ValueError(f"{split} lacks one class; obtain more videos")
    return result


class VideoFrames(Dataset):
    def __init__(self, rows, frames: int, image_size: int, training: bool):
        self.items = [(path, label, i) for path, label in rows for i in range(frames)]
        self.frames = frames
        self.transform = transforms.Compose([
            transforms.Resize((image_size, image_size)),
            transforms.RandomHorizontalFlip() if training else transforms.Lambda(lambda x: x),
            transforms.ToTensor(),
            transforms.Normalize([.485, .456, .406], [.229, .224, .225]),
        ])

    def __len__(self):
        return len(self.items)

    def __getitem__(self, index):
        path, label, frame_index = self.items[index]
        capture = cv2.VideoCapture(str(path))
        total = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
        if total < 1:
            capture.release()
            raise ValueError(f"Unreadable video: {path}")
        position = min(total - 1, int((frame_index + .5) * total / self.frames))
        capture.set(cv2.CAP_PROP_POS_FRAMES, position)
        ok, bgr = capture.read()
        capture.release()
        if not ok:
            raise ValueError(f"Cannot decode frame {position}: {path}")
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        return self.transform(Image.fromarray(rgb)), label, str(path)


@torch.no_grad()
def video_metrics(model, loader, device):
    model.eval()
    scores = {}
    labels = {}
    for images, targets, paths in loader:
        probabilities = torch.softmax(model(images.to(device)), dim=1)[:, 1].cpu().numpy()
        for path, label, score in zip(paths, targets.tolist(), probabilities.tolist()):
            scores.setdefault(path, []).append(score)
            labels[path] = label
    y = [labels[p] for p in sorted(scores)]
    s = [float(np.mean(scores[p])) for p in sorted(scores)]
    pred = [int(x >= .5) for x in s]
    return {"videos": len(y), "balanced_accuracy": balanced_accuracy_score(y, pred),
            "roc_auc": roc_auc_score(y, s),
            "confusion_matrix": confusion_matrix(y, pred, labels=[0, 1]).tolist()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--compression", default="c23")
    parser.add_argument("--manipulation", default="Deepfakes")
    parser.add_argument("--epochs", type=int, default=8)
    parser.add_argument("--batch-size", type=int, default=16)
    parser.add_argument("--frames", type=int, default=8)
    parser.add_argument("--image-size", type=int, default=300)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--resume", type=Path, default=None,
                        help="Resume model and optimizer from a previous best.pt checkpoint")
    args = parser.parse_args()
    torch.manual_seed(args.seed)
    random.seed(args.seed)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type != "cuda":
        raise RuntimeError("This fine-tuning experiment requires a CUDA GPU")
    splits = grouped_split(collect(args.data, args.compression, args.manipulation), args.seed)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "split_manifest.json").write_text(json.dumps(
        {k: [{"path": str(p), "label": y} for p, y in v] for k, v in splits.items()}, indent=2))
    train = DataLoader(VideoFrames(splits["train"], args.frames, args.image_size, True),
                       batch_size=args.batch_size, shuffle=True, num_workers=2)
    val = DataLoader(VideoFrames(splits["val"], args.frames, args.image_size, False),
                     batch_size=args.batch_size, num_workers=2)
    model = models.efficientnet_b4(weights=models.EfficientNet_B4_Weights.DEFAULT)
    model.classifier[1] = nn.Linear(model.classifier[1].in_features, 2)
    model.to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=1e-5, weight_decay=1e-4)
    loss_fn = nn.CrossEntropyLoss()
    best = -1.0
    start_epoch = 0
    if args.resume:
        checkpoint = torch.load(args.resume, map_location=device, weights_only=False)
        model.load_state_dict(checkpoint["model"])
        if "optimizer" in checkpoint:
            optimizer.load_state_dict(checkpoint["optimizer"])
        start_epoch = int(checkpoint.get("epoch", 0))
        best = float(checkpoint.get("best_balanced_accuracy", -1.0))
        print(f"Resuming from {args.resume} at epoch {start_epoch}; best val balanced accuracy={best:.4f}", flush=True)
    final_epoch = start_epoch
    for epoch in range(start_epoch, start_epoch + args.epochs):
        final_epoch = epoch + 1
        model.train()
        started = time.time()
        for step, (images, labels, _) in enumerate(train, start=1):
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(images.to(device)), labels.to(device))
            loss.backward()
            optimizer.step()
            if step == 1 or step % 25 == 0:
                print(f"epoch {epoch + 1} train step {step}/{len(train)} loss={loss.item():.4f} elapsed={time.time()-started:.0f}s", flush=True)
        metrics = video_metrics(model, val, device)
        print(f"epoch {epoch + 1}: {metrics} train_seconds={time.time()-started:.1f}", flush=True)
        (args.output / "metrics.jsonl").open("a", encoding="utf-8").write(
            json.dumps({"epoch": epoch + 1, "train_seconds": time.time()-started, **metrics}) + "\n")
        if metrics["balanced_accuracy"] > best:
            best = metrics["balanced_accuracy"]
            torch.save({"model": model.state_dict(), "epoch": epoch + 1,
                        "optimizer": optimizer.state_dict(), "best_balanced_accuracy": best,
                        "settings": {**vars(args), "data": str(args.data), "output": str(args.output),
                                     "resume": str(args.resume) if args.resume else None},
                        "validation": metrics}, args.output / "best.pt")
            print("Saved new best validation checkpoint.", flush=True)
    torch.save({"model": model.state_dict(), "epoch": final_epoch,
                "optimizer": optimizer.state_dict(), "best_balanced_accuracy": best,
                "settings": {**vars(args), "data": str(args.data), "output": str(args.output),
                             "resume": str(args.resume) if args.resume else None}},
               args.output / "last.pt")
    print("Saved last checkpoint. Keep test videos untouched until model selection is frozen.", flush=True)


if __name__ == "__main__":
    main()
