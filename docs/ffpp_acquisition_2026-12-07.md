# FaceForensics++ c23 acquisition status — 7 December 2026

This is a data acquisition checkpoint, not a model training result. The files are on the university Jupyter machine under `/home/jupyter-56189/datasets/faceforensics`; datasets and model weights are not committed to Git.

## Last verified inventory

The Jupyter terminal reported `du -sh` as **25G**. A file count reported:

| Category | MP4 files observed |
| --- | ---: |
| `original_sequences/youtube/c23/videos` | 1,000 |
| `original_sequences/actors/c23/videos` | 363 |
| `manipulated_sequences/Deepfakes/c23/videos` | 1,000 |
| `manipulated_sequences/DeepFakeDetection/c23/videos` | 2,776 |

This is **5,139 listed MP4 files** in the four named categories. Another three files appeared under an unclassified `c23/videos` path and were not included. A later downloader progress display reached 2,785/3,068 for DeepFakeDetection, but no subsequent file inventory verified that count. File existence alone does not establish that every interrupted download is complete or decodable.

The volume showed approximately **420G available** at the last disk check. The downloader was run for all c23 videos via the EU2 mirror. Earlier sessions stopped on network/SSL errors and the university service was sometimes unavailable. On restart, the script prints warnings that it is skipping existing files; these warnings are expected, but the skipped files still need integrity checks.

## Next checks before visual training

1. Recount files and available disk space after the current download session finishes or stops.
2. Check video decodability and identify zero-byte or truncated files, especially around interrupted transfers. Do not assume a skipped file is valid.
3. Obtain and apply the official FF++ split information. Keep each manipulated pair and its source originals in the same train, validation, or test split to avoid leakage.
4. Start a separate visual training experiment on verified real and manipulated c23 videos; retain the existing DFDC CPU baseline and its test report for comparison.
5. Evaluate on held-out source groups and record genuine-video false alarms, fake misses, coverage, and configuration. Treat cross-dataset and KYC performance as unmeasured until independently tested.

This note records a user-shared terminal snapshot. It does not claim that the full FF++ dataset was acquired or that a new checkpoint has been trained.
