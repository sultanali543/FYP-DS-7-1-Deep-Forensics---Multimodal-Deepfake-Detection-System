"""One isolated CPU prediction. The server can stop a stuck decoder on timeout."""
import argparse
import json
import math
import os
import subprocess
import sys
import threading
from pathlib import Path

from .config import MAX_VIDEO_FRAMES, MAX_VIDEO_PIXELS, MAX_VIDEO_SECONDS
from .fusion import NOT_CHECKED, combine
from .progress import ProgressWriter


def inspect_video(path):
    import cv2

    capture = cv2.VideoCapture(str(path))
    try:
        if not capture.isOpened():
            raise ValueError("This MP4 could not be decoded. Try an MP4 encoded with H.264.")
        fps = capture.get(cv2.CAP_PROP_FPS)
        frames = capture.get(cv2.CAP_PROP_FRAME_COUNT)
        width = capture.get(cv2.CAP_PROP_FRAME_WIDTH)
        height = capture.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if any(not math.isfinite(v) or v <= 0 for v in (fps, frames, width, height)):
            raise ValueError("This video has no readable frame rate, duration, or dimensions.")
        if frames / fps > MAX_VIDEO_SECONDS or frames > MAX_VIDEO_FRAMES or fps > 60.1:
            raise ValueError("Use a clip up to 60 seconds and 60 frames per second for this CPU prototype.")
        if width * height > MAX_VIDEO_PIXELS or max(width, height) > 4096:
            raise ValueError("Use a video at 4K resolution or smaller (1080p is recommended).")
        readable, frame = capture.read()
        if not readable or frame is None:
            raise ValueError("The first video frame could not be decoded. Try another MP4.")
        return {"duration": frames / fps, "width": int(width), "height": int(height)}
    finally:
        capture.release()


IDLE_SECONDS = 300


def wait_for_job():
    """Load the slow libraries, then return the arguments sent by the server."""
    # An unused worker gives its memory back.
    idle = threading.Timer(IDLE_SECONDS, os._exit, args=(0,))
    idle.daemon = True
    idle.start()
    import audio.predict  # noqa: F401
    import audio.antideepfake  # noqa: F401
    import audio.rawnet2  # noqa: F401
    import ml.predict  # noqa: F401
    import ml.predict_ffpp  # noqa: F401

    line = sys.stdin.readline()
    idle.cancel()
    return json.loads(line) if line.strip() else None


def main(arguments=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--audio-run", type=Path, required=True)
    parser.add_argument("--ffpp-run", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--skip-voice", action="store_true", help="Decide from the picture only, for video calls")
    args = parser.parse_args(arguments)
    progress = ProgressWriter(args.output.parent)
    progress.step("opening")
    try:
        source = inspect_video(args.video)
    except ValueError as error:
        result = {"status": "failed", "error": str(error)}
    else:
        # Reuse the exact CLI prediction path, checkpoint, crops, and threshold.
        progress.step("faces")
        from ml.predict import predict_video
        result = {**predict_video(args.run, args.video, assets=args.assets), "source_metadata": source}
        baseline = result.get("visual")
        ffpp_result = {"status": "unavailable", "score": None,
                       "reason": "The FF++ EfficientNet-B4 checkpoint is not installed."}
        if (args.ffpp_run / "integration.json").is_file() and (args.ffpp_run / "best.pt").is_file():
            progress.step("picture")
            try:
                from ml.predict_ffpp import predict_video_ffpp
                # Without a clear face these scores are not used, so they are not shown live.
                report = progress.scores("picture") if result["status"] == "complete" else None
                ffpp_result = predict_video_ffpp(args.ffpp_run, args.video, on_scores=report)
            except (OSError, ValueError, RuntimeError, KeyError, ImportError):
                ffpp_result = {"status": "unavailable", "score": None,
                               "reason": "The FF++ model could not analyze this clip; the baseline result is still available."}
        # A video without a clear face gets no verdict, so it gets no heatmaps either.
        heatmaps = ffpp_result.pop("evidence", [])
        result["evidence"] = heatmaps if result["status"] == "complete" else []
        result["visual_models"] = {"baseline": baseline or {"status": result["status"], "score": None},
                                  "ffpp": ffpp_result}
        from audio.active import checkpoint_path
        if args.skip_voice:
            result["audio"] = {"status": NOT_CHECKED, "score": None, "reason": "The voice is not checked in video calls."}
        elif checkpoint_path(args.audio_run).is_file():
            progress.step("voice")
            try:
                from audio.predict import predict_video_audio
                result["audio"] = predict_video_audio(args.audio_run, args.video, progress.scores("voice"))
            except (OSError, ValueError, RuntimeError, KeyError, ImportError, subprocess.TimeoutExpired):
                result["audio"] = {"status": "unavailable", "score": None,
                                   "reason": "The audio model could not analyze this track."}
            if result["audio"]["status"] == "complete":
                result["scope"] = "multimodal"
        progress.step("deciding")
        result["final"] = combine(result)
    args.output.write_text(json.dumps(result, allow_nan=False), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] == ["--wait"]:
        job = wait_for_job()
        if job is not None:
            main(job)
    else:
        main()
