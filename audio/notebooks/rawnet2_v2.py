"""Train and compare RawNet2 v2 on the university GPU.

v1 learned the quiet edges of the ASVspoof clips instead of the voice. See
audio/experiments/rawnet2_call_conditions_2026-12-29.md. v2 removes those edges
from both classes, takes random crops, and applies the same call effects to both.

Training uses only the 2019 LA training split. The epoch and threshold come only
from the 2019 LA development split. The test sets are opened once, at the end.

    python rawnet2_v2.py prepare    decode and trim train and dev into one cache
    python rawnet2_v2.py train      train, or continue after an interruption
    python rawnet2_v2.py export     choose the threshold on dev, write the app files
    python rawnet2_v2.py test       score v1 and v2 once on the same test sets
    python rawnet2_v2.py approve    record the team's decision to use v2 in the app
"""
import argparse
import csv
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from scipy.signal import butter, fftconvolve, resample_poly, sosfilt
from sklearn.metrics import roc_auc_score, roc_curve
from torch.utils.data import DataLoader, Dataset

RATE, SEGMENT, SEED = 16000, 64600, 2026
FRAME = 160            # 10 ms
QUIET = 0.05           # a frame is quiet below 5% of the loudest frame
MARGIN = 8000          # extra audio, so a crop starts inside the echo
SCORE_LIMITS = (0.30, 0.50, 0.65)
SOURCES = {"train": ("train", "trn"), "dev": ("dev", "trl"), "eval": ("eval", "trl")}


# ---------- files

