import json
from pathlib import Path

import numpy as np
import pytest

from audio import antideepfake, predict
from audio.rawnet2 import SEGMENT

FOLDER = Path(antideepfake.__file__).parent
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


@pytest.mark.parametrize("name,script", [
    ("antideepfake_itw_test.ipynb", "antideepfake_itw_test.py"),
    ("antideepfake_itw_test_colab.ipynb", "antideepfake_itw_test.py"),
    ("antideepfake_urdu_test_colab.ipynb", "antideepfake_urdu_test.py")])
def test_notebooks_contain_the_current_code(name, script):
    cells = ["".join(cell["source"]) for cell in json.loads((FOLDER / "notebooks" / name).read_text(encoding="utf-8"))["cells"]]
    for path in (FOLDER / "wav2vec.py", FOLDER / "notebooks" / script):
        assert f"%%writefile {path.name}\n{path.read_text(encoding='utf-8')}" in cells


def test_urdu_final_speakers_never_enter_the_development_part(monkeypatch):
    monkeypatch.syspath_prepend(str(FOLDER))
    monkeypatch.syspath_prepend(str(FOLDER / "notebooks"))
    import antideepfake_urdu_test as urdu
    assert urdu.TEST_SPEAKERS == ["Speaker_01", "Speaker_02", "Speaker_04", "Speaker_11", "Speaker_15"]
    files = [f"{kind}/{speaker}/{number}.wav" for kind in ("Spoofed_TTS", "Spoofed_Tacotron")
             for speaker in urdu.SPEAKERS for number in range(60)]
    development, test = urdu.choose(files, "development"), urdu.choose(files, "test")
    assert {name.split("/")[1] for name in test} == set(urdu.TEST_SPEAKERS)
    assert not {name.split("/")[1] for name in development} & set(urdu.TEST_SPEAKERS)
    assert (len(development), len(test)) == (12 * 2 * 50, 5 * 2 * 50)
    assert development == urdu.choose(files[::-1], "development")
