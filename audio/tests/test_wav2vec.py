"""Checks for the AntiDeepfake network that do not need the 1.27 GB checkpoint."""
import pytest

torch = pytest.importorskip("torch")
from audio import wav2vec  # noqa: E402


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(wav2vec, "LAYERS", 1)
    torch.manual_seed(0)
    return wav2vec.AntiDeepfake().eval()


def test_checkpoint_round_trip_ignores_only_pretraining_layers(small, tmp_path):
    state = dict(small.state_dict())
    state["m_ssl.model.mask_emb"] = torch.zeros(1024)
    state["m_ssl.model.quantizer.vars"] = torch.zeros(2)
    torch.save(state, tmp_path / "model.ckpt")
    wave = torch.randn(16000)
    assert wav2vec.fake_probability(wav2vec.load_network(tmp_path / "model.ckpt"), wave) == pytest.approx(
        wav2vec.fake_probability(small, wave), abs=1e-5)


@pytest.mark.parametrize("change", ["missing", "unexpected"])
def test_wrong_checkpoint_is_rejected(small, tmp_path, change):
    state = dict(small.state_dict())
    if change == "missing":
        state.pop("proj_fc.weight")
    else:
        state["proj_fc.extra"] = torch.zeros(1)
    torch.save(state, tmp_path / "model.ckpt")
    with pytest.raises(RuntimeError):
        wav2vec.load_network(tmp_path / "model.ckpt")


def test_index_zero_is_fake_and_loudness_does_not_matter(small):
    wave = torch.randn(16000)
    with torch.no_grad():
        small.proj_fc.weight.mul_(0.1)
        quiet, loud = wav2vec.fake_probability(small, wave * 0.1), wav2vec.fake_probability(small, wave)
        small.proj_fc.weight.zero_()
        small.proj_fc.bias.copy_(torch.tensor([3.0, 0.0]))
    assert quiet == pytest.approx(loud, abs=1e-3)
    assert wav2vec.fake_probability(small, wave) > 0.9
