import json

import numpy as np
import pytest

from audio import antideepfake, predict
from audio.rawnet2 import SEGMENT

SUMMARY = {"model_type": "antideepfake-wav2vec2", "model_version": "antideepfake-w2v-test", "checkpoint_file": "m.ckpt"}
MODEL = {"network": None, "threshold": 0.5, "threshold_source": "test"}


def tone(length):
    return (0.1 * np.sin(np.arange(length) / 20)).astype(np.float32)


def test_sections_are_averaged_and_reported_live(monkeypatch):
    lengths, live = [], []
    answers = iter([0.2, 0.9])
    monkeypatch.setattr("audio.wav2vec.fake_probability", lambda network, wave: lengths.append(len(wave)) or next(answers))
    result = predict.predict_samples(SUMMARY, MODEL, tone(SEGMENT + 40000), lambda scores, total: live.append((list(scores), total)))
    assert lengths == [SEGMENT, 40000]  # the last section is not repeated or padded
    assert live == [([0.2], 2), ([0.2, 0.9], 2)]
    assert result["score"] == pytest.approx(0.55) and result["verdict"] == "FAKE" and result["segments"] == 2
    assert result["model_version"] == "antideepfake-w2v-test"


def test_silent_track_gets_no_score(monkeypatch):
    monkeypatch.setattr("audio.wav2vec.fake_probability", lambda *_: pytest.fail("silence must not be scored"))
    result = predict.predict_samples(SUMMARY, MODEL, np.zeros(SEGMENT, np.float32))
    assert result["status"] == "insufficient_evidence" and result["score"] is None


def test_changed_checkpoint_is_rejected(tmp_path):
    (tmp_path / "m.ckpt").write_bytes(b"changed")
    (tmp_path / "threshold.json").write_text(json.dumps({"threshold": 0.5}), encoding="utf-8")
    with pytest.raises(ValueError, match="checksum"):
        antideepfake.load_antideepfake(tmp_path, {**SUMMARY, "checkpoint_sha256": "other"})


@pytest.mark.parametrize("name", ["antideepfake_itw_test.ipynb", "antideepfake_itw_test_colab.ipynb"])
def test_notebooks_contain_the_current_code(name):
    from pathlib import Path
    folder = Path(antideepfake.__file__).parent
    cells = ["".join(cell["source"]) for cell in json.loads((folder / "notebooks" / name).read_text(encoding="utf-8"))["cells"]]
    for path in (folder / "wav2vec.py", folder / "notebooks/antideepfake_itw_test.py"):
        assert f"%%writefile {path.name}\n{path.read_text(encoding='utf-8')}" in cells
