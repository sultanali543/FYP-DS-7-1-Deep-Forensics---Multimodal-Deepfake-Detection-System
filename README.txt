DEEP FORENSICS
Multimodal Deepfake Detection for Video KYC
============================================================

PROJECT OVERVIEW
----------------
Deep Forensics is a research prototype for examining recorded video-KYC
clips. It provides separate visual and audio model signals, a local review
interface, and a bounded batch-analysis workflow for up to 10 videos.

This is an experimental research system. A model score is not proof of fraud,
identity, or customer eligibility. Visual and audio scores are not yet fused
into a calibrated final decision.

CURRENT PROJECT STATUS
----------------------
- Frontend: React, JavaScript, CSS, and Vite; includes single and batch
  analysis screens, results, history, and dashboard views.
- Backend: Python and FastAPI; accepts videos, runs available model inference,
  and removes its temporary uploaded copy after analysis.
- Visual baseline: CPU training and inference pipeline is available. The
  measured DFDC sample experiment is documented under ml/experiments/.
- Audio baseline: ASVspoof 2019 LA CPU pipeline and inference are available.
  A separate GPU LogMel CNN experiment was trained on the official LA splits;
  it is not the active integrated audio model. The LFCC-LCNN GPU experiment
  is being adapted and has not yet produced a verified checkpoint.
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

The browser should open at http://127.0.0.1:8000. Check for "Local model
ready · baseline", choose a short MP4, and select "Start analysis". Keep PowerShell open
while using the app; press Ctrl+C to stop it. The backend deletes its
temporary uploaded copy after analysis. Your original video stays in place.
Open http://127.0.0.1:8000. Confirm the app reports that the local model is
ready, select a short MP4 (or a batch of up to 10), and start analysis. Keep
the PowerShell window open while the app runs; press Ctrl+C to stop it.
The backend deletes its temporary uploaded copy after analysis. It preserves
the original video on your computer.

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

Setup installs packages and the face detector. It does not train a deepfake
model. Copy model.pt and training_summary.json from the training computer to
data\runs\cpu_baseline\. To enable optional FF++ EfficientNet-B4, copy best.pt
from Jupyter to data\runs\ffpp_b4\best.pt, then run:

  .\.venv\Scripts\python.exe -m ml.register_ffpp --run data\runs\ffpp_b4

The backend verifies the FF++ checkpoint hash at startup and displays both
visual models separately. Without best.pt, the baseline still works. Keep
model weights out of GitHub. For audio, copy model.joblib and
training_summary.json to data\runs\audio_baseline\. Datasets and weights are
not on GitHub.

To download the B4 checkpoint from JupyterLab, open
datasets/ffpp_b4_resume_f8_e5, right-click best.pt, choose Download, and save
it on this laptop as data\runs\ffpp_b4\best.pt inside this project folder.
See backend\README.md for troubleshooting.
This installs software and the face detector; it does not train deepfake
models. Copy verified model artifacts from the training machine into the
matching data/runs/ directory. Model weights and datasets are excluded from
Git. See backend/README.md, ml/README.md, and audio/README.md for details.

USEFUL COMMANDS
---------------
Visual prediction:
  .\.venv\Scripts\python.exe -m ml predict --video "C:\path\to\video.mp4"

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
The visual baseline has produced false alarms on genuine videos, especially
compressed or unfamiliar recordings. The audio GPU LogMel CNN achieved 95.60%
development balanced accuracy and 89.35% on the ASVspoof 2019 LA evaluation
protocol at a threshold selected on development data. Its evaluation fake-miss
rate was 18.91%. These results are dataset-specific and do not establish
performance on bank KYC recordings. Do not change a threshold based on the
held-out evaluation result.

Do not use this prototype to approve or deny a bank customer. Real deployment
requires further independent evaluation, calibrated multimodal fusion,
security review, and authorized data-handling procedures.