def write_json(path, value):
    temporary = Path(path).with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2), encoding="utf-8")
    os.replace(temporary, path)


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as source:
        for block in iter(lambda: source.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def load_audio(path):
    try:
        audio, rate = sf.read(str(path), dtype="float32", always_2d=True)
    except RuntimeError:  # Some libsndfile versions reject FLAC files that FFmpeg can read.
        return np.frombuffer(ffmpeg(["-i", str(path), *RAW, "pipe:1"]), "<f4").copy()
    audio = audio.mean(axis=1)
    return audio if rate == RATE else resample_poly(audio, RATE, rate).astype(np.float32)


def protocol_path(la, split):
    folder, kind = SOURCES[split]
    return Path(la) / "ASVspoof2019_LA_cm_protocols" / f"ASVspoof2019.LA.cm.{folder}.{kind}.txt"


def protocol_2019(la, split):
    """Rows of (path, label, speaker, attack). Label 0 is fake and 1 is real, as in v1."""
    rows = []
    for line in protocol_path(la, split).read_text().splitlines():
        if line.strip():
            speaker, name, _, attack, key = line.split()
            path = Path(la) / f"ASVspoof2019_LA_{split}" / "flac" / f"{name}.flac"
            rows.append((path, int(key == "bonafide"), speaker, attack))
    return rows


# ---------- quiet edges and call effects

def speech_edges(audio):
    """Start and end sample after removing the quiet part at each end."""
    count = len(audio) // FRAME
    if count == 0:
        return 0, len(audio)
    frames = audio[:count * FRAME].astype(np.float64).reshape(count, FRAME)
    level = np.sqrt((frames ** 2).mean(axis=1))
    loud = np.flatnonzero(level >= QUIET * level.max())
    if level.max() == 0:
        return 0, len(audio)
    end = len(audio) if loud[-1] == count - 1 else (loud[-1] + 1) * FRAME
    return int(loud[0] * FRAME), int(end)


def fit(audio):
    """First 64,600 samples; short clips repeat, as in v1 and in the app."""
    return np.tile(audio, SEGMENT // len(audio) + 1)[:SEGMENT] if len(audio) < SEGMENT else audio[:SEGMENT]


def rms(audio):
    return float(np.sqrt(np.mean(np.square(audio, dtype=np.float64)))) + 1e-9


def add_echo(audio, rng):
    decay = rng.uniform(0.1, 0.9)
    times = np.arange(int(decay * RATE)) / RATE
    tail = rng.standard_normal(len(times)) * np.exp(-6.9 * times / decay)
    tail[:int(rng.uniform(0.001, 0.02) * RATE)] = 0
    tail *= 10 ** (-rng.uniform(-5, 15) / 20) / np.sqrt(np.sum(tail ** 2) + 1e-12)
    tail[0] = 1.0
    echoed = fftconvolve(audio, tail)[:len(audio)]
    return echoed * rms(audio) / rms(echoed)


def add_noise(audio, rng):
    """White to brown noise at 5 to 30 dB below the speech."""
    spectrum = np.fft.rfft(rng.standard_normal(len(audio)))
    spectrum /= np.maximum(np.arange(len(spectrum)), 1) ** (rng.uniform(0, 2) / 2)
    noise = np.fft.irfft(spectrum, len(audio))
    return audio + noise * rms(audio) / rms(noise) * 10 ** (-rng.uniform(5, 30) / 20)


def ffmpeg(arguments, data=None):
    from imageio_ffmpeg import get_ffmpeg_exe

    return subprocess.run([get_ffmpeg_exe(), "-nostdin", "-v", "error", *arguments], input=data,
                          capture_output=True, check=True, timeout=60).stdout


RAW = ("-f", "f32le", "-ar", str(RATE), "-ac", "1")


def through_codec(audio, encoder, container):
    packed = ffmpeg([*RAW, "-i", "pipe:0", "-threads", "1", *encoder, "-f", container, "pipe:1"], audio.astype("<f4").tobytes())
    return np.frombuffer(ffmpeg(["-i", "pipe:0", *RAW, "pipe:1"], packed), "<f4")


def opus(audio, rng):
    return through_codec(audio, ["-c:a", "libopus", "-application", "voip", "-b:a", f"{rng.choice([12, 16, 24, 32])}k"], "ogg")


def aac(audio, rng):
    # The encoder adds 1,024 silent samples at the start.
    return through_codec(audio, ["-c:a", "aac", "-b:a", f"{rng.choice([24, 32, 64, 96])}k"], "adts")[1024:]


def phone(audio, rng):
    """8 kHz telephone band with 8-bit mu-law or A-law steps."""
    band = sosfilt(butter(4, [300, 3400], "bandpass", fs=8000, output="sos"), resample_poly(audio, 1, 2))
    x = np.clip(band, -1, 1)
    if rng.random() < 0.5:
        y = np.sign(x) * np.log1p(255 * np.abs(x)) / np.log(256)
        y = np.round(y * 127) / 127
        x = np.sign(y) * (256 ** np.abs(y) - 1) / 255
    else:
        scale, size = 1 + np.log(87.6), np.abs(x)
        y = np.where(size < 1 / 87.6, 87.6 * size, 1 + np.log(np.maximum(87.6 * size, 1))) / scale
        y = np.round(y * 127) / 127
        x = np.sign(x) * np.where(y < 1 / scale, y * scale / 87.6, np.exp(y * scale - 1) / 87.6)
    return resample_poly(x, 2, 1)


def call_effects(audio, rng):
    """Random call conditions. The label is never passed in, so both classes get the same mix."""
    length = len(audio)
    if rng.random() < 0.5:
        audio = add_echo(audio, rng)
    if rng.random() < 0.5:
        audio = add_noise(audio, rng)
    if rng.random() < 0.8:
        audio = audio / rms(audio) * 10 ** (rng.uniform(-45, -12) / 20)
    audio = np.clip(audio, -1, 1).astype(np.float32)
    if rng.random() < 0.5:
        codec = (opus, phone, aac)[rng.choice(3, p=[0.4, 0.4, 0.2])]
        audio = np.asarray(codec(audio, rng), np.float32)
        audio = np.pad(audio, (0, max(0, length - len(audio))))[:length]
    return audio


def random_crop(speech, rng, effects):
    """Trimmed speech, a random 64,600-sample crop, and call effects."""
    room = MARGIN if effects else 0
    start = int(rng.integers(0, max(0, len(speech) - SEGMENT) + 1))
    first = max(0, start - room)
    piece = speech[first:start + SEGMENT]
    if effects:
        piece = call_effects(piece, rng)
    return fit(piece[start - first:]).astype(np.float32)


# ---------- cache

def _decode(row):
    audio = load_audio(row[0])
    start, end = speech_edges(audio)
    return np.round(np.clip(audio, -1, 32767 / 32768) * 32768).astype("<i2"), start, end


def prepare(args):
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    audit = {"track": "2019_LA", "source": "Official ASVspoof 2019 LA archive on the university server",
             "edge_rule": "10 ms frames below 5% of the loudest frame removed at both ends of every clip"}
    speakers = {}
    for split in ("train", "dev"):
        rows, sound, index = protocol_2019(args.la, split), work / f"{split}.i2", work / f"{split}.npz"
        speakers[split] = {row[2] for row in rows}
        if not index.exists():
            offsets, starts, ends, total, began = [0], [], [], 0, time.time()
            with ThreadPoolExecutor(args.workers) as pool, sound.open("wb") as output:
                for at in range(0, len(rows), 1000):
                    for audio, start, end in pool.map(_decode, rows[at:at + 1000]):
                        output.write(audio.tobytes())
                        total += len(audio)
                        offsets.append(total), starts.append(start), ends.append(end)
                    print(f"{split}: {len(starts)}/{len(rows)} clips, {time.time() - began:.0f} s", flush=True)
            temporary = work / f"{split}.partial.npz"
            np.savez(temporary, offsets=offsets, starts=starts, ends=ends, labels=[row[1] for row in rows])
            os.replace(temporary, index)
        data = np.load(index)
        labels, length = data["labels"], (data["ends"] - data["starts"]) / RATE
        removed = np.diff(data["offsets"]) / RATE - length
        attacks = [row[3] for row in rows]
        audit["validation" if split == "dev" else split] = {
            "rows": len(rows), "labels": {"real": int(labels.sum()), "fake": int((labels == 0).sum())},
            "protocol_sha256": sha256(protocol_path(args.la, split)), "speakers": sorted(speakers[split]),
            "systems": {name: attacks.count(name) for name in sorted(set(attacks))},
            "median_seconds_removed": {"real": round(float(np.median(removed[labels == 1])), 3),
                                       "fake": round(float(np.median(removed[labels == 0])), 3)},
            "median_seconds_left": {"real": round(float(np.median(length[labels == 1])), 3),
                                    "fake": round(float(np.median(length[labels == 0])), 3)},
            # 0.5 means that clip length alone cannot separate the classes.
            "auc_from_length_alone": round(float(roc_auc_score(labels == 0, length)), 3)}
    if speakers["train"] & speakers["dev"]:
        raise ValueError("Train and dev share speakers.")
    audit["shared_speakers"] = 0
    write_json(work / "dataset_audit.json", audit)
    build_dev(args)
    print(json.dumps({key: {k: v for k, v in audit[key].items() if k not in ("speakers", "systems")}
                      for key in ("train", "validation")}, indent=2))


class Clips(Dataset):
    """One split from the cache. The random choices depend only on the seed, epoch and clip."""

    def __init__(self, work, split, mode, epoch=0):
        data = np.load(Path(work) / f"{split}.npz")
        self.offsets, self.starts, self.ends = data["offsets"], data["starts"], data["ends"]
        self.labels, self.sound = data["labels"], str(Path(work) / f"{split}.i2")
        self.mode, self.epoch, self.memory = mode, epoch, None

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, i):
        if self.memory is None:
            self.memory = np.memmap(self.sound, "<i2", "r")
        first = self.offsets[i]
        if self.mode == "original":
            audio = self.memory[first:self.offsets[i + 1]]
        else:
            audio = self.memory[first + self.starts[i]:first + self.ends[i]]
        audio = audio.astype(np.float32) / 32768
        if self.mode == "call":
            audio = random_crop(audio, np.random.default_rng([SEED, self.epoch, i]), True)
        return torch.from_numpy(fit(audio).copy()), int(self.labels[i])


class Fixed(Dataset):
    """The dev set with call effects. It is made once, so every epoch sees the same clips."""

    def __init__(self, work):
        self.path, self.labels, self.memory = str(Path(work) / "dev_call.npy"), np.load(Path(work) / "dev.npz")["labels"], None

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, i):
        if self.memory is None:
            self.memory = np.load(self.path, mmap_mode="r")
        return torch.from_numpy(self.memory[i].astype(np.float32) / 32768), int(self.labels[i])


