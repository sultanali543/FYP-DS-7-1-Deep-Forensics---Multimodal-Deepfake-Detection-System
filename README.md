# Deep Forensics

**Multimodal deepfake detection for recorded bank Video-KYC clips.**

Deep Forensics checks a short video in two ways: one model looks at the picture and another listens to the voice. It then gives a single result, **REAL**, **SUSPICIOUS** or **FAKE**, with the evidence behind it. Everything runs on your own computer, and no GPU is needed to analyze a video.

## Features

- **Video and audio analysis:** EfficientNet-B4 for the picture and Wav2Vec2 for the voice.
- **One final result:** simple rules combine both scores. An unclear or missing score gives SUSPICIOUS, never REAL.
- **Visual evidence:** Grad-CAM heatmaps show which areas pushed a frame's score toward fake.
- **Audio evidence:** a spectrogram shows the sound that was analyzed.
- **File fingerprint:** a SHA-256 hash identifies the exact video that was checked.
- **PDF report:** the result, scores, fingerprint, heatmaps and spectrogram in one download.
- **Single and batch modes:** analyze one video, or queue up to 10.
- **Call analysis:** record 5–10 seconds of a video call on your computer and see the result in a small window on top of the call.
- **Dashboard and history:** past results stay available after a restart.
- **Privacy:** the app deletes its copy of each video after analysis and never saves face or voice images in history.

## How it works

```mermaid
flowchart TD
    A[MP4 video] --> B[FastAPI backend<br/>file checks and SHA-256]
    B --> C[EfficientNet-B4<br/>up to 16 face crops]
    B --> D[Wav2Vec2<br/>16 kHz audio]
    B --> E[ResNet18 baseline<br/>face crops]
    C --> F[Decision rules]
    D --> F
    F --> G[REAL / SUSPICIOUS / FAKE]
    G --> H[Results page and PDF report]
    C -. Grad-CAM heatmaps .-> H
    D -. spectrogram .-> H
    E -. comparison only .-> H
```

| Final result | When it is given |
| --- | --- |
| **FAKE** | Video score is 0.584 or higher |
| **REAL** | Video score is below 0.35 **and** audio score is below 0.30 |
| **SUSPICIOUS** | Anything else, including a missing score or an audio score of 0.65 or higher without a fake video score |

The video FAKE limit was [chosen on validation videos](ml/experiments/ffpp_b4_faces_2026-12-29.md) for the face-crop model; the older full-frame model uses 0.70. The other limits come from the project proposal, and the audio limits are **not calibrated yet**. If the app cannot find a clear face in enough frames, it gives no final result.

## Model results

EfficientNet-B4 was retrained on face crops on December 29, 2026. The app has used the Wav2Vec2 voice model since January 2, 2027. It is a [published model from NII](audio/experiments/antideepfake_wav2vec2_2027-01-02.md), not trained by this project. Each model was tested on different data unless noted, so do not compare the video models with each other.

| Model | Role | Test data | Result |
| --- | --- | --- | --- |
| **EfficientNet-B4** | Main video model | 495 held-out FaceForensics++ videos, four forgery types | 95.1% balanced accuracy; missed 6.8% of fakes, flagged 3 of 99 real videos |
| **Wav2Vec2** (AntiDeepfake, by NII) | Main audio model | All 31,779 In-the-Wild clips | 1.91% equal error rate |
| RawNet2 | Earlier audio model, trained by us | The same In-the-Wild clips | 45.16% equal error rate |
| RawNet2 | Earlier audio model, trained by us | All 71,237 ASVspoof 2019 LA evaluation clips | 4.62% equal error rate |
| RawNet2 | Earlier audio model, trained by us | Fixed set of 1,000 of those clips | 95.1% balanced accuracy; missed 34 of 500 fakes, flagged 15 of 500 real clips |
| ResNet18 | Video baseline, comparison only | 79 held-out DFDC sample videos | 84.3% balanced accuracy |
| Log-mel classifier | Audio baseline, comparison only | Same 1,000 clips | 84.0% balanced accuracy; missed 152 of 500 fakes, flagged 8 of 500 real clips |

### Known limits

