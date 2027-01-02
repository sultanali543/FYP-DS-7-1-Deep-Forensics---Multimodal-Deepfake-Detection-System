"""Test the NII AntiDeepfake Wav2Vec2-Large voice model on In-the-Wild.

Runs on the university GPU, next to wav2vec.py. The model is used as published.
The verdict threshold (0.5) and the app limits (0.30 and 0.65) were fixed before
this test. In-the-Wild is a test set: do not change limits because of the result.
"""
import csv
import hashlib
import json
import time
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from sklearn.metrics import roc_auc_score, roc_curve

from wav2vec import load_network

URL = "https://zenodo.org/records/15580543/files/w2v_large.ckpt?download=1"
MD5 = "70bced5c38a06295ad01a9dc863dd9f7"  # published by Zenodo
LIMITS = (0.30, 0.50, 0.65)


def download(path):
    if not path.exists():
        print("Downloading the model (1.27 GB)...", flush=True)
        partial = path.with_suffix(".part")
        urllib.request.urlretrieve(URL, partial)
        partial.rename(path)
    digest = hashlib.md5()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1 << 20), b""):
            digest.update(block)
    if digest.hexdigest() != MD5:
        raise SystemExit(f"Wrong checksum. Delete {path} and run the cell again.")


def measure(fake, scores):
    false_alarm, caught, _ = roc_curve(fake, scores)
    at = np.argmin(np.abs(false_alarm - (1 - caught)))
    return {"clips": len(fake), "real": int((~fake).sum()), "fake": int(fake.sum()),
            "eer_percent": round(float(false_alarm[at] + 1 - caught[at]) * 50, 3),
            "roc_auc": round(float(roc_auc_score(fake, scores)), 4),
            "at": {str(limit): {"real_flagged_percent": round(float(np.mean(scores[~fake] >= limit)) * 100, 3),
                                "fake_missed_percent": round(float(np.mean(scores[fake] < limit)) * 100, 3)}
                   for limit in LIMITS}}


def main():
    home = Path.home()
    folder = home / "deepforensics_runs/antideepfake"
    folder.mkdir(parents=True, exist_ok=True)
    download(folder / "w2v_large.ckpt")
    if not torch.cuda.is_available():
        raise SystemExit("No GPU found. Stop here and report this.")
    network = load_network(folder / "w2v_large.ckpt").cuda()
    table = next((home / "deepforensics_data/in_the_wild").rglob("meta.csv"))
    with table.open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    fake = np.array([row["label"] != "bona-fide" for row in rows])
    saved, scores = folder / "itw_scores.npy", []
    if saved.exists():
        scores = np.load(saved).tolist()
        print(f"Continuing after {len(scores)} clips", flush=True)
    began, first = time.time(), len(scores)
    for index in range(first, len(rows)):
        wave, rate = sf.read(table.parent / rows[index]["file"], dtype="float32", always_2d=True)
        if rate != 16000:
            raise SystemExit(f"Expected 16 kHz: {rows[index]['file']}")
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
            logits = network(torch.from_numpy(wave.mean(axis=1))[None].cuda())
        scores.append(float(logits.float().softmax(-1)[0, 0]))  # index 0 is fake
        done = index + 1
        if done % 1000 == 0 or done == len(rows):
            np.save(saved, np.array(scores))
            left = (time.time() - began) / (done - first) * (len(rows) - done) / 60
            print(f"{done}/{len(rows)} clips, about {left:.0f} min left", flush=True)
    scores = np.array(scores)
    if not np.isfinite(scores).all():
        raise SystemExit("Some scores are not numbers.")
    result = {"model": "nii-antideepfake-w2v-large", "checkpoint_md5": MD5, "test_set": "In-the-Wild", **measure(fake, scores)}
    (folder / "itw_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    print("TEST FINISHED")


if __name__ == "__main__":
    main()