def loader(dataset, args, shuffle=False, seed=0):
    return DataLoader(dataset, args.batch, shuffle=shuffle, drop_last=shuffle, num_workers=args.workers,
                      pin_memory=args.device == "cuda", generator=torch.Generator().manual_seed(seed))


def build_dev(args):
    path = Path(args.work) / "dev_call.npy"
    if path.exists():
        return
    source, temporary = Clips(args.work, "dev", "call", epoch=1_000_000), Path(args.work) / "dev_call.partial.npy"
    output = np.lib.format.open_memmap(temporary, "w+", "<i2", (len(source), SEGMENT))
    at, began = 0, time.time()
    for batch, _ in loader(source, args):
        output[at:at + len(batch)] = np.round(np.clip(batch.numpy(), -1, 32767 / 32768) * 32768)
        at += len(batch)
        if at % (args.batch * 100) == 0:
            print(f"dev with call effects: {at}/{len(source)}, {time.time() - began:.0f} s", flush=True)
    output.flush()
    del output
    os.replace(temporary, path)


# ---------- model

def new_model(code, device):
    spec = importlib.util.spec_from_file_location("rawnet2_model", code)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    config = {"nb_samp": SEGMENT, "first_conv": 1024, "in_channels": 1, "filts": [20, [20, 20], [20, 128], [128, 128]],
              "blocks": [2, 4], "nb_fc_node": 1024, "gru_node": 1024, "nb_gru_layer": 3, "nb_classes": 2}
    return module.RawNet(config, device).to(device)