- **EfficientNet-B4 still misses many unfamiliar fakes.** In a [282-video check on DFDC](ml/experiments/ffpp_b4_faces_2026-12-29.md), a dataset it was not trained on, it caught 116 of 227 fakes. On [714 DeepFakeDetection videos](ml/experiments/ffpp_b4_faces_2026-12-29.md#check-on-deepfakedetection), also new to it, it caught 288 of 375. On FaceForensics++ its weakest type is NeuralTextures.
- **Room echo can hide a fake voice.** In a [small check](audio/experiments/antideepfake_wav2vec2_2027-01-02.md) with simulated echo, Wav2Vec2 scored 12 of 20 fake clips as real. It has not been tested on Urdu speech or bank calls. A voice score cannot give FAKE on its own.
- **Real videos can be flagged as fake,** especially compressed or unfamiliar recordings. On DeepFakeDetection the video model flagged 44 of 339 real videos, 41 of them in scenes where people walk.

## Project status

| Done | Still to do |
| --- | --- |
| Video and audio models in one app | Improve EfficientNet-B4 on unfamiliar datasets |
| Final decision rules | Test both models together on FakeAVCeleb |
| SHA-256, Grad-CAM and spectrogram | Calibrate the audio limits on development data |
| PDF report, batch mode and history | Digitally sign the report |

## Run the app

These commands are for Windows PowerShell, starting in the project folder. For a new computer, finish the [first-time setup](#first-time-setup) first.

```powershell
cd frontend
npm run build:live
cd ..
.\.venv\Scripts\python.exe -m backend --check
.\.venv\Scripts\python.exe -m backend
```

After pulling new code, run `npm ci` in `frontend/` before the build if `package-lock.json` changed. `--check` lists the installed models. The last command opens <http://127.0.0.1:8000>.

1. Choose **Single analysis** or **Batch analysis**.
2. Select an MP4 of up to 50 MB and 60 seconds, with one clearly visible face.
3. Click **Start analysis**. The score of each frame and voice section appears as it finishes. A 10-second clip takes about 30 seconds on the development laptop.
4. Review the result, then click **Download report** for the PDF.

### Check a video call

Use Chrome or Edge on a computer. Tell the other person that you will record a few seconds, and get their permission first.

1. Open **Call analysis** and click **Choose call window**. Pick the call's browser tab, or the whole screen for WhatsApp or Zoom.
2. Drag a box around the other person's video.
3. Click **Open floating button**, then go back to the call. The button stays on top of other windows.
4. Click the button. The app records 5, 8 or 10 seconds, checks the clip and shows the result there, with the PDF report.

In tests on the development laptop, the result came 10 to 17 seconds after an 8-second recording. The app cannot record calls on a phone.

**A call check covers the video only.** EfficientNet-B4 decides, and the sound of the call is not recorded. The result and the PDF report say "voice not checked", because a fake voice would not be found. RawNet2 [flagged real speech in calls](audio/experiments/rawnet2_call_conditions_2026-12-29.md), and Wav2Vec2 has not been tested on calls yet. Uploaded videos still use both models.

Keep PowerShell open while you use the app. Press **Ctrl+C** to stop it.

## First-time setup

You need Python (developed with 3.13) and Node.js 20.19+ or 22.12+.

**1. Get the code and install the packages**

```powershell
git clone https://github.com/sultanali543/FYP-DS-7-1-Deep-Forensics---Multimodal-Deepfake-Detection-System.git deep-forensics
cd deep-forensics
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r ml\requirements-torch-cpu.txt
.\.venv\Scripts\python.exe -m pip install -r ml\requirements-lock.txt
.\.venv\Scripts\python.exe -m ml setup-assets
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -r audio\requirements.txt
cd frontend
npm ci
cd ..
```

**2. Copy the trained models**

Model weights and datasets are not on GitHub. Copy them from a team laptop or the training server:

| Model | Files | Copy into | Needed? |
| --- | --- | --- | --- |
| ResNet18 baseline | `model.pt`, `training_summary.json` | `data\runs\cpu_baseline\` | Yes, the app needs it to start an analysis |
| EfficientNet-B4 (face crops) | `best.pt` | `data\runs\ffpp_b4_faces\` | For a REAL result |
| Wav2Vec2 | Whole folder, [listed here](audio/README.md#antideepfake-wav2vec2-active-voice-model) | `data\runs\audio_antideepfake\` | For a REAL result |
| RawNet2 | Whole folder, [listed here](audio/README.md#rawnet2-gpu-trained-optional-active-model) | `data\runs\audio_rawnet2\` | Optional, earlier model |
| Audio baseline | `model.joblib`, `training_summary.json` | `data\runs\audio_baseline\` | Optional |

If EfficientNet-B4 downloads as `best.pt.zip`, rename it to `best.pt`. Do not extract it.

**3. Register the two main models**

```powershell
.\.venv\Scripts\python.exe -m ml.register_ffpp --run data\runs\ffpp_b4_faces
.\.venv\Scripts\python.exe -m audio activate --run data/runs/audio_antideepfake
```

Restart the app after you install or switch a model.

## Useful commands

**Run all tests**

```powershell
.\.venv\Scripts\python.exe -m pytest audio/tests backend/tests ml/tests -q
cd frontend
npm test
```

**Score one video without the app**

```powershell
.\.venv\Scripts\python.exe -m ml predict --video "C:\path\to\video.mp4"
.\.venv\Scripts\python.exe -m audio predict --run data\runs\audio_antideepfake --video "C:\path\to\video.mp4"
```

The first command uses the ResNet18 baseline, the second uses Wav2Vec2.

**Switch back to the audio baseline**

```powershell
.\.venv\Scripts\python.exe -m audio activate --run data/runs/audio_baseline
```

**Train the ResNet18 baseline** from a DFDC sample archive

```powershell
.\.venv\Scripts\python.exe -m ml run --source "C:\path\to\train_sample_videos.zip"
```

**Open the interface demo**, which shows fixed sample results and runs no model

```powershell
cd frontend
$env:VITE_USE_MOCKS = "true"
npm run dev -- --open
```

Use a new PowerShell window for the real app afterwards, so the demo setting does not carry over.

## Project structure

| Folder | Contents | Guide |
| --- | --- | --- |
| `frontend/` | React and Vite interface | [Frontend guide](frontend/README.md) |
| `backend/` | FastAPI server, queue, decision rules, history and PDF report | [Backend guide](backend/README.md) |
| `ml/` | Video models, Grad-CAM, training and evaluation | [Video model guide](ml/README.md) |
| `audio/` | Audio models, spectrogram, training and evaluation | [Audio model guide](audio/README.md) |
| `docs/` | Experiment notes, proposal and presentation templates | |
| `data/` | Local datasets and model weights, not on GitHub | |

**Built with:** Python, PyTorch, OpenCV, scikit-learn, FastAPI, SQLite, React and Vite.

**Datasets:** [FaceForensics++](https://github.com/ondyari/FaceForensics), [DFDC](https://ai.meta.com/datasets/dfdc/) and [ASVspoof 2019 LA](https://www.asvspoof.org/index2019.html). Each has its own terms of use.

## Team

| Member | Main area |
| --- | --- |
| [Choudhary Mubashir](https://github.com/choudharymubashir11) | Audio models and web app |
| [Sultan](https://github.com/sultanali543) | Video model training |

Final Year Project, BS Data Science.
