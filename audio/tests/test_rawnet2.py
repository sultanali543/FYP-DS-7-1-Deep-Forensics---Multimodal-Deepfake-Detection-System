import json

import numpy as np
import pytest
import torch

from audio import rawnet2
from audio.active import checkpoint_path
from audio.predict import predict_samples

SUMMARY = {"model_type": "rawnet2", "model_version": "rawnet2-test"}


class FixedNetwork:
    """Returns log-probabilities in the trained order: index 0 fake, index 1 real."""
    def __init__(self, fake):
        self.fake, self.shapes = fake, []

    def __call__(self, batch):
        self.shapes.append(tuple(batch.shape))
        return torch.log(torch.tensor([[self.fake, 1 - self.fake]] * len(batch)))


def tone(seconds):
    return (0.1 * np.sin(np.arange(int(seconds * 16000)) * 0.1)).astype(np.float32)


@pytest.mark.parametrize("fake,verdict", [(0.9, "FAKE"), (0.1, "REAL")])
def test_output_zero_is_the_fake_class(fake, verdict):
    network = FixedNetwork(fake)
    result = predict_samples(SUMMARY, {"network": network, "threshold": 0.5, "threshold_source": "test"}, tone(9))
    assert result["verdict"] == verdict
    assert result["score"] == pytest.approx(fake, abs=1e-5)
    assert result["segments"] == 2 and network.shapes == [(2, rawnet2.SEGMENT)]


def test_short_audio_repeats_and_silence_gives_no_score():
    segment = rawnet2.split_segments(tone(1))[0]
    assert len(segment) == rawnet2.SEGMENT
    np.testing.assert_array_equal(segment[:16000], segment[16000:32000])
    model = {"network": FixedNetwork(0.9), "threshold": 0.5, "threshold_source": "test"}
    for samples in (None, tone(0.2), np.zeros(64000, dtype=np.float32)):
        result = predict_samples(SUMMARY, model, samples)
        assert result["status"] == "insufficient_evidence" and result["score"] is None


def test_changed_weights_and_bad_threshold_are_rejected(tmp_path):
    (tmp_path / "epoch_96.pth").write_bytes(b"changed")
    with pytest.raises(ValueError, match="checksum"):
        rawnet2.load_rawnet2(tmp_path, {"checkpoint_file": "epoch_96.pth", "checkpoint_sha256": "other"})
    (tmp_path / "threshold.json").write_text(json.dumps({"threshold": 1.5}))
    with pytest.raises(ValueError, match="threshold"):
        rawnet2.read_threshold(tmp_path)


def test_checkpoint_name_defaults_and_cannot_leave_the_run(tmp_path):
    assert checkpoint_path(tmp_path) == tmp_path / "model.joblib"
    summary = tmp_path / "training_summary.json"
    summary.write_text(json.dumps({"checkpoint_file": "epoch_96.pth"}))
    assert checkpoint_path(tmp_path) == tmp_path / "epoch_96.pth"
    summary.write_text(json.dumps({"checkpoint_file": "../epoch_96.pth"}))
    with pytest.raises(ValueError, match="checkpoint name"):
        checkpoint_path(tmp_path)


def test_live_scores_grow_and_match_the_final_result():
    class Loudness(torch.nn.Module):
        def forward(self, batch):
            fake = batch.abs().mean(dim=1).clamp(0.01, 0.99)
            return torch.log(torch.stack([fake, 1 - fake], dim=1))

    model = {"network": Loudness(), "threshold": 0.5, "threshold_source": "test"}
    seen = []
    live = predict_samples(SUMMARY, model, tone(13), lambda scores, total: seen.append((len(scores), total)))
    assert seen == [(1, 3), (2, 3), (3, 3)]
    assert live["score"] == pytest.approx(predict_samples(SUMMARY, model, tone(13))["score"], abs=1e-6)
