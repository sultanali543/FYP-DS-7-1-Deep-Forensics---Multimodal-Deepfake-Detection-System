# RawNet2 on call-like audio — 29 December 2026

Three clips of a real video call were given the final result FAKE. EfficientNet-B4 scored them 0.03 to 0.04; RawNet2 scored them 0.95 to 1.00. This check looks for the cause.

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

Room echo is the main cause found here. The model was trained on clean speech without echo or noise. A higher limit would not help, because genuine echoed clips have a median score of 0.99.

The echo is one simulated room, so real rooms will differ. The three call recordings were deleted after analysis, so their echo could not be measured.

Until the model is retrained with echo, noise and call compression, a strong RawNet2 score alone gives SUSPICIOUS, not FAKE.