def load_model(code, weights, device):
    model = new_model(code, device)
    model.load_state_dict(torch.load(weights, map_location=device, weights_only=True), strict=True)
    return model.eval()


@torch.inference_mode()
def fake_scores(models, batches, device):
    """P(fake) from each model for every clip, plus fake=1 labels."""
    scores, labels = [[] for _ in models], []
    for audio, label in batches:
        audio = audio.to(device, non_blocking=True)
        for kept, model in zip(scores, models):
            kept.append(model(audio)[:, 0].exp().cpu().numpy())
        labels.append(1 - np.asarray(label))
    return [np.concatenate(kept) for kept in scores], np.concatenate(labels)


def eer(labels, scores):
    false_alarm, found, limits = roc_curve(labels, scores)
    i = int(np.argmin(np.abs(false_alarm - (1 - found))))
    return float((false_alarm[i] + 1 - found[i]) / 2), float(limits[i])


def measure(labels, scores, threshold):
    result = {"clips": len(labels), "real": int((labels == 0).sum()), "fake": int((labels == 1).sum()),
              "eer_percent": round(eer(labels, scores)[0] * 100, 3),
              "roc_auc": round(float(roc_auc_score(labels, scores)), 4), "at": {}}
    for limit in sorted({*SCORE_LIMITS, threshold}):
        result["at"][f"{limit:.6g}"] = {
            "real_flagged_percent": round(float(np.mean(scores[labels == 0] >= limit)) * 100, 3),
            "fake_missed_percent": round(float(np.mean(scores[labels == 1] < limit)) * 100, 3)}
    return result


