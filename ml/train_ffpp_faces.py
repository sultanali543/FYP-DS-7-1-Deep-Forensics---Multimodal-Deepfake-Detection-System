"""Train EfficientNet-B4 on cached FaceForensics++ face crops (GPU).

    python -m ml.train_ffpp_faces train --faces /path/ffpp_faces --output /path/ffpp_b4_faces
    python -m ml.train_ffpp_faces test  --faces /path/ffpp_faces --run /path/ffpp_b4_faces

Run "train" again with the same folders to continue after an interruption. The best
epoch and the threshold come from validation videos only. Run "test" once, at the end.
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
from sklearn.metrics import roc_auc_score, roc_curve
from torch import nn
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler
from torchvision import models

from .common import read_json, write_json

MODEL_VERSION = "ffpp-efficientnet-b4-faces"
MEAN = np.array([.485, .456, .406], np.float32)
STD = np.array([.229, .224, .225], np.float32)


def to_tensor(bgr):
    """Shared by training and the app, so both feed the network identical values."""
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    return torch.from_numpy(((rgb - MEAN) / STD).transpose(2, 0, 1).copy())


def augment(image, rng):
    """Imitate phone and messaging-app quality so the model cannot rely on clean video."""
    size = image.shape[0]
    if rng.random() < .5:
        image = image[:, ::-1]
    if rng.random() < .5:  # small shift and zoom
        side = int(size * rng.uniform(.85, 1))
        top, left = rng.randint(0, size - side), rng.randint(0, size - side)
        image = cv2.resize(image[top:top + side, left:left + side], (size, size), interpolation=cv2.INTER_LINEAR)
    if rng.random() < .3:  # low resolution
        small = int(size * rng.uniform(.35, .8))
        image = cv2.resize(cv2.resize(image, (small, small), interpolation=cv2.INTER_AREA), (size, size), interpolation=cv2.INTER_LINEAR)
    if rng.random() < .15:
        image = cv2.GaussianBlur(image, (0, 0), rng.uniform(.4, 1.5))
    if rng.random() < .4:  # brightness and contrast
        image = cv2.convertScaleAbs(image, alpha=rng.uniform(.75, 1.25), beta=rng.uniform(-25, 25))
    if rng.random() < .5:
        _, data = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, rng.randint(30, 90)])
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
    return image


class Crops(Dataset):
    def __init__(self, root, videos, training):
        cv2.setNumThreads(1)  # the loader already runs several workers
        self.root, self.training = Path(root), training
        self.items = [(crop, video["label"], number) for number, video in enumerate(videos) for crop in video["crops"]]

    def __len__(self):
        return len(self.items)

    def __getitem__(self, index):
        crop, label, number = self.items[index]
        image = cv2.imread(str(self.root / crop))
        if image is None:
            raise ValueError(f"Unreadable face crop: {crop}. Run the extraction step again.")
        if self.training:
            # torch.randint differs per worker and epoch; Python's own generator may not.
            image = augment(image, random.Random(int(torch.randint(2**31, (1,)))))
        return to_tensor(image), label, number


def balanced_weights(videos):
    """Half real, half fake; equal share per manipulation; equal share per video."""
    kinds, fake_kinds = {}, {video["kind"] for video in videos if video["label"]}
    for video in videos:
        kinds[video["kind"]] = kinds.get(video["kind"], 0) + 1
    return [(0.5 if video["label"] == 0 else 0.5 / len(fake_kinds)) / kinds[video["kind"]] / len(video["crops"])
            for video in videos for _ in video["crops"]]


def build_model(pretrained):
    model = models.efficientnet_b4(weights=models.EfficientNet_B4_Weights.DEFAULT if pretrained else None)
    model.classifier[1] = nn.Linear(model.classifier[1].in_features, 2)
    return model


@torch.no_grad()
def score_videos(model, root, videos, device, batch, workers):
    """Mean fake probability over each video's crops, as the app computes it."""
    model.eval()
    totals = np.zeros(len(videos))
    for images, _, numbers in DataLoader(Crops(root, videos, False), batch_size=batch, num_workers=workers):
        with torch.autocast(device.type, enabled=device.type == "cuda"):
            logits = model(images.to(device, non_blocking=True))
        np.add.at(totals, numbers.numpy(), torch.softmax(logits.float(), 1)[:, 1].cpu().numpy())
    return totals / np.array([len(video["crops"]) for video in videos])


