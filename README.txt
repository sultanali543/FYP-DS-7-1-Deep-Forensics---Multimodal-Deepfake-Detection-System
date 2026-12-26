DEEP FORENSICS
Multimodal Deepfake Detection for Video KYC
============================================================

PROJECT OVERVIEW
----------------
Deep Forensics is a research prototype for examining recorded video-KYC
clips. It provides separate visual and audio model signals, a local review
interface, and a bounded batch-analysis workflow for up to 10 videos.

This is an experimental research system. A model score is not proof of fraud,
identity, or customer eligibility. The final REAL / SUSPICIOUS / FAKE result
uses provisional rules that have not been calibrated yet.

CURRENT PROJECT STATUS
----------------------
- Frontend: React, JavaScript, CSS, and Vite; includes single and batch
  analysis screens, results, history, and dashboard views.
- Backend: Python and FastAPI; accepts videos, runs available model inference,
  and removes its temporary uploaded copy after analysis. It records the SHA-256
  fingerprint of each uploaded video in the result, history, and summary.
- Final result: rules in backend/fusion.py use only EfficientNet-B4 (video) and
  RawNet2 (audio). FAKE if video >= 0.70 or audio >= 0.65. REAL if video < 0.35
  and audio < 0.30. Anything else, or a missing main score, is SUSPICIOUS.
- Visual baseline (comparison only): ResNet18 on face crops, trained on the DFDC
  sample. It does not affect the final result. See ml/experiments/.
- Main visual model: EfficientNet-B4 on 8 full frames, trained on
  FaceForensics++ c23 Deepfakes.
- Main audio model: RawNet2 on the raw waveform, trained on ASVspoof 2019 LA with
  the university GPU. See audio/README.md. Its 0.5 threshold is provisional.
- Audio baseline: the earlier log-mel CPU model, kept for comparison and
  rollback. The app uses it unless RawNet2 is installed and activated.
- Audio experiments not used by the app: GPU LogMel CNN (trained) and LFCC-LCNN
  (no verified checkpoint).
- Heatmaps: Grad-CAM for EfficientNet-B4 on its 4 highest-scoring frames, shown
  with a new result and in the printable summary. They are not saved in history.
- Spectrogram: a picture of the analyzed audio, shown in the same places. It is
  not a model output and does not show why the audio score was given.
- PDF report: open a completed result and choose Download report. It is unsigned.
  Past sessions also have one, but without heatmaps and spectrogram.
- Not built yet: calibrated decision thresholds and digital signatures.
- Research artifacts and datasets are local and are not committed to Git.
- Proposal templates are stored in docs/templates/ on the main branch.

RUN THE CONNECTED APP ON WINDOWS
-------------------------------
If START_APP.cmd is present, double-click it and keep its window open.
Otherwise, from PowerShell in this project folder:

  cd frontend
  npm run build:live
  cd ..
  .\.venv\Scripts\python.exe -m backend --check
  .\.venv\Scripts\python.exe -m backend

The browser should open at http://127.0.0.1:8000. The --check command lists the
installed visual, FF++ and audio models. In the app, choose a short MP4 (or a
batch of up to 10) and select "Start analysis". Keep PowerShell open while using
the app; press Ctrl+C to stop it. The backend deletes its temporary uploaded
copy after analysis. Your original video stays in place.

FIRST-TIME SETUP
----------------
Install Python and Node.js. Then run from the project folder in PowerShell:

  python -m venv .venv
  .\.venv\Scripts\python.exe -m pip install -r ml\requirements-torch-cpu.txt
  .\.venv\Scripts\python.exe -m pip install -r ml\requirements-lock.txt
  .\.venv\Scripts\python.exe -m ml setup-assets
  .\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
  .\.venv\Scripts\python.exe -m pip install -r audio\requirements.txt
  cd frontend
  npm ci
  cd ..