# ---------- training

def train(args):
    work, run = Path(args.work), Path(args.run)
    run.mkdir(parents=True, exist_ok=True)
    if (run / "export").exists():
        raise SystemExit("This run is already exported. Use a new --run folder for another experiment.")
    settings = {"batch": args.batch, "learning_rate": 1e-4, "weight_decay": 1e-4, "class_weights": [0.1, 0.9],
                "seed": SEED, "start": "random weights", "model_code_sha256": sha256(args.code)}
    torch.manual_seed(SEED)
    model = new_model(args.code, args.device)
    optimizer = torch.optim.Adam(model.parameters(), lr=1e-4, weight_decay=1e-4)
    criterion = torch.nn.CrossEntropyLoss(weight=torch.tensor([0.1, 0.9], device=args.device))
    history, last = [], run / "last.pt"
    if last.exists():
        saved = torch.load(last, map_location=args.device, weights_only=True)
        if saved["settings"] != settings:
            raise SystemExit("The saved run used other settings. Use a new --run folder.")
        model.load_state_dict(saved["model"])
        optimizer.load_state_dict(saved["optimizer"])
        history = saved["history"]
        print(f"Continuing after epoch {len(history) - 1}", flush=True)
    dev = loader(Fixed(work), args)
    for epoch in range(len(history), args.epochs):
        best = min(range(len(history)), key=lambda i: history[i]["dev_eer"], default=0)
        if len(history) - 1 - best >= args.patience:
            print(f"Stopped: no better dev result for {args.patience} epochs.", flush=True)
            break
        began, total, seen = time.time(), 0.0, 0
        batches = loader(Clips(work, "train", "call", epoch), args, shuffle=True, seed=SEED + epoch)
        model.train()
        for step, (audio, label) in enumerate(batches, 1):
            audio, label = audio.to(args.device, non_blocking=True), label.to(args.device)
            loss = criterion(model(audio), label)
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            total, seen = total + loss.item() * len(audio), seen + len(audio)
            if step % 100 == 0:
                print(f"  epoch {epoch}: {step}/{len(batches)}, loss {total / seen:.4f}, {time.time() - began:.0f} s", flush=True)
        if not np.isfinite(total):
            raise SystemExit("The loss is not a number. last.pt still holds the previous epoch.")
        model.eval()
        (scores,), labels = fake_scores([model], dev, args.device)
        rate, _ = eer(labels, scores)
        better = not history or rate < min(row["dev_eer"] for row in history)
        history.append({"epoch": epoch, "loss": total / seen, "dev_eer": rate, "minutes": (time.time() - began) / 60})
        if better:
            torch.save(model.state_dict(), run / "best.tmp")
            os.replace(run / "best.tmp", run / "best.pth")
        torch.save({"model": model.state_dict(), "optimizer": optimizer.state_dict(), "history": history,
                    "settings": settings}, run / "last.tmp")
        os.replace(run / "last.tmp", last)
        write_json(run / "history.json", history)
        print(f"epoch {epoch}: loss {total / seen:.4f} | dev EER with call effects {rate * 100:.2f}% | "
              f"{history[-1]['minutes']:.1f} min{' | best so far' if better else ''}", flush=True)
    print("TRAINING FINISHED", flush=True)


# ---------- app files

