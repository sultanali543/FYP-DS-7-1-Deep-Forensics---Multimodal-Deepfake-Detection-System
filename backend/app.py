"""Local-only FastAPI application. Run with one Uvicorn worker."""
from contextlib import asynccontextmanager
import hashlib
import json
import re

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.formparsers import MultiPartException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from audio.active import checkpoint_path
from ml.common import file_sha256
from .config import Settings
from .fusion import combine
from .jobs import Jobs, WarmRunner
from .report import build_report

AUDIO_FEATURE_VERSIONS = {"logmel128-cepstra40-summary-v1", "raw-waveform-64600-v1", "raw-waveform-normalized-v1"}
FFPP_VERSIONS = {"ffpp-efficientnet-b4", "ffpp-efficientnet-b4-faces"}
LIMIT_MESSAGE = "This upload exceeds the 50 MB prototype limit."


def upgrade_record(record):
    """Fill fields that older saved results lack. They already hold both main scores."""
    if "final" not in record and record.get("visual_models"):
        record["final"] = combine(record)
    record["report_available"] = bool(record.get("status") == "complete" and record.get("final"))
    return record


def model_readiness(settings):
    """Verify local training artifacts without loading PyTorch in the web server."""
    try:
        model = settings.run / "model.pt"
        summary = json.loads((settings.run / "training_summary.json").read_text(encoding="utf-8"))
        detector = settings.assets / "face_detection_yunet_2023mar.onnx"
        provenance = json.loads((settings.assets / "yunet_source.json").read_text(encoding="utf-8"))
        if file_sha256(model) != summary["checkpoint_sha256"]:
            raise ValueError("Checkpoint checksum mismatch")
        if file_sha256(detector) != provenance["sha256"]:
            raise ValueError("Detector checksum mismatch")
        ffpp = {"ffpp_ready": False, "ffpp_reason": "FF++ EfficientNet-B4 checkpoint is not installed."}
        try:
            integration = json.loads((settings.ffpp_run / "integration.json").read_text(encoding="utf-8"))
            checkpoint = settings.ffpp_run / "best.pt"
            if file_sha256(checkpoint) != integration["checkpoint_sha256"]:
                raise ValueError("FF++ checkpoint checksum mismatch")
            if integration.get("format_version") != 1 or integration.get("model_version") not in FFPP_VERSIONS:
                raise ValueError("FF++ checkpoint registration is incompatible")
            ffpp = {"ffpp_ready": True, "ffpp_model_version": integration["model_version"]}
        except (OSError, ValueError, KeyError):
            pass
        audio = {"audio_ready": False}
        try:
            audio_model = checkpoint_path(settings.audio_run)
            audio_summary = json.loads((settings.audio_run / "training_summary.json").read_text(encoding="utf-8"))
            if file_sha256(audio_model) != audio_summary["checkpoint_sha256"]:
                raise ValueError("Audio checkpoint checksum mismatch")
            if audio_summary.get("status") != "trained" or audio_summary.get("feature_version") not in AUDIO_FEATURE_VERSIONS:
                raise ValueError("Audio checkpoint format is incompatible")
            if audio_summary.get("model_type") == "rawnet2":
                if file_sha256(settings.audio_run / "model.py") != audio_summary["model_code_sha256"]:
                    raise ValueError("RawNet2 model code checksum mismatch")
            if audio_summary.get("model_type"):  # the log-mel baseline keeps its threshold in the model file
                if not 0 < float(json.loads((settings.audio_run / "threshold.json").read_text(encoding="utf-8"))["threshold"]) < 1:
                    raise ValueError("Audio threshold is invalid")
            audio = {"audio_ready": True, "audio_model_version": audio_summary["model_version"]}
        except (OSError, ValueError, KeyError):
            pass
        return {"ready": True, "model_version": summary["model_version"], **audio, **ffpp}
    except (OSError, ValueError, KeyError):
        return {"ready": False, "reason": "The trained checkpoint or face detector is missing or damaged. Restore the local baseline files before analyzing videos."}


class UploadGuard:
    def __init__(self, app, settings):
        self.app, self.settings = app, settings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] != "POST":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        origin = headers.get(b"origin", b"").decode("latin-1")
        if origin and origin not in self.settings.origins:
            return await JSONResponse({"detail": "This browser origin is not allowed."}, status_code=403)(scope, receive, send)
        limit = self.settings.max_bytes + 1024 * 1024  # bounded multipart overhead
        try:
            length = int(headers.get(b"content-length", b"0"))
        except ValueError:
            return await JSONResponse({"detail": "Invalid upload length."}, status_code=400)(scope, receive, send)
        if length > limit:
            return await JSONResponse({"detail": LIMIT_MESSAGE}, status_code=413)(scope, receive, send)
        received = 0

        async def bounded_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                # Starlette closes multipart spool files when this exception occurs.
                raise MultiPartException(LIMIT_MESSAGE)
            return message

        await self.app(scope, bounded_receive, send)