def measure(videos, scores, threshold):
    """Report real against each manipulation, then their average, so no type dominates."""
    labels = np.array([video["label"] for video in videos])
    kinds = np.array([video["kind"] for video in videos])
    real = scores[labels == 0]
    report = {"threshold": float(threshold), "real_videos": len(real),
              "real_flagged_fake": float((real >= threshold).mean()), "by_manipulation": {}}
    for kind in sorted(set(kinds[labels == 1])):
        fake = scores[kinds == kind]
        report["by_manipulation"][kind] = {
            "videos": len(fake), "missed": float((fake < threshold).mean()),
            "roc_auc": float(roc_auc_score([0] * len(real) + [1] * len(fake), np.concatenate([real, fake])))}
    groups = report["by_manipulation"].values()
    report["mean_roc_auc"] = float(np.mean([item["roc_auc"] for item in groups]))
    report["fakes_missed"] = float(np.mean([item["missed"] for item in groups]))
    report["balanced_accuracy"] = 1 - (report["real_flagged_fake"] + report["fakes_missed"]) / 2
    return report


def choose_threshold(videos, scores):
    """Validation only: best balanced accuracy, plus bands for a REAL / unsure / FAKE rule."""
    labels = np.array([video["label"] for video in videos])
    kinds = [video["kind"] for video in videos]
    weights = np.array([1 / kinds.count(kind) for kind in kinds])
    false_alarm, caught, thresholds = roc_curve(labels, scores, sample_weight=weights, drop_intermediate=False)
    best = int(np.argmax(caught - false_alarm))
    # Midpoint to the next lower score, so the choice does not sit exactly on one video.
    lower = thresholds[best + 1] if best + 1 < len(thresholds) else thresholds[best]
    threshold = float(np.clip((thresholds[best] + lower) / 2, .01, .99)) if np.isfinite(thresholds[best]) else .5
    edges = sorted((float(np.quantile(scores[labels == 1], .05)), float(np.quantile(scores[labels == 0], .95))))
    return threshold, {"real_below": edges[0], "fake_from": edges[1],
                       "rule": "At most about 5% of validation fakes score below real_below and 5% of real videos above fake_from."}


def load_index(faces):
    index = read_json(Path(faces) / "index.json")
    usable = [video for video in index["videos"] if video["status"] == "usable"]
    return index, {split: [video for video in usable if video["split"] == split] for split in ("train", "val", "test")}


def save(path, value):
    temporary = path.with_suffix(".tmp")
    torch.save(value, temporary)
    temporary.replace(path)


def pick_device(allow_cpu):
    if torch.cuda.is_available():
        return torch.device("cuda")
    if not allow_cpu:
        raise SystemExit("No CUDA GPU found. Run this on the GPU server.")
    return torch.device("cpu")


