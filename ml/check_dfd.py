"""Score the face-crop EfficientNet-B4 on DeepFakeDetection videos it never saw. Nothing is trained or tuned."""
import json, random, sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import roc_auc_score

from ml.common import DEFAULT_ASSETS, file_sha256
from ml.extract_ffpp_faces import FACE_SETTINGS, _extract, _start
from ml.faces import ensure_detector
from ml.train_ffpp_faces import build_model, score_videos

FAKE_FROM, REAL_BELOW, FAKES = 0.584, 0.35, 400


def pick_fakes(paths):
    """Take turns between person pairs, so no pair dominates."""
    groups = defaultdict(list)
    for path in paths:
        groups[path.stem.split("__")[0]].append(path)
    rng, order = random.Random(42), sorted(groups)
    rng.shuffle(order)
    for name in order:
        rng.shuffle(groups[name])
    chosen = []
    while len(chosen) < min(FAKES, len(paths)):
        chosen += [groups[name].pop() for name in order if groups[name]]
    return sorted(chosen[:FAKES])


def main(data, faces, run, output):
    data, faces, run = Path(data), Path(faces), Path(run)
    real = sorted((data / "original_sequences/actors/c23/videos").glob("*.mp4"))
    fake = sorted((data / "manipulated_sequences/DeepFakeDetection/c23/videos").glob("*.mp4"))
    print("On disk: real", len(real), "| fake", len(fake), flush=True)
    if not real or not fake:
        raise SystemExit("DeepFakeDetection videos not found.")
    rows = [{"path": str(p), "video": p.stem, "label": 0, "kind": "real"} for p in real]
    rows += [{"path": str(p), "video": p.stem, "label": 1, "kind": "fake"} for p in pick_fakes(fake)]
    checkpoint = torch.load(run / "best.pt", map_location="cpu", weights_only=False)
    if checkpoint["settings"]["face"] != FACE_SETTINGS:
        raise SystemExit("Face settings differ from the model's.")
    detector = ensure_detector(DEFAULT_ASSETS)
    signature = f"{file_sha256(detector)[:12]}-{sorted(FACE_SETTINGS.items())}"
    jobs = [(row, str(faces / "crops" / row["kind"] / row["video"]), signature) for row in rows]
    usable, skipped = [], Counter()
    with ProcessPoolExecutor(8, mp_context=get_context("spawn"), initializer=_start, initargs=(str(detector),)) as pool:
        for number, (row, audit) in enumerate(zip(rows, pool.map(_extract, jobs, chunksize=2)), 1):
            if audit["status"] == "usable":
                usable.append({**row, "crops": [f"crops/{row['kind']}/{row['video']}/{name}" for name in audit["crops"]]})
            else:
                skipped[f"{row['kind']} {audit['status']}"] += 1
            if number % 50 == 0 or number == len(rows):
                print(f"{number}/{len(rows)} videos cropped", flush=True)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("Scoring", len(usable), "videos on", device, flush=True)
    model = build_model(pretrained=False)
    model.load_state_dict(checkpoint["model"])
    scores = score_videos(model.to(device), faces, usable, device, 32, 4)
    labels = np.array([row["label"] for row in usable])
    r, f = scores[labels == 0], scores[labels == 1]
    report = {"epoch": checkpoint["epoch"], "real_scored": len(r), "fake_scored": len(f), "not_scored": dict(skipped),
              "roc_auc": float(roc_auc_score(labels, scores)) if len(r) and len(f) else None,
              "fake_caught_at_0.584": int((f >= FAKE_FROM).sum()), "real_flagged_at_0.584": int((r >= FAKE_FROM).sum()),
              "fake_below_0.35": int((f < REAL_BELOW).sum()), "real_below_0.35": int((r < REAL_BELOW).sum())}
    videos = [{"video": row["video"], "label": row["label"], "score": float(s)} for row, s in zip(usable, scores)]
    Path(output).write_text(json.dumps({"report": report, "videos": videos}, indent=1))
    print(json.dumps(report, indent=2), "\nDFD CHECK FINISHED", flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])
