import pytest


@pytest.fixture(autouse=True)
def no_local_voice_model(monkeypatch, tmp_path):
    """Do not read the active voice weights from this computer (1.27 GB) in every test."""
    monkeypatch.setattr("backend.config.selected_audio_run", lambda root: tmp_path / "no-voice-model")