Setup installs packages and the face detector. It does not train any deepfake
model. Model weights and datasets are not on GitHub, so copy these folders from
a team laptop or the training server:

1. Visual baseline (required): model.pt and training_summary.json into
   data\runs\cpu_baseline\.

2. FF++ EfficientNet-B4 (needed for a REAL result): best.pt into data\runs\ffpp_b4\. On
   JupyterLab it is in datasets/ffpp_b4_resume_f8_e5. If the download is named
   best.pt.zip, rename it to best.pt; do not extract it. Then run:

   .\.venv\Scripts\python.exe -m ml.register_ffpp --run data\runs\ffpp_b4

3. RawNet2 audio (needed for a REAL result): the whole data\runs\audio_rawnet2\ folder.
   audio/README.md lists its files. Then run:

   .\.venv\Scripts\python.exe -m audio activate --run data/runs/audio_rawnet2

4. Audio baseline (optional): model.joblib and training_summary.json into
   data\runs\audio_baseline\.

Restart the app after installing or switching a model. See backend/README.md,
ml/README.md, and audio/README.md for details.

USEFUL COMMANDS
---------------
Visual prediction:
  .\.venv\Scripts\python.exe -m ml predict --video "C:\path\to\video.mp4"

Audio prediction with RawNet2:
  .\.venv\Scripts\python.exe -m audio predict --run data\runs\audio_rawnet2 --video "C:\path\to\video.mp4"

Switch back to the audio baseline:
  .\.venv\Scripts\python.exe -m audio activate --run data/runs/audio_baseline

Run the Python tests:
  .\.venv\Scripts\python.exe -m pytest audio/tests backend/tests ml/tests -q

Train the visual baseline from a DFDC sample archive:
  .\.venv\Scripts\python.exe -m ml run --source "C:\path\to\train_sample_videos.zip"

Run the separate frontend demo (fixed sample results, no model inference):
  cd frontend
  $env:VITE_USE_MOCKS = "true"
  npm run dev -- --open

Use a new PowerShell window for the connected live app after running the
demo, so the demo setting does not carry over.

PROJECT STRUCTURE
-----------------
frontend/              React application and interface tests
backend/               FastAPI upload, queue, history, and inference service
ml/                    Visual model training, evaluation, and prediction
audio/                 Audio model training, evaluation, and prediction
docs/templates/        Proposal and presentation templates (main branch)
data/                  Local datasets and checkpoints; excluded from Git

MODEL EVALUATION AND LIMITS
----------------------------
Each result below uses a different test set unless stated, so do not rank the
visual models against each other.

- ResNet18: 84.3% balanced accuracy on 79 held-out DFDC sample videos.
- EfficientNet-B4: 80.5% balanced accuracy on 200 held-out FF++ videos. It missed
  31 of 100 fakes. It was trained on whole frames and one forgery type. In a
  22-video DFDC check it was close to chance, and its heatmaps were mostly off the
  face. See ml/experiments/ffpp_b4_gradcam_focus_2026-12-26.md.
- RawNet2: 4.62% equal error rate on all 71,237 ASVspoof 2019 LA evaluation clips.
  On a fixed 1,000-clip subset: 95.1% balanced accuracy, 34 of 500 fakes missed,
  15 of 500 real clips flagged.
- Audio baseline, same 1,000 clips: 84.0% balanced accuracy, 152 of 500 fakes
  missed, 8 of 500 real clips flagged.
- GPU LogMel CNN: 89.35% balanced accuracy on the LA evaluation protocol.

The visual baseline has produced false alarms on genuine videos, especially
compressed or unfamiliar recordings. RawNet2 learned from clean studio speech
and has not been validated on phone or WhatsApp audio. These results do not
establish performance on bank KYC recordings. Never choose a threshold from
held-out evaluation results.

Do not use this prototype to approve or deny a bank customer. Real deployment
requires further independent evaluation, calibrated multimodal fusion,
security review, and authorized data-handling procedures.
