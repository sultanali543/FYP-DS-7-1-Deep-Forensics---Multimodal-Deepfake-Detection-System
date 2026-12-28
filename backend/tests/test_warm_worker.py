import json
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest

from backend import jobs
from backend.app import create_app
from backend.config import Settings
from backend.jobs import WarmRunner
from backend.tests.test_api import prediction, ready


@pytest.fixture
def settings(tmp_path):
    return Settings(temporary=tmp_path / "uploads", frontend=tmp_path / "frontend")


def start(runner, code):
    runner.standby = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, text=True, encoding="utf-8")
    return runner.standby


REPLY = """import json, pathlib, sys
arguments = json.loads(sys.stdin.readline())
output = pathlib.Path(arguments[arguments.index("--output") + 1])
output.write_text(json.dumps({"status": "complete", "video": arguments[arguments.index("--video") + 1]}))"""


def test_ready_worker_receives_the_job_once(settings, tmp_path, monkeypatch):
    monkeypatch.setattr(jobs, "run_prediction", lambda *_: {"status": "failed", "error": "cold"})
    runner = WarmRunner()
    start(runner, REPLY)
    assert runner(tmp_path / "video.mp4", tmp_path, settings) == {"status": "complete", "video": str(tmp_path / "video.mp4")}
    assert runner.standby is None
    assert runner(tmp_path / "video.mp4", tmp_path, settings)["error"] == "cold"


@pytest.mark.parametrize("wait_for_exit", [True, False])
def test_closed_worker_falls_back_to_a_new_process(settings, tmp_path, monkeypatch, wait_for_exit):
    monkeypatch.setattr(jobs, "run_prediction", lambda *_: {"status": "complete", "cold": True})
    runner = WarmRunner()
    process = start(runner, "")
    if wait_for_exit:
        process.wait(10)
    assert runner(tmp_path / "video.mp4", tmp_path, settings)["cold"] is True


def test_crash_and_timeout_are_reported(tmp_path):
    runner = WarmRunner()
    start(runner, "import sys; sys.stdin.readline(); sys.exit(3)")
    with pytest.raises(subprocess.CalledProcessError):
        runner(tmp_path / "video.mp4", tmp_path, Settings())
    process = start(runner, "import time; time.sleep(60)")
    with pytest.raises(subprocess.TimeoutExpired):
        runner(tmp_path / "video.mp4", tmp_path, Settings(timeout_seconds=0.5))
    assert process.poll() is not None


def test_close_stops_an_unused_worker():
    runner = WarmRunner()
    process = start(runner, "import time; time.sleep(60)")
    runner.close()
    assert process.poll() is not None


def test_real_waiting_worker_reports_an_unreadable_video(settings, tmp_path):
    video = tmp_path / "video.mp4"
    video.write_bytes(b"not a video")
    runner = WarmRunner()
    runner.warm()
    first = runner.standby
    runner.warm()
    assert runner.standby is first
    result = runner(video, tmp_path, settings)
    assert result["status"] == "failed"
    assert json.loads((tmp_path / "prediction.json").read_text(encoding="utf-8")) == result


def test_warmup_endpoint(settings):
    calls = []

    class Runner:
        __call__ = staticmethod(prediction)

        def warm(self):
            calls.append(True)

    with TestClient(create_app(settings, runner=Runner(), readiness=ready)) as client:
        assert client.post("/api/warmup").status_code == 202
    assert calls == [True]
    with TestClient(create_app(settings, runner=prediction, readiness=ready)) as client:
        assert client.post("/api/warmup").status_code == 202
    with TestClient(create_app(settings, runner=Runner(), readiness=lambda _: {"ready": False, "reason": "No model."})) as client:
        assert client.post("/api/warmup").status_code == 503
    assert calls == [True]
