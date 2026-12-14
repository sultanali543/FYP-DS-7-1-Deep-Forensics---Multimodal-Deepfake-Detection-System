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

The terminal indicates epoch 5 saved a new best validation checkpoint. The separate `last.pt` is the final epoch checkpoint. The held-out test split remains untouched and no test performance is claimed. This is a promising validation observation on one fixed 200-video split, not proof of generalization or readiness for bank KYC. Final evaluation should be performed once model selection and threshold are frozen.
