## [2026-12-15 17:33] **ToneTrace 2.0.0 community build** | Author: `Codex`

### Change #1
- **What**: Prepared the separate desktop and CLI application in `src/`. It starts with a general-purpose spectrum preset in the GUI, keeps a dedicated settings namespace and defaults to a user-relative reports directory. Added `src/build.py`, pinned requirements and directory-based packaging for Windows x64.
- **Why**: Allow a fresh installation without requiring a particular lab's folder structure or sharing existing settings. Keep runtime components replaceable.
- **Verification**: Verified successful startup, shutdown and batch processing. The source tests use temporary directories, synthetic audio, and independent metadata. Matched the duplicate-test fixtures after anonymizing them. All 33 tests passed.

### Change #2
- **What**: Added configurable filename fields, shared inputs, a restricted scalar expression evaluator, targeted FFT peaks, interval metrics, monochrome report tables and two-way WAV references. Added the worked example under `examples/` and its report and screenshots in `docs/`.
- **Why**: Make each measurement traceable and allow readers to reproduce results with no third-party data.
- **Verification**: The four synthetic signals returned 500, 750.5, 499.5 and 750 Hz. With a reference of -20 dBFS, the four differences were 0, -6, -3 and -9 dB. The two-page example PDF has four source links and four returns.

### Change #3
- **What**: Documented installation, custom profiles, FFT behavior, command-line usage and limitations in `README.md` and `docs/ToneTrace-Guide-zh-CN.pdf`. Added `LICENSE`, `THIRD_PARTY_NOTICES.md`, `.gitattributes` and a restrictive `.gitignore`.
- **Why**: Separate the reusable software, documentation and test tones from user settings and experiment inputs.
- **Verification**: Checked all nine manual destinations and the example report. Unpacked the portable archive to a new directory, checked SHA-256 digests, ran the four-WAV example there, and confirmed that all input files remained byte-identical.
- **Scope**: Tests cover digital levels, not calibrated sound pressure. No field recordings or unrelated workbooks are distributed.
