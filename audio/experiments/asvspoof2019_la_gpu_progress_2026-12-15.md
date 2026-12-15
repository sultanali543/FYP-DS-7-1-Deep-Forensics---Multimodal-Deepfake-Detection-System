# ASVspoof 2019 LA GPU training progress — 2026-12-15

## Completed

- Downloaded and extracted the official ASVspoof 2019 LA archive on the university JupyterHub.
- Verified the training and development protocols and audio format (16 kHz, mono FLAC).
- Prepared protocol-filtered train and development lists (25,380 train and 24,844 development utterances); evaluation data was not included in training.
- Trained an experimental log-mel CNN on the RTX 4090. Best development balanced accuracy was 95.60% at threshold 0.599. The held-out 2019 LA evaluation diagnostic was 89.35% balanced accuracy (2.38% real false alarms; 18.91% spoof misses).
- A gain/noise fine-tuning experiment reached 91.31% best development balanced accuracy and was rejected. The original log-mel checkpoint remains the preferred experimental checkpoint on JupyterHub.

## In progress

- Prepared the official ASVspoof 2021 LFCC-LCNN baseline for the full 2019 LA train/dev protocol.
- Training has not been verified as complete. The official 2021-era code encountered PyTorch 2.5 compatibility errors (`torch.stft` and removed `torch._six` / `torch.rfft` APIs). Do not report LFCC-LCNN metrics until a successful run and dev evaluation are recorded.

## Limitations

The log-mel CNN is an experimental research baseline, not a production or calibrated KYC detector. ASVspoof metrics do not establish performance on phone/WhatsApp KYC recordings. The evaluation result has already been viewed and must not be used to tune future experiments. Model checkpoints and dataset files remain outside Git.
