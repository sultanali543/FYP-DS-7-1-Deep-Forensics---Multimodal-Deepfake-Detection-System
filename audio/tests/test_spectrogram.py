"""Spectrogram correctness on generated tones; no model accuracy claims."""
import base64

import cv2
import numpy as np
import pytest

from audio import predict, spectrogram


def tone(hertz, seconds, level=0.3):
    return (level * np.sin(2 * np.pi * hertz * np.arange(int(seconds * 16000)) / 16000)).astype(np.float32)


@pytest.mark.parametrize("seconds", [0.5, 3, 60])
def test_tones_appear_at_the_right_frequency_and_time(seconds):
    samples = np.concatenate([tone(1000, seconds / 2), tone(6000, seconds / 2)])
    levels = spectrogram.spectrogram_db(samples)
    assert levels.shape[0] == 257 and levels.shape[1] <= spectrogram.WIDTH
    assert levels.max() <= 1e-4 and levels.min() >= -spectrogram.RANGE_DB - 1e-4
    peaks = levels.argmax(axis=0) * 16000 / 512
    quarter = levels.shape[1] // 4
    assert np.allclose(peaks[1:quarter], 1000, atol=32)
    assert np.allclose(peaks[-quarter:-1], 6000, atol=32)
    plot = spectrogram.draw_spectrogram(samples)[spectrogram.TOP:spectrogram.TOP + spectrogram.HEIGHT,
                                                 spectrogram.LEFT:spectrogram.LEFT + spectrogram.WIDTH]
    brightest = plot.sum(axis=2).argmax(axis=0)
    # High frequencies are drawn at the top, so 1 kHz sits 7/8 of the way down.
    assert brightest[80] == pytest.approx(280, abs=4) and brightest[560] == pytest.approx(80, abs=4)


def test_loudness_scale_is_relative_and_silence_is_rejected():
    loud = spectrogram.spectrogram_db(tone(1000, 1))
    assert np.allclose(loud, spectrogram.spectrogram_db(tone(1000, 1, 0.03)), atol=0.1)
    with pytest.raises(ValueError, match="Silent"):
        spectrogram.spectrogram_db(np.zeros(16000, np.float32))


def test_prediction_includes_an_image_but_a_drawing_error_keeps_the_score(monkeypatch):
    samples = tone(1000, 1)
    monkeypatch.setattr(predict, "load_model", lambda _: ({}, None))
    monkeypatch.setattr(predict, "decode_video_audio", lambda _: samples)
    monkeypatch.setattr(predict, "predict_samples", lambda *_: {"status": "complete", "score": 0.4})
    header, data = predict.predict_video_audio("run", "clip.mp4")["spectrogram_url"].split(",")
    assert header == "data:image/jpeg;base64"
    assert cv2.imdecode(np.frombuffer(base64.b64decode(data), np.uint8), 1).shape == (*spectrogram.IMAGE_SIZE, 3)
    def broken(_):
        raise RuntimeError("drawing failed")
    monkeypatch.setattr(spectrogram, "spectrogram_url", broken)
    assert predict.predict_video_audio("run", "clip.mp4") == {
        "status": "complete", "score": 0.4, "spectrogram_url": None}
    monkeypatch.setattr(predict, "predict_samples", lambda *_: {"status": "insufficient_evidence", "score": None})
    assert "spectrogram_url" not in predict.predict_video_audio("run", "clip.mp4")
