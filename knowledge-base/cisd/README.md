# Techriz CISD study

Source material is the user's `CISD` GitHub release. The two originals are intentionally not copied into Git: both are available from that release. The source asset hashes, frame offsets and transcript model are recorded in `study.md`.

The timestamped transcripts are machine generated with faster-whisper `small.en` (CPU int8). They are useful for finding passages; ambiguous wording was checked against the original video frames before defining the executable alert. The selected PNGs preserve the source's native 738 × 480 pixels without upscaling or recompression.

`extract_frames.py` and `transcribe.py` reproduce the local research workflow when the release assets are placed in `source/shortcut.mp4` and `source/confirmations.mp4`. Selected evidence frames are kept here; the full frame dump and source videos remain working files.

See [the rule study](study.md) for the model definition, timeframe guide and limits.
