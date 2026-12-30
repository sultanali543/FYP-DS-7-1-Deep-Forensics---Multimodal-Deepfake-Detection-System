import threading

from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.progress import FILE_NAME, ProgressWriter, read_progress
from backend.tests.test_api import prediction, ready, terminal, upload


def test_reader_keeps_the_latest_scores_and_ignores_an_unfinished_line(tmp_path):
    assert read_progress(tmp_path) == {"step": "opening", "picture": None, "voice": None}
    writer = ProgressWriter(tmp_path)
    writer.step("picture")
    writer.scores("picture")([0.1, 0.2], 8)
    writer.scores("picture")([0.1, 0.2, 0.3], 8)
    with (tmp_path / FILE_NAME).open("a", encoding="utf-8") as target:
        target.write('{"step": "voi')
    assert read_progress(tmp_path) == {"step": "picture", "picture": {"total": 8, "scores": [0.1, 0.2, 0.3]}, "voice": None}


def test_progress_problems_never_stop_an_analysis(tmp_path):
    ProgressWriter(tmp_path / "missing").step("faces")
    ProgressWriter(tmp_path).scores("voice")([float("nan")], 1)
    assert read_progress(tmp_path)["voice"] is None


def test_api_shows_live_scores_only_while_running(tmp_path):
    written, release = threading.Event(), threading.Event()

    def runner(_, directory, __):
        ProgressWriter(directory).step("voice")
        ProgressWriter(directory).scores("voice")([0.4], 3)
        written.set()
        release.wait(10)
        return prediction()

    settings = Settings(temporary=tmp_path / "uploads", frontend=tmp_path / "frontend")
    with TestClient(create_app(settings, runner=runner, readiness=ready)) as client:
        identifier = upload(client).json()["id"]
        assert written.wait(10)
        running = client.get(f"/api/analyses/{identifier}").json()
        assert running["status"] == "running"
        assert running["progress"] == {"step": "voice", "picture": None, "voice": {"total": 3, "scores": [0.4]}}
        assert "final" not in running
        release.set()
        result = terminal(client, identifier)
        assert "progress" not in result and result["upload_deleted"] is True
        assert "progress" not in client.get("/api/history").json()["records"][0]
