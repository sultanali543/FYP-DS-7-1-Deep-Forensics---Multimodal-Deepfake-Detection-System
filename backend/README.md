# Connected local application

The React frontend sends real videos to a Python FastAPI backend. It runs the trained face-crop visual baseline, the optional FF++ EfficientNet-B4 full-frame experiment when installed, and, when available, the selected audio model (AntiDeepfake Wav2Vec2, RawNet2 or the log-mel baseline). Every model score is shown. The final result comes from `backend/fusion.py`, which uses only EfficientNet-B4 and the voice model (Wav2Vec2, or RawNet2 when that is selected).

## Run it on Windows

1. From the project folder in PowerShell, run `cd frontend; npm ci; npm run build:live; cd ..`, then `.\.venv\Scripts\python.exe -m backend`.
2. Wait for the browser to open at **http://127.0.0.1:8000**. Keep the app's terminal window open.
3. Confirm the page says **Local model ready**. The audio card shows a score only for a video with usable audio and a valid local audio checkpoint.
4. Click **Choose video**, select an MP4, and wait for the preview.
5. Click **Start analysis**. Review the visual and audio results, usable frame count, model versions, and decision thresholds.
6. Use **Download report** for the unsigned PDF, **View summary** to print, or **Export JSON** for the full prediction, including frame scores.
7. Press **Ctrl+C** in the app's terminal to stop it. An active prediction may finish before shutdown.

The packages have already been installed on the development laptop. On another checkout, follow the setup commands in the root `README.md`, restore or train the visual baseline, and install the audio and frontend dependencies. The local visual checkpoint, its training summary, and `data/assets/` detector files are required. The FF++ checkpoint under `data/runs/ffpp_b4/best.pt` is optional; copy it from Jupyter and run `.venv/Scripts/python.exe -m ml.register_ffpp --run data/runs/ffpp_b4` to create its local checksum registration. Without it, the baseline still runs. The audio checkpoint under `data/runs/audio_baseline/` is optional; train or restore it using [audio instructions](../audio/README.md). GitHub does not contain model weights. Setup does not retrain a model.

For the separate frontend demo, follow the demo commands in the root `README.md`; its scores are fixed examples. The `npm run build:live` command builds a separate live frontend in `frontend/dist-live/`, overriding demo configuration for that build. The Python backend then serves both UI and API from one local address. It needs no `.env.local` edits. Rebuild after frontend source changes.

## What happens after an upload

The audio run can be selected using `python -m audio activate --run data/runs/<run-name>` with the project's Python environment. Restart the app after activation. A checksum-verified local pointer selects that run; an alternative also requires a matching approved release decision. The robustness candidate reported on 12 November did not pass that check. RawNet2 was approved by the project team on 25 December, with its higher genuine false-alarm rate recorded in its release decision. AntiDeepfake Wav2Vec2 replaced it on 2 January 2027 after [the In-the-Wild test](../audio/experiments/antideepfake_wav2vec2_2027-01-02.md). Without a pointer, the original audio baseline is used. An invalid pointer produces an explicit startup error. See [audio model selection and rollback](../audio/ROBUSTNESS.md).

```text
React upload page
    -> POST /api/analyses (one MP4)
    -> bounded queue, one CPU job at a time
    -> check duration/resolution and decode the video
    -> ml.predict.predict_video using the saved face-crop baseline checkpoint
    -> ml.predict_ffpp.predict_video_ffpp using the optional FF++ checkpoint
    -> audio.predict.predict_video_audio using the selected audio model, when present
    -> delete the backend's video copy
    -> save result metadata and batch ID in local SQLite
    -> GET /api/analyses/{id} returns the actual result
    -> GET /api/history restores dashboard results after restart
    -> React displays the result and offers JSON/print export
```

