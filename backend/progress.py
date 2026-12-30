"""Live progress of one analysis: the worker appends lines and the server reads them.

The file sits in the job's temporary folder, so it is deleted with the uploaded copy.
It holds the current step and the scores finished so far, never images or a verdict.
"""
import json
from pathlib import Path

FILE_NAME = "progress.jsonl"
STEPS = ("opening", "faces", "picture", "voice", "deciding")


class ProgressWriter:
    def __init__(self, directory):
        self.path = Path(directory) / FILE_NAME

    def _write(self, event):
        try:
            with self.path.open("a", encoding="utf-8") as target:
                target.write(json.dumps(event, allow_nan=False) + "\n")
        except (OSError, ValueError):
            pass  # Progress is only for display and must never stop an analysis.

    def step(self, name):
        self._write({"step": name})

    def scores(self, channel):
        """Return a callback that reports (scores, total) for one channel."""
        def report(scores, total):
            self._write({"channel": channel, "total": int(total), "scores": [round(float(value), 6) for value in scores]})
        return report


def read_progress(directory):
    """Return the latest step and scores. An unfinished last line is ignored."""
    state = {"step": STEPS[0], "picture": None, "voice": None}
    try:
        lines = (Path(directory) / FILE_NAME).read_text(encoding="utf-8").split("\n")[:-1]
    except (OSError, UnicodeDecodeError):
        return state
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("step") in STEPS:
            state["step"] = event["step"]
        elif event.get("channel") in ("picture", "voice"):
            state[event["channel"]] = {"total": event["total"], "scores": event["scores"]}
    return state
