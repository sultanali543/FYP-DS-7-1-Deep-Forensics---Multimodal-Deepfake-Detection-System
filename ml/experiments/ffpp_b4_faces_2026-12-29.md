# EfficientNet-B4 on face crops — 29 December 2026

## Method

- Data: FaceForensics++ c23, 1,000 original videos and 1,000 each of Deepfakes, Face2Face, FaceSwap and NeuralTextures. Same seed-42 source split as the full-frame model.
- Input: up to 16 YuNet face crops per video, 300 x 300 pixels, 25% margin. The video score is the mean fake probability of its crops.
- 16 NeuralTextures files (14 train, 2 validation) were incomplete downloads and were left out. Videos with fewer than four clear faces were also left out.
- Epoch 14 of 15 was selected by validation ROC AUC. The 0.584 threshold also comes from validation.
- Checkpoint SHA-256: `f8cbc3c90218239e794d747dfff5d659544a5c37286255706dbd9b041f77b45c`. It is not in Git.

## Held-out test, run once

495 of 500 videos could be scored. Fake figures are averaged over the four types.

| Measure | Result |
| --- | ---: |
| Balanced accuracy | 95.1% |
| ROC AUC | 0.985 |
| Real videos flagged | 3 of 99 |
| Fakes missed | 6.8% |
| Missed by type | Deepfakes 1.0%, Face2Face 5.1%, FaceSwap 3.0%, NeuralTextures 18.2% |

## Check on DFDC

282 videos of the DFDC sample's train and validation splits (55 real, 227 fake); the test split was not used. ROC AUC 0.86. At 0.584 the model caught 116 fakes and flagged 3 real videos. This is an estimate: it used stored 224-pixel crops enlarged to 300. DFDC labels can include voice-only fakes.

## Check on DeepFakeDetection

Run on 30 December 2026 with `ml/check_dfd.py`, after the model and its limits were fixed. This dataset was not used for training. The script took all 363 real actor videos on the server and 400 fakes (seed 42), spread across person pairs. Of these, 714 were scored: 48 had too few clear faces and 1 file could not be read.

ROC AUC 0.912 (95% interval 0.891 to 0.934, resampling the 28 actors). Balanced accuracy at 0.584 was 81.9%.

| Videos | Real flagged at 0.584 | Fakes caught at 0.584 | Fakes below 0.35 | ROC AUC |
| --- | ---: | ---: | ---: | ---: |
| All | 44 of 339 | 288 of 375 | 31 | 0.912 |
| Scene name says walking or leaving a room | 41 of 118 | 105 of 126 | 5 | 0.858 |
| Other scenes | 3 of 221 | 183 of 249 | 26 | 0.960 |

Most false alarms come from the walking scenes. This split was made after seeing the scores, so it is a lead, not a proven cause. Motion, distance and small faces were not tested separately. The limits were not changed because of this result.

## Limits for the final result

Chosen on 493 FF++ validation videos, not on test videos:

| Limit | Value | On validation |
| --- | ---: | --- |
| FAKE from | 0.584 (was 0.70) | Catches 94.4% of fakes instead of 90.5%; flags 5.1% of real videos instead of 3.0% |
| REAL below | 0.35 (unchanged) | 3.6% of fakes fall below it, and 90.9% of real videos |

The FAKE limit is the model's own validation threshold. The REAL limit was kept low because letting a fake pass as real is the more serious error. On the DFDC videos above, 72 of 227 fakes still scored below 0.35. The full-frame checkpoint keeps the proposal's limits, and the audio limits are not calibrated yet.