- **React / JavaScript / CSS:** the existing interface, preview, polling, history, and reports.
- **Python / FastAPI / Uvicorn:** file uploads, job status, local HTTP service, and serving the built frontend. See the official [FastAPI upload documentation](https://fastapi.tiangolo.com/tutorial/request-files/) and [Uvicorn settings](https://uvicorn.dev/settings/).
- **OpenCV and PyTorch:** the existing face detector and frozen ResNet18 encoder with trained logistic classifier. The worker calls the same `ml/predict.py` function as `python -m ml predict`. Its checkpoint and threshold are unchanged.
- **SoundFile, FFmpeg, NumPy, scikit-learn:** extract the MP4 speech and score it with the CPU log-mel baseline, whose threshold was chosen on validation data. It is separate from the visual models.
- **AntiDeepfake Wav2Vec2 (`audio/antideepfake.py`):** the active voice model, in sections of about 4 seconds. Its 1.27 GB file is checked before every use, which takes about 6 seconds on the development laptop.
- **RawNet2 (`audio/rawnet2.py`):** PyTorch CPU inference on the raw 16 kHz waveform in windows of about 4 seconds. It is used when selected in `data/runs/audio_active.json`. Its 0.5 threshold is provisional until one is chosen on the development set.
- **FF++ EfficientNet-B4:** optional CPU inference on 8 full frames resized to 300 pixels. It uses the sampling and normalization from its FaceForensics++ training experiment. It is separate from the face-crop baseline, can be slow on a laptop CPU, and has not been evaluated on bank KYC clips.
- **A Python subprocess per video:** isolates decoding and prediction, with a 300-second timeout. Only one worker runs inference at a time, limiting memory use on this CPU laptop. This adds model-loading time to each request.

SQLite is included with Python and stores only result summaries on this workstation. No cloud upload, GPU, Docker, account login, or paid service is required. This is a single-user local prototype, not a public deployment.

## Limits and interpretation

Use an MP4 up to **50 MiB**, **60 seconds**, **60 FPS**, and **4K** (at most 3840 × 2160 pixels in either orientation; neither edge above 4096). Use 1080p and a short clip with one clearly visible face for a quicker first test. The frontend checks size/duration/resolution, and the backend independently checks file contents and decoded metadata. The server accepts at most three active uploads/jobs, processing them serially. Extra requests receive a readable queue-full error.

The visual baseline samples up to 12 frames and requires at least four usable face crops. **Insufficient visual evidence** has no visual verdict or score, though a usable audio track may still yield a separate audio signal. An unreadable video, timeout, or missing visual model is an error, never a fake result or an automatic demo fallback.

**The final result uses provisional bands.** FAKE when the face-crop B4 is at least 0.584 (0.70 for the older full-frame B4). REAL when B4 is below 0.35 and the voice model is below 0.30. Everything else is SUSPICIOUS, including a missing main score, no audio track, or a voice score of 0.65 or higher without a fake B4 score. The ResNet18 and log-mel baselines never affect it. The face-crop B4 limit was [chosen on validation videos](../ml/experiments/ffpp_b4_faces_2026-12-29.md); the audio bands must still be calibrated. The voice cannot give FAKE alone: RawNet2 [flags real speech with room echo](../audio/experiments/rawnet2_call_conditions_2026-12-29.md), and Wav2Vec2 flagged 2% of real clips in its test. For a video call (`kind=call`) the voice is not checked: B4 decides alone with the same limits, and the result says so. A false alarm by B4 still reaches the final result.

**REAL and FAKE are experimental model predictions.** Neither score is a calibrated probability of manipulation, identity fraud, or bank eligibility. False alarms and missed fakes remain possible. The visual model's [baseline report](../ml/experiments/dfdc_sample_cpu_2026-11-06.md) and [external-video diagnostic](../ml/experiments/external_video_44639_2026-11-06.md) describe its limits. The [audio robustness report](../audio/experiments/asvspoof2019_la_robustness_2026-11-12.md) includes an independent official-data subset; the new candidate was not activated because its genuine false alarms increased. Representative compressed banking-video evaluation is still needed. Connecting models does not improve their measured accuracy.

**Every accepted upload gets a SHA-256 fingerprint.** The server hashes the bytes as they arrive, before analysis, and saves the value in the result and local history even if the analysis fails. To check a file later, run `Get-FileHash "C:\path\to\video.mp4"` in PowerShell and compare; letter case does not matter. A match shows the file has the same bytes. It does not show that the video is genuine, and the saved record itself is not signed or tamper-proof. Results saved before this feature have no fingerprint.

**A completed result includes Grad-CAM heatmaps.** They cover the four highest-scoring frames of EfficientNet-B4 and come from the same pass as the score, so they do not change it. Red marks the regions that pushed that frame toward FAKE most. Colors are scaled within each frame, so a low-scoring frame can still show red. The images contain the person's face: they stay in server memory with the result until the app closes or 100 newer results replace it, and are never written to the history database or JSON export.

**A completed audio result includes a spectrogram** in `audio.spectrogram_url`. It shows the exact 16 kHz audio that was scored and follows the same storage rule as the heatmaps.

Audio detection is available when its trained local artifact is present. A missing or unusable audio track yields no audio score. Digital signatures and protected audit logging remain unavailable. The PDF report and browser summary are unsigned, not certified forensic reports.

## Storage and cleanup

The server assigns a random job ID and stores its temporary upload below `data/backend/temporary/server-.../DF-.../video.mp4`. The supplied filename is only display metadata, never a storage path. Normal completion, insufficient evidence, prediction failure, rejection, and timeout all clean up the owned job directory. Results become visible only after cleanup is attempted, and `upload_deleted` reports whether it succeeded. A cleanup failure is shown explicitly in the UI.

The selected original video on your computer is never deleted. The browser may retain its preview while the page is open. Result summaries are saved in the ignored local file `data/backend/analysis_history.sqlite3` and restored to the dashboard after a backend/browser restart. The archive stores filenames, sizes, duration, status, model findings, scores, thresholds, and batch IDs, but no uploaded videos or inline evidence images. Up to 100 completed jobs remain in server memory for direct job lookup; older results are still available in the dashboard register. Export JSON if you need a portable copy. Leaving the processing screen stops polling, but the server completes and cleans up its job. This database has no accounts, signing, or protected audit trail; keep it on a trusted workstation.

A forced process kill or power loss can leave a temporary directory behind. After stopping the app, check `data/backend/temporary/` if this happens. The server deliberately does not recursively delete other server instances' directories. None of the videos, temporary files, checkpoints, or generated builds are committed to Git.

## Files to understand first

| File | Responsibility |
| --- | --- |
| `backend/app.py` | Upload validation, readiness, CORS, API routes, frontend hosting |
| `backend/jobs.py` | Bounded queue, one CPU worker, timeout, cleanup, result storage |
| `backend/history.py` | Local SQLite metadata archive for dashboard and batch history |
| `backend/worker.py` | Decoded-video checks and calling the existing predictor |
| `backend/fusion.py` | Final REAL / SUSPICIOUS / FAKE rules |
| `backend/config.py` | Local paths and resource limits |
| `backend/__main__.py` | Startup checks, local port, browser opening |
| `frontend/src/services/analysisService.js` | Frontend health check, upload, status polling |
| `ml/predict.py` | Existing trained inference pipeline, unchanged by this integration |
| `audio/predict.py` | MP4 speech extraction and trained audio score |

## API and development

| Endpoint | Behavior |
| --- | --- |
| `GET /api/health` | Ready state, model version, limits, retention policy |
| `POST /api/analyses` | Multipart `file`, optional `batch_id`, and optional `kind` (`upload` or `call`; a call is checked without its voice); HTTP 202 with job ID |
| `GET /api/analyses/{id}` | Queued/running/complete/failed/insufficient_evidence result |
| `GET /api/analyses/{id}/report` | Unsigned PDF report; 404 for an unknown ID, 409 without a completed final result |
| `GET /api/history` | Saved result summaries, newest first |
| `GET /docs` | FastAPI's local API documentation |

`report_available` is true for a completed analysis that has a final result. [report.py](report.py) builds the PDF on request from the in-memory result, or from the saved record after a restart. Saved records hold no images, so that version says they are missing. The server does not store the PDF. A downloaded copy can contain the person's face, so handle it as personal data. Browser print and JSON export still work. Stages in live mode are `queued` and `analyzing`; the latter includes decoding, face extraction, and inference rather than simulated timed steps.

While a job runs, `GET /api/analyses/{id}` also returns `progress`, for example `{"step": "picture", "picture": {"total": 8, "scores": [0.17, 0.15]}, "voice": null}`. The steps are `opening`, `faces`, `picture`, `voice` and `deciding`. The worker writes it to a small file in the job's temporary folder ([progress.py](progress.py)), which is deleted with the upload. It never enters the final result or the history.

Start the backend with `.venv/Scripts/python.exe -m backend --no-browser` after `npm run build:live` in `frontend/`. For frontend hot reload, run the backend, set `VITE_USE_MOCKS=false` and `VITE_API_BASE_URL=http://127.0.0.1:8000` in an ignored `frontend/.env.local`, and run `npm run dev`. Development CORS allows localhost/127.0.0.1 on port 5173; use that port or deliberately adjust the allowlist. Foreign browser origins and unexpected Host headers are rejected. Bind to loopback and use **one server worker**; the job store is in memory.

```powershell
.venv/Scripts/python.exe -m pytest audio/tests backend/tests ml/tests -q
.venv/Scripts/python.exe -m pip check
cd frontend
npm test
npm run build
npm run build:live
```

## Troubleshooting

- **Package missing:** follow the setup commands in the root `README.md`. If the baseline packages/checkpoint are missing, follow `ml/README.md` first.
- **Model unavailable:** restore the checkpoint, training summary, and verified face detector; the backend checks their hashes. Restart after restoring them.
- **Port 8000 in use:** close the previous app terminal gracefully, then run `.\.venv\Scripts\python.exe -m backend` again. Do not stop unrelated programs blindly.
- **Browser did not open:** open http://127.0.0.1:8000 manually while the app terminal is running.
- **Video preview fails:** use a browser-compatible H.264 MP4.
- **Insufficient evidence:** use a clear face, sufficient lighting, and one prominent subject. It is not a REAL verdict.
- **A real video is flagged:** keep it as a diagnostic; do not change the model threshold based on one uploaded clip. The original baseline is intentionally preserved.
