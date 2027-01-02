# Audio models

The app uses the published [AntiDeepfake Wav2Vec2](#antideepfake-wav2vec2-active-voice-model) model. The project also trained two models on ASVspoof 2019 LA: the CPU log-mel baseline described first, and [RawNet2](#rawnet2-gpu-trained-optional-active-model).

For the channel-robustness experiment, independent evaluation, and selecting a verified model in the connected app, see [the audio robustness guide](ROBUSTNESS.md). The original baseline remains available for comparison and rollback.

This stage trains a separate spoofed-speech detector from the **ASVspoof 2019 Logical Access** training split. The 2021 challenge released new evaluation sets but no new training or development set, so 2019 LA is the correct training source. The downloaded Hugging Face Parquet files are a **community reupload**, not an official archive. The importer verifies their official split totals, label distribution, attack IDs, disjoint speakers, embedded FLAC format, and SHA-256 hashes. That does not prove byte-for-byte equivalence with the Edinburgh original.

The feature extractor streams each Parquet row group directly. It decodes 16 kHz mono FLAC, creates 128-band log-mel frames, takes 40 cepstral coefficients, and summarizes their distribution and change over time. This gives 241 features per utterance. Two scaled logistic models and one histogram gradient boosting model are compared on the validation split. Class weights offset the roughly 9:1 spoof-to-genuine imbalance. Validation balanced accuracy, ROC AUC, and a validation-selected threshold select the artifact. **Validation scores are not held-out test results.** A separate 2019 evaluation or 2021 evaluation set is still needed before making a final benchmark claim.

This compact classifier is intended for an 8 GB CPU laptop. It is not the proposal's eventual pretrained speech backbone or an official LFCC-LCNN reproduction. It gives a measured audio baseline and a working pipeline to improve on with university GPU access.

## Run on this laptop

From the project root, with the existing `.venv`:

```powershell
.\.venv\Scripts\python.exe -m pip install -r audio\requirements.txt
.\.venv\Scripts\python.exe -m audio audit --train "C:\Users\hp\Downloads\train-00000-of-00001.parquet" --validation "C:\Users\hp\Downloads\validation-00000-of-00001.parquet"
.\.venv\Scripts\python.exe -m audio train --train "C:\Users\hp\Downloads\train-00000-of-00001.parquet" --validation "C:\Users\hp\Downloads\validation-00000-of-00001.parquet"
```

`data/runs/audio_baseline/` contains the ignored feature cache, audit, checkpoint, and training summary. The command resumes feature extraction after interruption. It refuses to overwrite a finished model; choose a new `--output` directory for a different experiment. For a short pipeline check, add `--max-groups 1`; this extracts only one row group per split and does **not** train a model.

After training, the connected app uses this checkpoint unless another run has been activated. An MP4 with a usable audio track shows separate visual and audio scores. There is no unvalidated fused fraud score. If speech is missing or too quiet, the audio field reports insufficient evidence without inventing a score. The uploaded backend copy is still deleted after analysis. The original video and Parquet downloads stay untouched.

To inspect the audio score alone:

```powershell
.\.venv\Scripts\python.exe -m audio predict --video "C:\path\to\clip.mp4"
```

Dataset/source references: [official 2019 evaluation plan](https://www.asvspoof.org/asvspoof2019/asvspoof2019_evaluation_plan.pdf), [2021 challenge data policy](https://www.asvspoof.org/index2021.html), [community Parquet reupload](https://huggingface.co/datasets/Bisher/ASVspoof_2019_LA/tree/main/data).

## Spectrogram

After a completed audio score, the app shows a [spectrogram](spectrogram.py) of the decoded 16 kHz track: time from left to right, 0 to 8 kHz from bottom to top, and brightness from 80 dB below the loudest point up to that point. It uses 25 ms windows every 10 ms. It is a picture of the sound, not a model explanation: the voice model reads the raw waveform and never sees this image.

## AntiDeepfake Wav2Vec2 (active voice model)

`audio/wav2vec.py` runs the Wav2Vec2-Large model published by NII, and `audio/antideepfake.py` connects it to the app. It scores sections of about 4 seconds and averages the fake score. On In-the-Wild its EER is 1.91%; RawNet2 had 45.16%. See [the results and limits](experiments/antideepfake_wav2vec2_2027-01-02.md).

The ignored folder `data/runs/audio_antideepfake/` needs `w2v_large.ckpt` (1.27 GB, [from Zenodo](https://zenodo.org/records/15580543), MD5 `70bced5c38a06295ad01a9dc863dd9f7`), `training_summary.json`, `threshold.json` and `release_decision.json`. Copy the three JSON files from a team laptop. The licence is CC BY-NC-SA 4.0: credit NII, and do not use the model commercially.

```powershell
.\.venv\Scripts\python.exe -m audio activate --run data/runs/audio_antideepfake
.\.venv\Scripts\python.exe -m audio activate --run data/runs/audio_rawnet2   # go back
```

Restart the app after switching models.

## RawNet2 (GPU-trained, optional active model)

`audio/rawnet2.py` runs the RawNet2 checkpoint trained on the full ASVspoof 2019 LA training split. It reads the raw 16 kHz waveform in 64,600-sample windows (about 4 seconds) and averages the fake score. Output index 0 is fake; index 1 is real.

The ignored folder `data/runs/audio_rawnet2/` needs `epoch_96.pth`, `model.py`, `training_summary.json`, `threshold.json`, `release_decision.json` and `dataset_audit.json`. Epoch 96 had the best development accuracy (99.70%). The training notebook records a 4.62% EER on all 71,237 official evaluation clips.

| Same 1,000 official evaluation clips | Log-mel baseline | RawNet2 at 0.5 |
| --- | ---: | ---: |
| Balanced accuracy | 84.0% | 95.1% |
| Real clips flagged as fake | 8 / 500 | 15 / 500 |
| Fakes missed | 152 / 500 | 34 / 500 |

The 0.5 threshold was kept after checking the 2019 LA development scores: it missed 0.03% of fakes and flagged 2.71% of real clips. The equal-error point was 0.9996, which missed about 24 times more development fakes, so do not copy that `threshold.json` into the run folder. Never choose a threshold from evaluation scores.

On the [2021 LA evaluation set](experiments/rawnet2_v1_2021la_2026-12-29.md), RawNet2 reached a 9.14% EER and flagged 15.60% of real clips at 0.5.

```powershell
.\.venv\Scripts\python.exe -m audio predict --run data\runs\audio_rawnet2 --video "C:\path\to\clip.mp4"
.\.venv\Scripts\python.exe -m audio activate --run data/runs/audio_rawnet2
.\.venv\Scripts\python.exe -m audio activate --run data/runs/audio_baseline   # go back
```

Restart the app after switching models.

## RawNet2 v2 (experiment, not used in the app)

v2 was trained and tested on 31 December 2026. [It misses too many fakes](experiments/rawnet2_v2_2026-12-31.md), so the app does not use it. The steps below repeat the training.

v1 [depends on the quiet edges of the ASVspoof clips](experiments/rawnet2_call_conditions_2026-12-29.md). To retrain, upload `audio/notebooks/rawnet2_v2_training.ipynb` to the university Jupyter server and run its cells in order. The notebook contains a copy of `audio/notebooks/rawnet2_v2.py`; a test keeps the two the same.

- Quiet edges are removed from both classes. Each training clip is a random 64,600-sample crop with random echo, noise, volume and Opus, AAC or telephone coding. The label is never used when choosing an effect.
- Only 2019 LA train is used for training. The epoch and threshold come from 2019 LA dev, prepared the same way. The original dev result is reported separately.
- v1 and v2 are measured once on 2019 LA evaluation (original and with edges removed), 2021 LA and In-the-Wild.
- The network and input size are unchanged. Copy the exported files to `data/runs/audio_rawnet2_v2/`, then use `python -m audio activate --run data/runs/audio_rawnet2_v2`. The app refuses v2 until the team approves it in `release_decision.json`.
