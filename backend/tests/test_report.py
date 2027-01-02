"""PDF report content and endpoint checks; no model runs here."""
import base64
import io
import re

from fastapi.testclient import TestClient
import numpy as np
from PIL import Image
import pytest

from backend.app import create_app, upgrade_record
from backend.config import Settings
from backend.fusion import combine
from backend.report import _Document, _model_rows, build_report

from test_api import prediction, ready, terminal, upload


def picture():
    stream = io.BytesIO()
    Image.fromarray(np.full((90, 160, 3), 120, np.uint8)).save(stream, "JPEG")
    return "data:image/jpeg;base64," + base64.b64encode(stream.getvalue()).decode()


def complete(images=True, **changes):
    result = {**prediction(), "id": "DF-" + "a" * 32, "created_at": "2026-12-26T10:00:00+00:00", "sha256": "ab" * 32,
              "source": {"name": "clip.mp4", "size": 2048, "duration": 5.0, "width": 640, "height": 480}, "upload_deleted": True,
              "visual_models": {"baseline": prediction()["visual"],
                                "ffpp": {"status": "complete", "score": 0.82, "verdict": "FAKE", "model_version": "ffpp-test"}},
              "audio": {"status": "complete", "score": 0.1, "verdict": "REAL", "threshold": 0.5, "model_version": "rawnet2-test"}}
    if images:
        result["evidence"] = [{"id": str(n), "kind": "grad_cam", "timestamp": n, "caption": f"Frame score {n}%", "image_url": picture()}
                              for n in range(4)]
        result["audio"]["spectrogram_url"] = picture()
    result.update(changes)
    return {**result, "final": combine(result)}


def written(monkeypatch, result):
    """Return the PDF and every string placed on its pages."""
    texts = []
    original = _Document.text
    def record(self, value, *args, **kwargs):
        texts.append(value)
        return original(self, value, *args, **kwargs)
    monkeypatch.setattr(_Document, "text", record)
    return build_report(result), texts


def image_count(pdf):
    return len(re.findall(rb"/Subtype /Image", pdf))


def test_report_holds_the_result_scores_fingerprint_and_images(monkeypatch):
    pdf, texts = written(monkeypatch, complete())
    assert pdf.startswith(b"%PDF") and pdf.rstrip().endswith(b"%%EOF")
    assert {"FAKE", "82.0%", "10.0%", "70.0%", "ab" * 32, "clip.mp4", "Page 2 of 2"} <= set(texts)
    assert "EfficientNet-B4 found a strong fake signal." in texts
    assert sum("Unsigned research report" in value for value in texts) == 2
    assert image_count(pdf) == 5
    assert "Images not included" not in texts


def test_saved_result_without_images_says_so(monkeypatch):
    pdf, texts = written(monkeypatch, complete(images=False))
    assert image_count(pdf) == 0 and "Images not included" in texts


def test_only_the_main_models_are_marked_as_used():
    rows = {row[0]: row for row in _model_rows(complete())}
    assert [rows[name][-1] for name in ("EfficientNet-B4", "RawNet2", "ResNet18 baseline")] == ["Yes", "Yes", "No"]
    other = _model_rows(complete(audio={"status": "complete", "score": 0.9, "verdict": "FAKE", "threshold": 0.5, "model_version": "audio-baseline"}))
    rows = {row[0]: row for row in other}
    assert rows["Voice model"][2] == "Not available" and rows["Audio baseline"][-1] == "No"
    wav2vec = complete(audio={"status": "complete", "score": 0.1, "verdict": "REAL", "threshold": 0.5, "model_version": "antideepfake-w2v-test"})
    assert {row[0]: row for row in _model_rows(wav2vec)}["Wav2Vec2"][-1] == "Yes"


def test_difficult_text_and_missing_or_damaged_values_still_make_a_report(monkeypatch):
    name = "x" * 170 + "$a$_\\frac وڈیو.mp4"
    result = complete(source={"name": name}, sha256=None, created_at="bad", audio={"status": "unavailable", "score": None})
    result["evidence"][0]["image_url"] = "data:image/jpeg;base64,AAAA"
    result["evidence"][1]["image_url"] = "https://example.test/face.jpg"
    pdf, texts = written(monkeypatch, result)
    assert image_count(pdf) == 2
    assert "Not recorded" in texts and any("$a$" in value for value in texts)
    for status in ("failed", "insufficient_evidence", "running"):
        with pytest.raises(ValueError):
            build_report({**complete(), "status": status})


def test_report_endpoint_before_and_after_restart(tmp_path):
    settings = Settings(temporary=tmp_path / "uploads", frontend=tmp_path / "no-ui")
    def runner(*_):
        value = complete()
        return {key: value[key] for key in ("status", "visual", "visual_models", "audio", "evidence", "final", "usable_frames", "sampled_frames")}
    with TestClient(create_app(settings, runner=runner, readiness=ready)) as client:
        result = terminal(client, upload(client).json()["id"])
        assert result["report_available"] is True
        response = client.get(f"/api/analyses/{result['id']}/report")
        assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"
        assert response.headers["content-disposition"] == f'attachment; filename="{result["id"]}-report.pdf"'
        assert image_count(response.content) == 5
        assert client.get("/api/analyses/DF-unknown/report").status_code == 404
    with TestClient(create_app(settings, runner=lambda *_: {"status": "insufficient_evidence"}, readiness=ready)) as client:
        assert client.get("/api/history").json()["records"][0]["report_available"] is True
        saved = client.get(f"/api/analyses/{result['id']}/report")
        assert saved.status_code == 200 and image_count(saved.content) == 0
        no_face = terminal(client, upload(client).json()["id"])
        assert no_face["report_available"] is False
        assert client.get(f"/api/analyses/{no_face['id']}/report").status_code == 409


def test_older_saved_results_gain_a_report_only_when_a_decision_is_possible():
    old = complete(images=False)
    del old["final"]
    assert upgrade_record(old)["report_available"] is True and old["final"]["verdict"] == "FAKE"
    assert upgrade_record({"status": "complete", "visual": prediction()["visual"]})["report_available"] is False


def test_video_call_report_says_the_voice_was_not_checked(monkeypatch):
    _, texts = written(monkeypatch, complete(audio={"status": "not_checked", "score": None}))
    assert "Video check only, voice not checked" in texts
    assert "Images not included" not in texts  # no spectrogram is expected
    assert not any("ASVspoof" in value for value in texts)
    _, texts = written(monkeypatch, complete())
    assert "Video check only, voice not checked" not in texts
