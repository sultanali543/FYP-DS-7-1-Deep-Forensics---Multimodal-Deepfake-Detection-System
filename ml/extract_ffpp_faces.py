"""Cache face crops from FaceForensics++ videos for EfficientNet-B4 training.

Every manipulation folder that is present is used. The train/val/test split is the
one train_ffpp.py made from the original and Deepfakes videos (seed 42), applied by
source ID, so a person never crosses splits and the held-out videos stay the same.

    python -m ml.extract_ffpp_faces --data /path/faceforensics --output /path/ffpp_faces

Safe to stop and run again: finished videos are skipped.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import cv2

from .common import DEFAULT_ASSETS, file_sha256, read_json, write_json
from .faces import FaceCropper, ensure_detector

MANIPULATIONS = ("Deepfakes", "Face2Face", "FaceSwap", "NeuralTextures", "FaceShifter")
# Inference reads these values from the checkpoint, so both sides crop identically.
FACE_SETTINGS = {
    "frames_per_video": 16, "min_usable_frames": 4, "image_size": 300, "detector_max_side": 640,
    "detector_score_threshold": 0.9, "min_face_size": 40, "crop_margin": 0.25,
    "max_secondary_face_area_ratio": 0.35,
}


def split_by_source(data, compression, seed):
    """Map each source ID to its split, exactly as the full-frame experiment did."""
    from .train_ffpp import collect, grouped_split

    mapping = {}
    for split, rows in grouped_split(collect(Path(data), compression, "Deepfakes"), seed).items():
        for path, _ in rows:
            for source in Path(path).stem.split("_"):
                if mapping.setdefault(source, split) != split:
                    raise ValueError(f"Source {source} appears in two splits.")
    return mapping


def list_videos(data, compression, mapping):
    data = Path(data)
    folders = {"original": data / "original_sequences/youtube" / compression / "videos"}
    folders.update({name: data / "manipulated_sequences" / name / compression / "videos" for name in MANIPULATIONS})
    rows, skipped = [], Counter()
    for kind, folder in folders.items():
        for path in sorted(folder.glob("*.mp4")):
            splits = {mapping.get(source) for source in path.stem.split("_")}
            if len(splits) != 1 or None in splits:
                skipped[kind] += 1  # its two people belong to different splits
                continue
            rows.append({"path": str(path), "kind": kind, "label": int(kind != "original"), "split": splits.pop()})
    return rows, dict(skipped)


def check_old_manifest(rows, manifest):
    """Stop if a video tested before would now be used for training, or the reverse."""
    old = {(Path(item["path"]).stem, item["label"]): split
           for split, items in read_json(manifest).items() for item in items}
    compared = 0
    for row in rows:
        previous = old.get((Path(row["path"]).stem, row["label"])) if row["kind"] in {"original", "Deepfakes"} else None
        if previous:
            compared += 1
            if previous != row["split"]:
                raise ValueError(f"Split differs from the earlier experiment for {row['path']}.")
    if not compared:
        raise ValueError("The earlier split manifest shares no videos with this dataset.")
    return compared


_cropper = None


def _start(detector):
    global _cropper
    _cropper = FaceCropper(FACE_SETTINGS, detector)


def _extract(job):
    row, folder, signature = job
    folder = Path(folder)
    audit_path = folder / "audit.json"
    if audit_path.exists():
        audit = read_json(audit_path)
        if audit.get("signature") == signature and all((folder / name).is_file() for name in audit["crops"]):
            return audit
    folder.mkdir(parents=True, exist_ok=True)
    audit = {"signature": signature, "crops": [], "status": "failed"}
    try:
        frames, _ = _cropper.sample_video(row["path"])
        for item in frames:
            name = f"{item['frame_index']:06d}.jpg"
            if not cv2.imwrite(str(folder / name), item["image"], [cv2.IMWRITE_JPEG_QUALITY, 95]):
                raise OSError("A face crop could not be saved. Check free disk space.")
            audit["crops"].append(name)
        audit["status"] = "usable" if len(frames) >= FACE_SETTINGS["min_usable_frames"] else "too_few_faces"
    except (ValueError, cv2.error) as error:
        audit["reason"] = str(error)
    write_json(audit_path, audit)
    return audit


def extract(data, output, *, compression="c23", seed=42, workers=8, old_manifest=None, assets=DEFAULT_ASSETS):
    output, detector = Path(output), ensure_detector(assets)
    rows, skipped = list_videos(data, compression, split_by_source(data, compression, seed))
    print("Videos found:", dict(Counter(row["kind"] for row in rows)), "| skipped across splits:", skipped, flush=True)
    if old_manifest:
        print(f"Split matches the earlier experiment on {check_old_manifest(rows, old_manifest)} videos.", flush=True)
    signature = f"{file_sha256(detector)[:12]}-{sorted(FACE_SETTINGS.items())}"
    jobs = [(row, str(output / "crops" / row["kind"] / Path(row["path"]).stem), signature) for row in rows]
    index = []
    with ProcessPoolExecutor(workers, mp_context=get_context("spawn"), initializer=_start, initargs=(str(detector),)) as pool:
        for number, (row, job, audit) in enumerate(zip(rows, jobs, pool.map(_extract, jobs, chunksize=4)), 1):
            folder = Path(job[1]).relative_to(output).as_posix()
            index.append({"video": Path(row["path"]).stem, "kind": row["kind"], "label": row["label"],
                          "split": row["split"], "status": audit["status"],
                          "crops": [f"{folder}/{name}" for name in audit["crops"]]})
            if number % 100 == 0 or number == len(rows):
                print(f"{number}/{len(rows)} videos done", flush=True)
    write_json(output / "index.json", {"format_version": 1, "compression": compression, "seed": seed,
                                       "face_settings": FACE_SETTINGS, "skipped_across_splits": skipped, "videos": index})
    summary = Counter((item["split"], item["kind"], item["status"]) for item in index)
    for key in sorted(summary):
        print(*key, summary[key], flush=True)
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--compression", default="c23")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--old-manifest", type=Path, help="split_manifest.json from the full-frame run, to verify the split")
    parser.add_argument("--assets", type=Path, default=DEFAULT_ASSETS)
    args = parser.parse_args()
    extract(args.data, args.output, compression=args.compression, seed=args.seed, workers=args.workers,
            old_manifest=args.old_manifest, assets=args.assets)


if __name__ == "__main__":
    main()
