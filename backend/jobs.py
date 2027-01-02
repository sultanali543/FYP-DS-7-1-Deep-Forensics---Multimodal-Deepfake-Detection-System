"""A small in-memory queue, with one CPU prediction running at a time."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import sqlite3
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

from .config import ROOT
from .history import AnalysisHistory
from .progress import read_progress

logger = logging.getLogger(__name__)


def worker_arguments(video, output, settings):
    return ["--video", str(video), "--output", str(output), "--run", str(settings.run),
            "--assets", str(settings.assets), "--audio-run", str(settings.audio_run),
            "--ffpp-run", str(settings.ffpp_run), *([] if settings.check_voice else ["--skip-voice"])]


def read_prediction(output):
    result = json.loads(output.read_text(encoding="utf-8"))
    if result.get("status") not in {"complete", "insufficient_evidence", "failed"}:
        raise ValueError("The prediction worker returned an invalid result.")
    return result


def run_prediction(video, directory, settings):
    output = directory / "prediction.json"
    subprocess.run(
        [sys.executable, "-m", "backend.worker", *worker_arguments(video, output, settings)],
        cwd=ROOT, check=True, timeout=settings.timeout_seconds,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return read_prediction(output)


class WarmRunner:
    """Run each prediction in its own process, using one started early when there is one.

    Loading PyTorch takes longer than scoring a short clip. A call check cannot wait
    for that, so warm() starts a worker that loads the libraries and then waits.
    """

    def __init__(self):
        self.lock = threading.Lock()
        self.standby = None

    def warm(self):
        with self.lock:
            if self.standby is None or self.standby.poll() is not None:
                self.standby = subprocess.Popen(
                    [sys.executable, "-m", "backend.worker", "--wait"], cwd=ROOT, text=True, encoding="utf-8",
                    stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def _take(self):
        with self.lock:
            process, self.standby = self.standby, None
        return process if process is not None and process.poll() is None else None

    def __call__(self, video, directory, settings):
        process = self._take()
        if process is None:
            return run_prediction(video, directory, settings)
        output = directory / "prediction.json"
        try:
            process.communicate(json.dumps(worker_arguments(video, output, settings)) + "\n",
                                timeout=settings.timeout_seconds)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
        except OSError:  # The idle worker closed just before it received this job.
            process.kill()
            process.wait()
            return run_prediction(video, directory, settings)
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, "backend.worker")
        if not output.is_file():  # Windows hides a write to a worker that has just closed.
            return run_prediction(video, directory, settings)
        return read_prediction(output)

    def close(self):
        process = self._take()
        if process is not None:
            process.kill()
            process.communicate()


class Jobs:
    def __init__(self, settings, runner=run_prediction):
        self.settings, self.runner = settings, runner
        self.history = AnalysisHistory(settings.history_db or settings.temporary.parent / "analysis_history.sqlite3")
        settings.temporary.mkdir(parents=True, exist_ok=True)
        # Each server owns only its directory. Never clear another process's files.
        self.directory = Path(tempfile.mkdtemp(prefix="server-", dir=settings.temporary)).resolve()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="visual-analysis")
        self.slots = threading.BoundedSemaphore(settings.max_active)
        self.lock = threading.Lock()
        self.records = {}
        self.running = {}  # directory of the job being analyzed, for its live progress

    def reserve(self):
        return self.slots.acquire(blocking=False)

    def new_upload(self):
        identifier = "DF-" + uuid.uuid4().hex
        directory = self.directory / identifier
        directory.mkdir()
        return identifier, directory

    def discard(self, directory):
        # Verify the exact absolute target before recursive cleanup.
        directory = directory.resolve()
        if directory.parent != self.directory or not directory.name.startswith("DF-"):
            raise ValueError("Refusing cleanup outside this server's upload directory.")
        shutil.rmtree(directory)

    def submit(self, identifier, directory, source, *, sha256, batch_id=None):
        with self.lock:
            self.records[identifier] = {
                "id": identifier, "mode": "live", "scope": "visual_only",
                "status": "queued", "stage": "queued", "source": source,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "audio": {"status": "not_implemented", "score": None},
                "evidence": [], "sha256": sha256, "report_available": False,
                "upload_deleted": False,
                "batch_id": batch_id,
            }
        self.pool.submit(self._analyze, identifier, directory)

    def warm(self):
        """Prepare for a check that is about to arrive. Test runners have nothing to prepare."""
        prepare = getattr(self.runner, "warm", None)
        if prepare is not None:
            prepare()

    def get(self, identifier):
        with self.lock:
            record = deepcopy(self.records.get(identifier))
            # Read under the lock, so cleanup never meets an open progress file.
            if identifier in self.running:
                record["progress"] = read_progress(self.running[identifier])
            return record

    def _analyze(self, identifier, directory):
        started = time.monotonic()
        with self.lock:
            self.records[identifier].update(status="running", stage="analyzing")
            self.running[identifier] = directory
            is_call = self.records[identifier]["source"]["kind"] == "call"
        settings = replace(self.settings, check_voice=False) if is_call else self.settings
        try:
            prediction = self.runner(directory / "video.mp4", directory, settings)
        except subprocess.TimeoutExpired:
            prediction = {"status": "failed", "error": "Analysis exceeded the 5-minute CPU limit. Try a shorter clip at 1080p."}
        except Exception:
            logger.exception("Prediction failed for %s", identifier)
            prediction = {"status": "failed", "error": "The model could not analyze this video. Check the backend window and try another MP4."}
        finally:
            # Cleanup finishes before the terminal result becomes visible to the browser.
            deleted = False
            with self.lock:
                self.running.pop(identifier, None)
            try:
                self.discard(directory)
                deleted = True
            except OSError:
                logger.exception("Upload cleanup failed for %s", identifier)
        with self.lock:
            record = self.records[identifier]
            record["source"].update(prediction.pop("source_metadata", {}))
            record.update(prediction, stage="complete", upload_deleted=deleted,
                          report_available=bool(prediction.get("status") == "complete" and prediction.get("final")),
                          elapsed_seconds=round(time.monotonic() - started, 2))
            if not deleted:
                record["cleanup_warning"] = "The uploaded copy could not be deleted. Close the app and check data/backend/temporary."
            try:
                self.history.save(record)
            except (OSError, sqlite3.Error, TypeError, ValueError):
                logger.exception("Could not archive analysis %s", identifier)
                record["history_warning"] = "This result was not saved to the local dashboard database. Export its JSON now."
            terminal = [key for key, value in self.records.items() if value["status"] not in {"queued", "running"}]
            for key in terminal[:-self.settings.max_history]:
                del self.records[key]
        self.slots.release()

    def close(self):
        self.pool.shutdown(wait=True)
        stop = getattr(self.runner, "close", None)
        if stop is not None:
            stop()
        # There should be no uploads left. rmdir avoids recursive deletion here.
        try:
            self.directory.rmdir()
        except OSError:
            logger.warning("Temporary files remain under %s", self.directory)
