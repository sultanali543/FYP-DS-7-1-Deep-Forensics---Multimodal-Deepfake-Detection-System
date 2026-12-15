# FF++ B4 resumed training — 14 December 2026

This note records the completed continuation of the FF++ c23 Deepfakes pilot on the university Jupyter GPU. Training status and metrics below were read from the user-shared terminal screenshot. Dataset and checkpoint weights remain on the university server and are not committed.

## Run configuration

- Starting checkpoint: `/home/jupyter-56189/datasets/ffpp_b4_resume_f8_e4/best.pt` (epoch 3, validation balanced accuracy 0.7250).
- Output: `/home/jupyter-56189/datasets/ffpp_b4_resume_f8_e5/`.
- Continued for epochs 4 and 5, with 8 sampled frames per video, batch size 8, image size 300, seed 42, and the same grouped train/validation/test manifest.
- Epoch 4 and epoch 5 completed. The terminal reported both a new best validation checkpoint and a final `last.pt` checkpoint.

## Best observed validation result

At epoch 5, on 200 validation videos (100 real and 100 fake):

- Balanced accuracy: **0.7900**
- ROC AUC: **0.9142**
- Confusion matrix, real/fake rows and real/fake columns: `[[94, 6], [36, 64]]`
- Training elapsed time reported for epoch 5: **2400.2 seconds**

The terminal indicates epoch 5 saved a new best validation checkpoint. The separate `last.pt` is the final epoch checkpoint. The best validation checkpoint was selected for a single held-out test evaluation on 15 December 2026. The test set was not used for model selection or threshold tuning.

## Held-out test evaluation — 15 December 2026

The selected `best.pt` checkpoint was evaluated once on the 200-video test split from the same saved manifest (100 real, 100 fake), using 8 frames/video and the script's fixed 0.5 decision threshold. The result was read from the user-shared Jupyter terminal screenshot:

- Balanced accuracy: **0.8050**
- ROC AUC: **0.9015**
- Confusion matrix, real/fake rows and real/fake columns: `[[92, 8], [31, 69]]`
- Real-video specificity: 92%; 8/100 real videos were classified as fake.
- Fake-video recall: 69%; 31/100 fake videos were classified as real.

This is a result for this fixed FF++ c23 Deepfakes split and protocol only. Do not tune the threshold or model based on this test result. It does not establish performance on bank KYC video, other datasets, or other manipulation methods. The checkpoint and dataset remain on the university server; no binary artifacts are included in Git.
