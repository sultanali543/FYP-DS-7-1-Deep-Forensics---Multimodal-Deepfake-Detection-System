"""Test the app's voice model on Urdu speech, clean and changed like a call.

Data: Munir et al., "Deepfake Defense", ACL Findings 2024, CC BY-NC 4.0,
https://huggingface.co/datasets/CSALT/deepfake_detection_dataset_urdu
17 speakers, with real speech and two kinds of fake speech (VITS and Tacotron).

Five speakers, picked by a fixed seed, are kept for one final test. The default
run scores only the other 12, so their results may be used to improve the model.
"""
import argparse
import csv
import hashlib
import json
import random
import subprocess
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from scipy.signal import fftconvolve, resample_poly
from sklearn.metrics import roc_auc_score, roc_curve

from wav2vec import load_network

DATASET, REVISION = "CSALT/deepfake_detection_dataset_urdu", "99114ec0e7cf13751739ceeccac108338510791f"
URL = "https://zenodo.org/records/15580543/files/w2v_large.ckpt?download=1"
MD5 = "70bced5c38a06295ad01a9dc863dd9f7"
RATE, SECTION = 16000, 64600  # the app scores sections of this length and averages them
REAL_BELOW, FAKE_FROM = 0.30, 0.65  # the app's limits, fixed before this test
CLIPS = 50  # per speaker and folder
CONDITIONS = ("clean", "internet call", "phone call", "room echo", "room echo + internet call")
SPEAKERS = [f"Speaker_{number:02}" for number in range(1, 18)]
TEST_SPEAKERS = sorted(random.Random(2027).sample(SPEAKERS, 5))


def choose(files, part):
    """Pick the same clips every time: CLIPS from each folder of each speaker in this part."""
    folders = {}
    for name in sorted(files):
        if name.endswith(".wav") and (name.split("/")[1] in TEST_SPEAKERS) == (part == "test"):
            folders.setdefault(name.rsplit("/", 1)[0], []).append(name)
    return [name for folder in sorted(folders)
            for name in random.Random(folder).sample(folders[folder], min(CLIPS, len(folders[folder])))]


def download_model(path):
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


def download_clips(names, folder):
    from huggingface_hub import hf_hub_download

    def fetch(name):
        for attempt in range(8):
            try:
                return hf_hub_download(DATASET, name, repo_type="dataset", revision=REVISION, local_dir=folder)
            except Exception as error:  # the site limits how fast files can be read
                if attempt == 7:
                    raise
                time.sleep(15 * (attempt + 1))
    missing = [name for name in names if not (folder / name).is_file()]
    print(f"Downloading {len(missing)} clips...", flush=True)
    with ThreadPoolExecutor(8) as pool:
        for done, _ in enumerate(pool.map(fetch, missing), 1):
            if done % 500 == 0:
                print(f"{done}/{len(missing)} downloaded", flush=True)


def internet_call(wave):
    """Opus at 24 kb/s, the kind of coding used by online calls."""
    def run(arguments, data):
        return subprocess.run(["ffmpeg", "-nostdin", "-v", "error", *arguments], input=data, capture_output=True, check=True).stdout
    raw = ["-f", "f32le", "-ar", str(RATE), "-ac", "1"]
    coded = run([*raw, "-i", "pipe:0", "-c:a", "libopus", "-b:a", "24k", "-f", "ogg", "pipe:1"], wave.astype("<f4").tobytes())
    return np.frombuffer(run(["-i", "pipe:0", *raw, "pipe:1"], coded), "<f4").copy()


def phone_call(wave):
    """8 kHz telephone sound with 8-bit mu-law steps (G.711)."""
    narrow = np.clip(resample_poly(wave, 1, 2), -1, 1)
    steps = np.round((np.sign(narrow) * np.log1p(255 * np.abs(narrow)) / np.log(256) + 1) * 127.5)
    value = steps / 127.5 - 1
    return resample_poly(np.sign(value) * (256 ** np.abs(value) - 1) / 255, 2, 1).astype(np.float32)


def room_echo(wave, seed):
    """A simulated room that differs for each clip: 0.2 to 0.6 s of echo, 0 to 10 dB below the voice."""
    rng = np.random.default_rng(seed)
    length = rng.uniform(0.2, 0.6)
    tail = rng.standard_normal(int(length * RATE)) * np.exp(-6.9 * np.arange(int(length * RATE)) / (length * RATE))
    tail *= np.sqrt(10 ** (-rng.uniform(0, 10) / 10) / np.sum(tail ** 2))
    tail[0] = 1
    changed = fftconvolve(wave, tail)[:len(wave)]
    return (changed * np.sqrt(np.mean(wave ** 2) / max(np.mean(changed ** 2), 1e-12))).astype(np.float32)