def train(args):
    device = pick_device(args.allow_cpu)
    torch.manual_seed(args.seed)
    index, splits = load_index(args.faces)
    for split in ("train", "val"):
        if {video["label"] for video in splits[split]} != {0, 1}:
            raise SystemExit(f"The {split} split needs both real and fake videos.")
    args.output.mkdir(parents=True, exist_ok=True)
    print({split: len(videos) for split, videos in splits.items()}, "usable videos | device:", device, flush=True)
    last = args.output / "last.pt"
    state = torch.load(last, map_location=device, weights_only=False) if last.exists() else None
    model = build_model(pretrained=state is None and not args.no_pretrained).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=1e-2)
    steps = max(1, args.samples // args.batch_size)
    total, warmup = steps * args.epochs, max(1, steps // 2)
    schedule = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda step: min(
        (step + 1) / warmup, .02 + .98 * .5 * (1 + np.cos(np.pi * min(1, step / total)))))
    scaler = torch.amp.GradScaler(device.type, enabled=device.type == "cuda")
    loss_fn = nn.CrossEntropyLoss(label_smoothing=.05)
    settings = {"input": "face_crop", "image_size": index["face_settings"]["image_size"],
                "frames": index["face_settings"]["frames_per_video"], "face": index["face_settings"],
                "compression": index["compression"], "seed": args.seed, "batch_size": args.batch_size,
                "samples_per_epoch": args.samples, "epochs": args.epochs, "learning_rate": args.lr,
                "manipulations": sorted({video["kind"] for video in splits["train"] if video["label"]})}
    start, best, stale = 0, -1.0, 0
    if state:
        if state["settings"] != settings:
            raise SystemExit("This output folder holds a run with other settings. Use a new --output folder.")
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        schedule.load_state_dict(state["schedule"])
        scaler.load_state_dict(state["scaler"])
        start, best, stale = state["epoch"], state["best_validation_auc"], state["stale"]
        print(f"Continuing after epoch {start}; best validation AUC {best:.4f}", flush=True)
    sampler = WeightedRandomSampler(balanced_weights(splits["train"]), steps * args.batch_size, replacement=True)
    loader = DataLoader(Crops(args.faces, splits["train"], True), batch_size=args.batch_size, sampler=sampler,
                        num_workers=args.workers, pin_memory=device.type == "cuda", drop_last=True)
    for epoch in range(start + 1, args.epochs + 1):
        if stale >= args.patience:
            print(f"Stopped early: no better validation AUC for {stale} epochs.", flush=True)
            break
        torch.manual_seed(args.seed + epoch)
        model.train()
        started, losses = time.time(), []
        for step, (images, labels, _) in enumerate(loader, 1):
            optimizer.zero_grad(set_to_none=True)
            with torch.autocast(device.type, enabled=device.type == "cuda"):
                loss = loss_fn(model(images.to(device, non_blocking=True)), labels.to(device))
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            schedule.step()
            losses.append(loss.item())
            if step == 1 or step % 100 == 0:
                print(f"epoch {epoch} step {step}/{steps} loss {np.mean(losses[-100:]):.4f} {time.time() - started:.0f}s", flush=True)
        if not np.isfinite(np.mean(losses)):
            raise SystemExit("Training became unstable. Start again in a new folder with --lr 5e-5.")
        scores = score_videos(model, args.faces, splits["val"], device, args.batch_size, args.workers)
        threshold, bands = choose_threshold(splits["val"], scores)
        metrics = measure(splits["val"], scores, threshold)
        entry = {"epoch": epoch, "train_loss": float(np.mean(losses)), "seconds": time.time() - started, **metrics}
        with (args.output / "metrics.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry) + "\n")
        print(f"epoch {epoch}: validation AUC {metrics['mean_roc_auc']:.4f} | balanced accuracy {metrics['balanced_accuracy']:.4f} | "
              f"fakes missed {metrics['fakes_missed']:.1%} | real flagged {metrics['real_flagged_fake']:.1%}", flush=True)
        improved = metrics["mean_roc_auc"] > best
        best, stale = (metrics["mean_roc_auc"], 0) if improved else (best, stale + 1)
        if improved:
            save(args.output / "best.pt", {
                "model": model.state_dict(), "model_version": MODEL_VERSION, "epoch": epoch, "settings": settings,
                "threshold": threshold, "bands": bands, "validation": metrics,
                "best_balanced_accuracy": metrics["balanced_accuracy"]})
            print("Saved new best.pt", flush=True)
        save(last, {"model": model.state_dict(), "optimizer": optimizer.state_dict(), "schedule": schedule.state_dict(),
                    "scaler": scaler.state_dict(), "epoch": epoch, "best_validation_auc": best, "stale": stale,
                    "settings": settings})
    print("TRAINING FINISHED. Next: run the test command once.", flush=True)


def test(args):
    report_path = args.run / "test_report.json"
    if report_path.exists():
        raise SystemExit(f"Already tested: {report_path}. Test videos must not be used to improve the model.")
    device = pick_device(args.allow_cpu)
    checkpoint = torch.load(args.run / "best.pt", map_location="cpu", weights_only=False)
    index, splits = load_index(args.faces)
    if index["face_settings"] != checkpoint["settings"]["face"]:
        raise SystemExit("These face crops were made with other settings than the model's.")
    model = build_model(pretrained=False)
    model.load_state_dict(checkpoint["model"])
    scores = score_videos(model.to(device), args.faces, splits["test"], device, args.batch_size, args.workers)
    report = {"epoch": checkpoint["epoch"], **measure(splits["test"], scores, checkpoint["threshold"]),
              "test_videos_total": sum(video["split"] == "test" for video in index["videos"]),
              "test_videos_scored": len(splits["test"]),
              "note": "Threshold from validation. Same held-out source videos as the full-frame experiment."}
    write_json(report_path, report)
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("train", "test"):
        command = commands.add_parser(name)
        command.add_argument("--faces", type=Path, required=True)
        command.add_argument("--batch-size", type=int, default=32)
        command.add_argument("--workers", type=int, default=8)
        command.add_argument("--allow-cpu", action="store_true", help="Only for a small pipeline check")
        if name == "test":
            command.add_argument("--run", type=Path, required=True)
            continue
        command.add_argument("--output", type=Path, required=True)
        command.add_argument("--epochs", type=int, default=15)
        command.add_argument("--samples", type=int, default=24000, help="Face crops per epoch")
        command.add_argument("--lr", type=float, default=1e-4)
        command.add_argument("--patience", type=int, default=5)
        command.add_argument("--seed", type=int, default=42)
        command.add_argument("--no-pretrained", action="store_true", help="Only for a small pipeline check")
    args = parser.parse_args()
    (train if args.command == "train" else test)(args)


if __name__ == "__main__":
    main()