def export(args):
    work, run = Path(args.work), Path(args.run)
    folder, history = run / "export", read_json(run / "history.json")
    if folder.exists():
        raise SystemExit(f"Already exported: {folder}")
    best = min(history, key=lambda row: row["dev_eer"])
    model = load_model(args.code, run / "best.pth", args.device)
    (scores,), labels = fake_scores([model], loader(Fixed(work), args), args.device)
    rate, threshold = eer(labels, scores)
    if abs(rate - best["dev_eer"]) > 0.002:
        raise SystemExit("best.pth does not match the best epoch in history.json.")
    threshold = float(np.clip(threshold, 1e-6, 1 - 1e-6))
    development = {"trimmed_with_call_effects": measure(labels, scores, threshold)}
    for mode in ("trimmed", "original"):
        (other,), labels = fake_scores([model], loader(Clips(work, "dev", mode), args), args.device)
        development[mode] = measure(labels, other, threshold)
    partial = run / "export.partial"
    shutil.rmtree(partial, ignore_errors=True)
    partial.mkdir()
    shutil.copy2(run / "best.pth", partial / "rawnet2_v2.pth")
    shutil.copy2(args.code, partial / "model.py")
    shutil.copy2(work / "dataset_audit.json", partial / "dataset_audit.json")
    checksum = sha256(partial / "rawnet2_v2.pth")
    version = f"rawnet2-v2-asv19la-epoch{best['epoch']}-{checksum[:12]}"
    source = "ASVspoof 2019 LA development set, quiet edges removed and call effects added, EER point"
    write_json(partial / "threshold.json", {"threshold": threshold, "selected_on": source, "checkpoint": "rawnet2_v2.pth"})
    write_json(partial / "training_summary.json", {
        "status": "trained", "model_type": "rawnet2", "model_version": version, "track": "ASVspoof 2019 LA",
        "training_type": "RawNet2 from random weights; quiet edges removed, random crops, and echo, noise, volume and codecs applied equally to both classes",
        "selected_candidate": f"epoch {best['epoch']} of {len(history)}: lowest development EER",
        "feature_version": "raw-waveform-64600-v1", "checkpoint_file": "rawnet2_v2.pth", "checkpoint_sha256": checksum,
        "model_code_sha256": sha256(partial / "model.py"), "selection_split": "ASVspoof 2019 LA development",
        "script_sha256": sha256(__file__), "development": development, "history": history,
        "evaluation_note": "Development results selected the epoch and threshold. They are not test results."})
    write_json(partial / "release_decision.json", {
        "release_approved": False, "no_test_retuning": True, "candidate_model": version,
        "decision_basis": "Not decided. Run the test step, then approve or reject.",
        "candidate_test": {"purpose": "test", "model_version": version, "checkpoint_sha256": checksum, "tests": {}}})
    os.replace(partial, folder)
    print(json.dumps({"model_version": version, "threshold": threshold, "development": development}, indent=2))


# ---------- final tests

class Files(Dataset):
    def __init__(self, rows, trim):
        self.rows, self.trim = rows, trim

    def __len__(self):
        return len(self.rows)

    def __getitem__(self, i):
        audio = load_audio(self.rows[i][0])
        if self.trim:
            start, end = speech_edges(audio)
            audio = audio[start:end]
        return torch.from_numpy(fit(audio).astype(np.float32)), self.rows[i][1]


def rows_2021(folder):
    rows = []
    for line in (Path(folder) / "keys/LA/CM/trial_metadata.txt").read_text().splitlines():
        part = line.split()
        rows.append((Path(folder) / "ASVspoof2021_LA_eval/flac" / f"{part[1]}.flac", int(part[5] == "bonafide"), part[7]))
    return rows


def rows_wild(folder):
    table = next(Path(folder).rglob("meta.csv"))
    with table.open(newline="", encoding="utf-8") as source:
        return [(table.parent / row["file"], int(row["label"] == "bona-fide"), "all") for row in csv.DictReader(source)]


