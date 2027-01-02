# AntiDeepfake Wav2Vec2 voice model — 2 January 2027

The app now uses a published voice model in place of RawNet2. **On In-the-Wild its equal error rate (EER) is 1.91%. RawNet2 had 45.16% on the same 31,779 clips.**

**This project did not train the model.** The weights are `w2v_large.ckpt` from the National Institute of Informatics (NII), Japan: [Zenodo record](https://zenodo.org/records/15580543), [paper](https://arxiv.org/abs/2506.21090), [code](https://github.com/nii-yamagishilab/AntiDeepfake). The licence is CC BY-NC-SA 4.0, so commercial use is not allowed. `audio/wav2vec.py` runs the weights in plain PyTorch. With equal random weights it gave the same output as the Wav2Vec2 network in the `transformers` library (largest difference 0.000006).

## In-the-Wild

19,963 real and 11,816 fake clips of public figures, scored as whole clips on a Google Colab T4 GPU with [this notebook](../notebooks/antideepfake_itw_test_colab.ipynb). The authors do not list this dataset in their training data. Their paper also reports 1.91%.

| Limit | Real clips flagged | Fake clips missed |
| --- | ---: | ---: |
| 0.30, end of the Real band | 4.70% | 1.17% |
| 0.50, voice verdict | 2.95% | 1.52% |
| 0.65, start of the strong signal | 2.04% | 1.88% |

ROC AUC is 0.9971. All three limits were fixed before the test and were not changed after it.

## Small local check

20 real and 20 fake clips (seed 7) from the local ASVspoof 2019 LA subset, scored by both models. A count is the number of clips scored 0.65 or higher.

| Clips | Real, RawNet2 | Real, Wav2Vec2 | Fake, RawNet2 | Fake, Wav2Vec2 |
| --- | ---: | ---: | ---: | ---: |
| Original | 0 of 20 | 0 of 20 | 20 of 20 | 20 of 20 |
| Quiet edges removed | 18 | 0 | 20 | 19 |
| Quiet edges removed, room echo added | 19 | 0 | 20 | **6** |

ASVspoof 2019 LA is in the authors' training data, so these clips are not an independent test.

## Limits

- **Room echo can hide a fake voice.** With simulated echo, 12 of the 20 fakes scored below 0.30. The echo is one simulated room; real rooms will differ.
- The app scores sections of about 4 seconds and averages them. The In-the-Wild test scored whole clips.
- The model has not been tested on bank calls, or on Urdu speech.
- The voice alone still gives SUSPICIOUS, not FAKE. The voice of a video call is still not checked.
