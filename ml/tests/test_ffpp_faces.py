"""Face-crop B4 pipeline on synthetic data; no accuracy claims."""
from types import SimpleNamespace

import cv2
import numpy as np
import pytest
import torch

from backend.config import selected_ffpp_run
from ml import extract_ffpp_faces as extraction
from ml import faces, predict_ffpp, register_ffpp
from ml import train_ffpp_faces as training
from ml.common import read_json, write_json


def make_tree(root, pairs=12):
    for kind, names in {"original_sequences/youtube": [f"{i:03d}" for i in range(2 * pairs)],
                        **{f"manipulated_sequences/{k}": [f"{2*i:03d}_{2*i+1:03d}" for i in range(pairs)]
                           for k in ("Deepfakes", "FaceSwap")}}.items():
        folder = root / kind / "c23/videos"
        folder.mkdir(parents=True)
        for name in names:
            (folder / f"{name}.mp4").write_bytes(b"x")


def test_sources_never_cross_splits_and_old_manifest_is_checked(tmp_path):
    make_tree(tmp_path)
    mapping = extraction.split_by_source(tmp_path, "c23", 42)
    rows, skipped = extraction.list_videos(tmp_path, "c23", mapping)
    assert len(rows) == 48 and not skipped
    seen = {}
    for row in rows:
        for source in row["path"].replace("\\", "/").rsplit("/", 1)[-1][:-4].split("_"):
            assert seen.setdefault(source, row["split"]) == row["split"]
    old = {"train": [], "val": [], "test": []}
    for row in rows:
        old[row["split"]].append({"path": row["path"], "label": row["label"]})
    write_json(tmp_path / "old.json", old)
    assert extraction.check_old_manifest(rows, tmp_path / "old.json") == 36
    old["train"], old["test"] = old["test"], old["train"]
    write_json(tmp_path / "old.json", old)
    with pytest.raises(ValueError, match="differs"):
        extraction.check_old_manifest(rows, tmp_path / "old.json")


def test_sampling_is_half_real_and_equal_per_manipulation():
    videos = [{"kind": kind, "label": int(kind != "original"), "crops": ["x"] * crops}
              for kind, crops in [("original", 4), ("original", 16), ("A", 8), ("A", 8), ("A", 2), ("B", 5)]]
    weights = iter(training.balanced_weights(videos))
    share = {}
    for video in videos:
        share[video["kind"]] = share.get(video["kind"], 0) + sum(next(weights) for _ in video["crops"])
    assert share == pytest.approx({"original": .5, "A": .25, "B": .25})


def test_threshold_and_metrics_use_fake_as_positive():
    videos = [{"kind": "original", "label": 0}] * 4 + [{"kind": "A", "label": 1}] * 2 + [{"kind": "B", "label": 1}] * 2
    scores = np.array([.1, .2, .2, .6, .5, .55, .8, .9])
    threshold, bands = training.choose_threshold(videos, scores)
    report = training.measure(videos, scores, threshold)
    assert .2 < threshold < .5 and bands["real_below"] <= bands["fake_from"]
    assert report["real_flagged_fake"] == .25 and report["fakes_missed"] == 0
    assert report["balanced_accuracy"] == pytest.approx(.875)


@pytest.fixture
def face_dataset(tmp_path):
    random = np.random.default_rng(0)
    settings = {**extraction.FACE_SETTINGS, "image_size": 64}
    videos = []
    for split in ("train", "val", "test"):
        for number in range(6):
            label = number % 2
            folder = tmp_path / "faces" / f"{split}{number}"
            folder.mkdir(parents=True)
            crops = []
            for frame in range(4):
                image = random.integers(0, 90, (64, 64, 3), dtype=np.uint8) + np.uint8(label * 120)
                cv2.imwrite(str(folder / f"{frame}.jpg"), image)
                crops.append(f"{split}{number}/{frame}.jpg")
            videos.append({"video": str(number), "kind": "Deepfakes" if label else "original", "label": label,
                           "split": split, "status": "usable", "crops": crops})
    write_json(tmp_path / "faces/index.json", {"compression": "c23", "face_settings": settings, "videos": videos})
    return tmp_path


def options(root, epochs=2):
    return SimpleNamespace(faces=root / "faces", output=root / "run", run=root / "run", batch_size=4, workers=0, allow_cpu=True,
                           epochs=epochs, samples=8, lr=1e-4, patience=5, seed=1, no_pretrained=True)


def test_train_resume_test_register_and_predict(face_dataset, monkeypatch):
    run = face_dataset / "run"
    real_save, calls = training.save, []

    def interrupted(path, value):
        real_save(path, value)
        calls.append(path.name)
        if path.name == "last.pt" and calls.count("last.pt") == 1:
            raise KeyboardInterrupt
    monkeypatch.setattr(training, "save", interrupted)
    with pytest.raises(KeyboardInterrupt):
        training.train(options(face_dataset))
    training.train(options(face_dataset))
    lines = (run / "metrics.jsonl").read_text().splitlines()
    assert ['"epoch": 1' in lines[0], '"epoch": 2' in lines[1], len(lines)] == [True, True, 2]
    training.test(options(face_dataset))
    assert read_json(run / "test_report.json")["test_videos_scored"] == 6
    with pytest.raises(SystemExit, match="Already tested"):
        training.test(options(face_dataset))

    assert register_ffpp.register(run)["model_version"] == training.MODEL_VERSION
    crops = [{"image": np.full((64, 64, 3), 40 * i, np.uint8), "frame_index": i, "timestamp": float(i)} for i in range(5)]
    monkeypatch.setattr(faces, "ensure_detector", lambda _: "unused")
    monkeypatch.setattr(faces, "FaceCropper", lambda *_: SimpleNamespace(sample_video=lambda _: (crops, [])))
    result = predict_ffpp.predict_video_ffpp(run, "clip.mp4")
    checkpoint = torch.load(run / "best.pt", weights_only=False)
    network = predict_ffpp.build_network(checkpoint)
    with torch.no_grad():
        expected = torch.softmax(network(torch.stack([training.to_tensor(c["image"]) for c in crops])), 1)[:, 1].mean()
    assert result["score"] == pytest.approx(float(expected), abs=1e-5)
    assert result["method"] == "face_crop" and len(result["evidence"]) == 4
    assert result["threshold"] == checkpoint["threshold"]
    del crops[3:]
    assert predict_ffpp.predict_video_ffpp(run, "clip.mp4")["status"] == "unavailable"


def test_app_prefers_the_face_model_only_when_registered(tmp_path):
    assert selected_ffpp_run(tmp_path).name == "ffpp_b4"
    write_json(tmp_path / "data/runs/ffpp_b4_faces/integration.json", {})
    assert selected_ffpp_run(tmp_path).name == "ffpp_b4_faces"