def test(args):
    folder = Path(args.run) / "export"
    summary, decision = read_json(folder / "training_summary.json"), read_json(folder / "release_decision.json")
    weights = folder / "rawnet2_v2.pth"
    if sha256(weights) != summary["checkpoint_sha256"]:
        raise SystemExit("The exported checkpoint changed after export.")
    results = decision["candidate_test"]["tests"]
    limits = {"v1": 0.5, "v2": read_json(folder / "threshold.json")["threshold"]}
    sets = {"2019_eval_original": (lambda: protocol_2019(args.la, "eval"), False),
            "2019_eval_edges_removed": (lambda: protocol_2019(args.la, "eval"), True),
            "2021_la": (lambda: rows_2021(args.la21), False),
            "in_the_wild": (lambda: rows_wild(args.wild), False)}
    models = [load_model(args.code, args.v1, args.device), load_model(args.code, weights, args.device)]
    for name in args.sets or sets:
        if name in results:
            print(f"{name}: already measured, not run again")
            continue
        rows = sets[name][0]()
        missing = [row[0] for row in rows if not row[0].is_file()]
        if missing:
            raise SystemExit(f"{name}: {len(missing)} of {len(rows)} files are missing, for example {missing[0]}")
        print(f"{name}: {len(rows)} clips", flush=True)
        scores, labels = fake_scores(models, loader(Files(rows, sets[name][1]), args), args.device)
        np.savez(folder.parent / f"test_{name}.npz", v1=scores[0], v2=scores[1], fake=labels)
        groups = np.array([row[2] for row in rows]) if name == "2021_la" else np.full(len(rows), "all")
        results[name] = {}
        for group in sorted(set(groups)):  # The official 2021 number uses the "eval" group.
            keep = groups == group
            results[name][group] = {model: measure(labels[keep], values[keep], limits[model])
                                    for model, values in zip(("v1", "v2"), scores)}
        write_json(folder / "release_decision.json", decision)
    for name, groups in results.items():
        for group, pair in groups.items():
            for model, value in pair.items():
                at = value["at"][f"{limits[model]:.6g}"]
                print(f"{name:24} {group:9} {model} | EER {value['eer_percent']:6.2f}% | AUC {value['roc_auc']:.4f} | "
                      f"real flagged {at['real_flagged_percent']:6.2f}% | fake missed {at['fake_missed_percent']:6.2f}%")


def approve(args):
    path = Path(args.run) / "export/release_decision.json"
    decision = read_json(path)
    if not decision["candidate_test"]["tests"]:
        raise SystemExit("Run the test step first.")
    if not args.reason:
        raise SystemExit("Give the team's reason with --reason.")
    decision.update(release_approved=True, decided_on=date.today().isoformat(), decision_basis=args.reason)
    write_json(path, decision)
    print("Approved:", decision["candidate_model"])


def main(arguments=None):
    home = Path.home()
    baseline = home / "asvspoof2021-baseline/LA/Baseline-RawNet2"
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("step", choices=("prepare", "train", "export", "test", "approve"))
    parser.add_argument("--la", default=home / "deepforensics_data/asvspoof2019/extracted/LA")
    parser.add_argument("--la21", default=home / "deepforensics_data/asvspoof2021")
    parser.add_argument("--wild", default=home / "deepforensics_data/in_the_wild")
    parser.add_argument("--work", default=home / "deepforensics_data/rawnet2_v2_cache")
    parser.add_argument("--run", default=home / "deepforensics_runs/rawnet2_v2")
    parser.add_argument("--code", default=baseline / "model.py")
    parser.add_argument("--v1", default=baseline / "models/model_LA_weighted_CCE_100_32_0.0001/epoch_96.pth")
    parser.add_argument("--epochs", type=int, default=100)
    parser.add_argument("--patience", type=int, default=15)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--workers", type=int, default=min(12, max(1, (os.cpu_count() or 2) - 2)))
    parser.add_argument("--device", default="cuda" if torch.cuda.is_available() else "cpu")
    parser.add_argument("--sets", nargs="*", help="only these test sets")
    parser.add_argument("--reason", default="")
    args = parser.parse_args(arguments)
    {"prepare": prepare, "train": train, "export": export, "test": test, "approve": approve}[args.step](args)


if __name__ == "__main__":
    main()
