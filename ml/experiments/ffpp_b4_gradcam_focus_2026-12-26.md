# EfficientNet-B4 Grad-CAM face focus — 26 December 2026

Question: when the FF++ EfficientNet-B4 model scores a video, is its evidence on the face?

## Method

- Model: the integrated checkpoint, `ffpp-efficientnet-b4`, epoch 5, full frames resized to 300 x 300.
- Videos: the first 12 real and first 12 fake videos of the DFDC sample **validation** split. The test split was not used, and no model or threshold was chosen from this result. Two real videos had fewer than four frames with one clear face and were skipped, leaving 10 real and 12 fake.
- Heat share: the part of the Grad-CAM heat inside the YuNet face box, which includes a 25% margin.
- Face area: the part of the frame the same box covers. Evenly spread heat would give a heat share equal to this.
- Peak in face: how often the hottest point of a frame is inside the box.

Reproduce it with `python -m ml.face_focus --per-class 12`.

## Result

| Group | Videos | Mean heat share | Mean face area | Peak in face |
| --- | ---: | ---: | ---: | ---: |
| All | 22 | 18.5% | 4.2% | 26% |
| Fake, scored 0.5 or higher | 3 | 65.7% | 7.1% | 96% |
| Fake, scored below 0.5 (missed) | 9 | 13.6% | 3.9% | 24% |
| Real | 10 | 8.8% | 3.5% | 8% |

On the same 22 videos the model scored 3 of 12 fakes at 0.5 or higher and no real video, with an ROC AUC of 0.52, close to chance.

## Reading

- The model can use the face: in all three fakes it caught, most of the heat was on it.
- In most missed fakes the strongest evidence it found was elsewhere, such as furniture or walls.
- Faces cover about 4% of these frames. After resizing to 300 x 300 little facial detail remains. This is a plausible cause, not a proven one.
- The result supports retraining on face crops. It does not show how much crops would help.

## Limits

This is 22 videos from a dataset the model was not trained on. DFDC labels are per clip and can include voice-only fakes, which a visual model cannot see. Heat is scaled within each frame, so it shows where the evidence was, not how strong it was. Grad-CAM maps are 10 x 10 and coarse; they do not locate edited pixels.
