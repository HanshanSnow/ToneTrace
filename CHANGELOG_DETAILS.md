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

## [2026-12-15 19:17] **ToneTrace 2.1.0 community build** | Author: `Codex`

### Change #1
- **What**: Added `src/tex_report.py` and `src/tests/test_tex.py`. Updated the report writer, desktop controls, dialog, CLI and application version metadata. Preserved the community settings namespace, neutral defaults and generic starting profile. Added ignores for user TeX, MSI and auxiliary files.
- **Why**: Keep the numeric results and WAV identifiers consistent across editable and ready-to-read reports, with no TeX dependency during export.
- **Verification**: 41 tests passed on native Windows, including eight paired-export tests for collisions, partial failure, concurrent edits, escaping, custom columns and door data. An initial offscreen display constrained the dialog-centering test; the unchanged assertion passed on the native platform.

### Change #2
- **What**: Refreshed `README.md`, the guide and desktop screenshots. Rebuilt `docs/example-report.pdf` and `.tex` from the four synthetic WAVs with portable relative paths.
- **Why**: Explain where the two files go, how to edit a copy, and why TeX changes do not rerun analysis.
- **Verification**: Checked all ten guide destinations and 38 internal links. Compiled the example twice with XeLaTeX without shell escape. Both two-page documents had matching frequencies, dBFS values, source filenames and eight working cross-page links.

### Change #3
- **What**: Added `tools/build_msi.py` for a per-user x64 WiX installer and built the directory-based portable archive. The installer creates only a Start menu shortcut, not a desktop shortcut.
- **Why**: Offer installation and portable use without mixing application files and reports or replacing other shortcuts.
- **Verification**: Verified the installer database, single embedded cabinet, per-user paths and registry scope. Compared all 195 files after administrative extraction and ZIP extraction, launched both applications and reproduced the four-WAV batch twice from each. An existing TeX file was preserved, both new pairs received matching suffixes, and inputs were unchanged. Inspected public defaults, documentation, release files and embedded Python modules for private data.
- **Scope**: The packages are unsigned. Windows Installer registration, repair and uninstallation were not exercised on the host. ICE91 warnings reflect the deliberate per-user installation path.
