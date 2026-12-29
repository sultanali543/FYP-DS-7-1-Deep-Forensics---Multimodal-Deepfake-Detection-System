# RawNet2 on call-like audio — 29 December 2026

Three clips of a real video call were given the final result FAKE. EfficientNet-B4 scored them 0.03 to 0.04; RawNet2 scored them 0.95 to 1.00. This check looks for the cause.

**Finding: the model relies heavily on the quiet edges of the ASVspoof clips.** Without them it scores almost all speech as fake, so its score is not reliable on continuous speech from calls and videos.

## Call-like changes

42 genuine and 42 spoofed clips were drawn (seed 7) from the local 1,000-clip ASVspoof 2019 LA evaluation subset and changed in ways a call can change speech. No model or limit was chosen from this result.

| Condition | Genuine scored 0.65 or higher | Spoofed scored 0.65 or higher |
| --- | ---: | ---: |
| Clean | 1 of 42 | 40 of 42 |
| AAC 128 kb/s | 1 | 40 |
| Opus 24 kb/s, then AAC | 2 | 42 |
| Noise at 20 dB | 3 | 38 |
| Half volume | 0 | 40 |
| Room echo | 27 | 42 |
| Room echo, noise, Opus and AAC | 34 | 41 |

Room echo had the largest effect of these changes. A higher limit would not help, because genuine echoed clips have a median score of 0.99.

The echo is one simulated room, so real rooms will differ. The three call recordings were deleted after analysis, so their echo could not be measured.

## Quiet edges

The same 84 clips were scored again after removing the quiet part at each end (10 ms frames below 5% of the loudest frame). The speech itself was not changed.

| Version | Genuine at 0.65 or higher | Spoofed at 0.65 or higher | ROC AUC |
| --- | ---: | ---: | ---: |
| Original | 1 of 42 | 40 of 42 | 0.997 |
| Quiet edges removed | 42 | 42 | 0.625 |
| Removed, volume at 20% | 31 | 40 | 0.723 |
| Removed, artificial quiet edges added | 37 | 41 | 0.791 |

A 48-second uploaded video with continuous speech scored above 0.998 in all 12 segments. Four of its segments played at 20% volume scored 0.002, so loudness also changes the result. Echo may act in the same way as removing the edges, because it fills quiet parts; this was not tested separately.

Neither volume nor artificial edges is a usable fix. The 4.62% equal error rate remains the measured result on the unmodified ASVspoof 2019 LA evaluation set, but it does not describe continuous speech.

## What follows

- Until the model is retrained, a strong RawNet2 score alone gives SUSPICIOUS, not FAKE.
- Retraining should remove quiet edges from both classes, take random crops, and vary volume, echo, noise and compression equally for both classes.
- Epoch and threshold should be chosen on development data prepared the same way. The evaluation sets should not be used for training.

This is a small diagnostic on 84 clips, not a benchmark.