def versions(path, name):
    wave, rate = sf.read(path, dtype="float32", always_2d=True)
    wave = wave.mean(axis=1)
    if rate != RATE:
        common = np.gcd(rate, RATE)
        wave = resample_poly(wave, RATE // common, rate // common).astype(np.float32)
    peak = np.abs(wave).max()
    if peak > 0.9:
        wave = wave * (0.9 / peak)  # leave room for coding
    echo = room_echo(wave, int(hashlib.sha256(name.encode()).hexdigest()[:8], 16))
    return (wave, internet_call(wave), phone_call(wave), echo, internet_call(echo))


def score(network, wave):
    """The app's rule: sections of about 4 seconds, averaged, without a short last piece."""
    sections = [wave[start:start + SECTION] for start in range(0, len(wave), SECTION)]
    sections = [piece for index, piece in enumerate(sections) if index == 0 or len(piece) >= SECTION // 2]
    values = []
    for piece in sections:
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
            logits = network(torch.from_numpy(np.ascontiguousarray(piece))[None].cuda())
        values.append(float(logits.float().softmax(-1)[0, 0]))
    return float(np.mean(values))


def report(names, scores):
    """Percentages for each condition, then for each kind of fake and each speaker."""
    fake = np.array([not name.startswith("Bonafide") for name in names])
    kind = np.array([name.split("/")[0] for name in names])
    speaker = np.array([name.split("/")[1] for name in names])
    share = lambda mask: round(float(np.mean(mask)) * 100, 1)
    result = {}
    for column, condition in enumerate(CONDITIONS):
        values = scores[:, column]
        false_alarm, caught, _ = roc_curve(fake, values)
        at = np.argmin(np.abs(false_alarm - (1 - caught)))
        result[condition] = {
            "eer_percent": round(float(false_alarm[at] + 1 - caught[at]) * 50, 2),
            "roc_auc": round(float(roc_auc_score(fake, values)), 4),
            "real_called_real": share(values[~fake] < REAL_BELOW), "real_called_fake": share(values[~fake] >= FAKE_FROM),
            "fake_called_fake": share(values[fake] >= FAKE_FROM), "fake_called_real": share(values[fake] < REAL_BELOW),
            "fake_called_real_by_kind": {name: share(values[kind == name] < REAL_BELOW) for name in sorted(set(kind[fake]))},
            "real_called_fake_by_speaker": {name: share(values[~fake & (speaker == name)] >= FAKE_FROM) for name in sorted(set(speaker))}}
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--part", choices=("development", "test"), default="development")
    part = parser.parse_args().part
    folder = Path.home() / "deepforensics_runs/antideepfake"
    clips = Path.home() / "deepforensics_data/urdu"
    folder.mkdir(parents=True, exist_ok=True)
    if not torch.cuda.is_available():
        raise SystemExit("No GPU found. Stop here and report this.")
    from huggingface_hub import HfApi
    names = choose(HfApi().list_repo_files(DATASET, repo_type="dataset", revision=REVISION), part)
    print(f"{part}: {len(names)} clips. Speakers kept for the final test: {', '.join(TEST_SPEAKERS)}", flush=True)
    download_clips(names, clips)
    download_model(folder / "w2v_large.ckpt")
    network = load_network(folder / "w2v_large.ckpt").cuda()
    saved, rows = folder / f"urdu_{part}_scores.csv", []
    if saved.exists():
        with saved.open(newline="", encoding="utf-8") as source:
            rows = list(csv.reader(source))
        if [row[0] for row in rows] != names[:len(rows)]:
            raise SystemExit(f"{saved} belongs to another run. Move it away first.")
        print(f"Continuing after {len(rows)} clips", flush=True)
    began, first = time.time(), len(rows)
    with ThreadPoolExecutor(4) as pool:
        for start in range(first, len(names), 50):
            block = names[start:start + 50]
            for name, waves in zip(block, pool.map(lambda name: versions(clips / name, name), block)):
                rows.append([name, *(score(network, wave) for wave in waves)])
            with saved.open("w", newline="", encoding="utf-8") as target:
                csv.writer(target).writerows(rows)
            if len(rows) % 200 == 0 or len(rows) == len(names):
                left = (time.time() - began) / (len(rows) - first) * (len(names) - len(rows)) / 60
                print(f"{len(rows)}/{len(names)} clips, about {left:.0f} min left", flush=True)
    scores = np.array([[float(value) for value in row[1:]] for row in rows])
    if not np.isfinite(scores).all():
        raise SystemExit("Some scores are not numbers.")
    result = {"model": "nii-antideepfake-w2v-large", "checkpoint_md5": MD5, "dataset": DATASET, "revision": REVISION,
              "part": part, "clips": len(names), "real": sum(name.startswith("Bonafide") for name in names),
              "results_percent": report(names, scores)}
    (folder / f"urdu_{part}_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps(result, indent=2))
    print("URDU TEST FINISHED")


if __name__ == "__main__":
    main()