def create_app(settings=None, *, runner=None, readiness=model_readiness):
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        app.state.model = readiness(settings)
        app.state.jobs = Jobs(settings, runner or WarmRunner())
        yield
        app.state.jobs.close()

    app = FastAPI(title="Deep Forensics local analysis", version="0.3.0", lifespan=lifespan)
    app.add_middleware(UploadGuard, settings=settings)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.origins),
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"])

    @app.get("/api/health")
    def health(request: Request):
        state = request.app.state.model
        return {"service": "deep-forensics", "mode": "live", "scope": "multimodal" if state.get("audio_ready") else "visual_only",
                "status": "ready" if state["ready"] else "unavailable", **state,
                "max_upload_bytes": settings.max_bytes, "max_video_seconds": 60,
                "retention": "Uploaded copies are deleted after analysis. Result summaries are saved in a local SQLite database."}

    @app.get("/api/history")
    def history(request: Request):
        return {"records": [upgrade_record(record) for record in request.app.state.jobs.history.all()]}

    @app.post("/api/warmup", status_code=202)
    def warmup(request: Request):
        """Load the model libraries before a call clip arrives, so its result is faster."""
        if not request.app.state.model["ready"]:
            raise HTTPException(503, request.app.state.model["reason"])
        try:
            request.app.state.jobs.warm()
        except OSError as error:
            raise HTTPException(503, "The analysis worker could not be started early.") from error
        return {"status": "warming"}

    @app.post("/api/analyses", status_code=202)
    async def upload(request: Request):
        if not request.app.state.model["ready"]:
            raise HTTPException(503, request.app.state.model["reason"])
        jobs = request.app.state.jobs
        if not jobs.reserve():
            raise HTTPException(429, "The CPU queue is full. Wait for an analysis to finish, then try again.")
        directory = None
        submitted = False
        try:
            async with request.form(max_files=1, max_fields=2, max_part_size=1024) as form:
                file = form.get("file")
                if len(form) != len(set(form.keys())) or any(key not in {"file", "batch_id", "kind"} for key in form.keys()):
                    raise HTTPException(400, "Upload one MP4 with an optional batch identifier and kind.")
                if not isinstance(file, UploadFile):
                    raise HTTPException(422, "Upload one MP4 using the file field.")
                batch_id = form.get("batch_id")
                if batch_id is not None and (not isinstance(batch_id, str) or not re.fullmatch(r"BATCH-[a-f0-9]{12}", batch_id)):
                    raise HTTPException(422, "Invalid batch identifier.")
                kind = form.get("kind", "upload")
                if kind not in ("upload", "call"):
                    raise HTTPException(422, "Invalid kind. Use upload or call.")
                name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
                name = "".join(c for c in name if c.isprintable())[-180:]
                if not name.lower().endswith(".mp4") or file.content_type not in {None, "", "video/mp4", "application/mp4", "application/octet-stream"}:
                    raise HTTPException(415, "Choose an MP4 video.")
                if file.size is not None and file.size > settings.max_bytes:
                    raise HTTPException(413, LIMIT_MESSAGE)
                identifier, directory = jobs.new_upload()
                # Hash the exact bytes received, so the fingerprint outlives the deleted copy.
                size, header, digest = 0, b"", hashlib.sha256()
                with (directory / "video.mp4").open("wb") as target:
                    while chunk := await file.read(1024 * 1024):
                        size += len(chunk)
                        if size > settings.max_bytes:
                            raise HTTPException(413, LIMIT_MESSAGE)
                        if not header:
                            header = chunk[:12]
                        digest.update(chunk)
                        target.write(chunk)
                if not size:
                    raise HTTPException(400, "This video is empty. Choose another MP4.")
                if len(header) < 12 or header[4:8] != b"ftyp":
                    raise HTTPException(415, "The file contents are not a supported MP4. Renaming a file is not enough.")
            jobs.submit(identifier, directory, {"kind": kind, "name": name, "size": size, "duration": None},
                        sha256=digest.hexdigest(), batch_id=batch_id)
            submitted = True
            return {"id": identifier, "status": "queued"}
        except StarletteHTTPException as error:
            if error.detail == LIMIT_MESSAGE:
                raise HTTPException(413, LIMIT_MESSAGE) from error
            raise
        finally:
            if not submitted:
                try:
                    if directory is not None:
                        jobs.discard(directory)
                finally:
                    jobs.slots.release()

    @app.get("/api/analyses/{identifier}")
    def analysis(identifier: str, request: Request):
        result = request.app.state.jobs.get(identifier)
        if result is None:
            raise HTTPException(404, "This analysis is unavailable. The server may have restarted; upload the video again.")
        return result

    @app.get("/api/analyses/{identifier}/report")
    def report(identifier: str, request: Request):
        jobs = request.app.state.jobs
        # The in-memory result still has its images; a saved one never does.
        result = jobs.get(identifier) or jobs.history.get(identifier)
        if result is None:
            raise HTTPException(404, "This analysis was not found. Analyze the video again.")
        if not upgrade_record(result)["report_available"]:
            raise HTTPException(409, "A report needs a completed analysis with a final result.")
        return Response(build_report(result), media_type="application/pdf", headers={
            "Content-Disposition": f'attachment; filename="{result["id"]}-report.pdf"', "Cache-Control": "no-store"})

    if (settings.frontend / "index.html").is_file():
        app.mount("/", StaticFiles(directory=settings.frontend, html=True), name="frontend")
    return app


app = create_app()
