# FaceForensics++ EfficientNet-B4 pilot — 11 December 2026

This is a small validation-only fine-tuning experiment on the university Jupyter GPU. The data and checkpoints stay on the university server and are not included in Git. Results below were transcribed from user-shared terminal screenshots; the checkpoint files were not independently retrieved or inspected from this workspace.

## Data and split

- Dataset folders: original YouTube c23 videos and the `Deepfakes` manipulation c23 videos.
- The user reported a scan of 2,000 videos with zero unreadable files.
- Seed 42, grouped split: train 1,600 videos (800 real, 800 fake), validation 200 (100/100), test 200 (100/100).
- The split groups fake source/target pairs with the referenced originals. The held-out test split has not been used for model selection or reported here.

## Validation observations

| Run | Training | Validation balanced accuracy | Validation ROC AUC | Confusion matrix (real/fake rows, real/fake columns) |
| --- | --- | ---: | ---: | --- |
| Pilot, `ffpp_b4_pilot` | 1 epoch, 4 frames/video | 0.525 | 0.5389 | `[[65, 35], [60, 40]]` |
| Pilot, `ffpp_b4_pilot_f8` | 1 epoch, 8 frames/video | 0.555 | 0.5909 | `[[71, 29], [60, 40]]` |
| Resume, `ffpp_b4_resume_f8_e4` | Epoch 3 completed | 0.725 | 0.8277 | `[[88, 12], [43, 57]]` |

The resumed run was interrupted during epoch 4 at training step 175/1600. A new best validation checkpoint had been saved after epoch 3. The next run can resume from that checkpoint, repeating epoch 4 from its beginning; it cannot continue at step 175.

These are validation measurements from one fixed split, not test results or evidence of KYC readiness. The 200-video validation set and the short pilot runs give noisy estimates. Keep the held-out test untouched until model/configuration selection is frozen.

## Reproducibility and artifacts

The university server paths shown in screenshots:

- Data: `/home/jupyter-56189/datasets/faceforensics`
- 4-frame pilot checkpoint: `/home/jupyter-56189/datasets/ffpp_b4_pilot/best.pt`
- 8-frame pilot checkpoint: `/home/jupyter-56189/datasets/ffpp_b4_pilot_f8/best.pt`
- Resumed run checkpoint folder: `/home/jupyter-56189/datasets/ffpp_b4_resume_f8_e4`

The experiment script supports resuming model and optimizer state, periodic training progress, epoch metrics in `metrics.jsonl`, and a final `last.pt` checkpoint. This code was prepared to make the next resumed run observable and recoverable; the interrupted run itself did not produce `last.pt`.
