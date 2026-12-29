import json
from pathlib import Path

import numpy as np
import pytest
from scipy.signal import butter, sosfilt

from audio.notebooks import rawnet2_v2 as v2

NOTEBOOKS = Path(v2.__file__).parent


def voice(seconds, seed=0):
    rng = np.random.default_rng(seed)
    return (0.2 * np.sin(np.arange(int(seconds * v2.RATE)) * 0.15) + 0.02 * rng.standard_normal(int(seconds * v2.RATE))).astype(np.float32)


def test_only_the_quiet_edges_are_removed():
    speech = np.concatenate([voice(1), np.zeros(8000, np.float32), voice(1, 1)])
    clip = np.concatenate([np.full(16000, 0.001, np.float32), speech, np.full(4800, 0.001, np.float32)])
    start, end = v2.speech_edges(clip)
    assert (start, end) == (16000, 16000 + len(speech))
    assert v2.speech_edges(speech) == (0, len(speech))
    assert v2.speech_edges(np.zeros(1000, np.float32)) == (0, 1000)


def test_crops_are_random_repeatable_and_keep_the_input_size():
    ramp = np.arange(200000, dtype=np.float32)
    starts = set()
    for seed in range(20):
        crop = v2.random_crop(ramp, np.random.default_rng(seed), False)
        assert crop.shape == (v2.SEGMENT,) and np.all(np.diff(crop) == 1)
        starts.add(crop[0])
    assert len(starts) > 15
    short = v2.random_crop(ramp[:1000], np.random.default_rng(0), False)
    np.testing.assert_array_equal(short[:1000], short[1000:2000])


@pytest.mark.parametrize("effect", [v2.opus, v2.aac, v2.phone, v2.add_echo, v2.add_noise])
def test_each_effect_keeps_timing_and_level(effect):
    band = butter(4, [600, 2800], "bandpass", fs=v2.RATE, output="sos")
    speech = sosfilt(band, voice(2) + 0.5 * np.random.default_rng(1).standard_normal(2 * v2.RATE)).astype(np.float32) * 0.5
    changed = np.asarray(effect(speech.copy(), np.random.default_rng(3)))
    assert abs(len(changed) - len(speech)) <= 1024 and np.isfinite(changed).all()
    size = min(len(changed), len(speech))
    lag = np.argmax(np.correlate(changed[4000:20000], speech[4100:19900], "valid")) - 100
    assert abs(lag) <= 8
    assert 0.4 < v2.rms(changed[:size]) / v2.rms(speech[:size]) < 1.6


def test_call_effects_never_see_the_label_and_repeat_exactly():
    speech = voice(6)
    for seed in range(12):
        first = v2.random_crop(speech, np.random.default_rng(seed), True)
        assert first.shape == (v2.SEGMENT,) and first.dtype == np.float32 and np.isfinite(first).all()
        np.testing.assert_array_equal(first, v2.random_crop(speech, np.random.default_rng(seed), True))


def test_equal_error_rate():
    labels = np.array([0] * 10 + [1] * 10)
    assert v2.eer(labels, np.linspace(0, 1, 20))[0] == 0
    swapped = np.concatenate([np.linspace(0, .4, 9), [.9], [.1], np.linspace(.6, 1, 9)])
    assert v2.eer(labels, swapped)[0] == pytest.approx(0.1)


def test_the_notebook_holds_this_exact_script():
    cells = json.loads((NOTEBOOKS / "rawnet2_v2_training.ipynb").read_text(encoding="utf-8"))["cells"]
    written = [cell for cell in cells if "".join(cell["source"]).startswith("%%writefile")]
    assert len(written) == 1
    script = (NOTEBOOKS / "rawnet2_v2.py").read_text(encoding="utf-8")
    assert "".join(written[0]["source"]).split("\n", 1)[1].strip() == script.strip()
