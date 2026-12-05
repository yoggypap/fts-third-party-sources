# Control build from this kit (2026-12-03)

A copy of `build/` and the `assets/` archives was built outside the Frame Timing Studio source tree, with an empty
environment (`env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin HOME=...`), `python3 -I` (Python 3.15.2),
no network access needed (all archives taken from `assets/` and checked against the pinned SHA-256), and no Frame
Timing Studio code.

| Step | Command (from the copy of `build/`) | Time | Result |
| --- | --- | --- | --- |
| FFmpeg GPL programs (x264, x265, SVT-AV1) | `python3 -I tools/build_ffmpeg_gpl.py --work-dir <path without spaces>` | 87 s | `ffmpeg` `1f5d4666…62112` and `ffprobe` `bd6192ff…321e6`: **byte-identical** to `Contents/Resources/ffmpeg-gpl/bin` of the application |
| FFmpeg LGPL programs | `python3 -I tools/build_ffmpeg.py` | 37 s | `ffmpeg` `03afa0fd…e0c4` and `ffprobe` `d2c3a528…6784`: **byte-identical** to `Contents/Resources/ffmpeg/bin` |

The regenerated records (`configure-command.txt`, `ffmpeg-buildconf.txt`, the component lists, `build-environment.txt`
and `audit-report.json`) are identical to the ones in this release folder, except the informational build time.
The toolchain is in `ffmpeg-lgpl-cli/build-environment.txt` and `ffmpeg-gpl-cli/build-environment.txt`.

Not rebuilt here: the FFmpeg shared libraries and PyAV (their scripts and records are in this kit; the rebuild replaces
the `av` package of the chosen Python) and the Qt for Python wheels (official PyPI builds, verified section by section
with `tools/verify_qt_binaries.py`, see `qt-pyside6/PROVENANCE.md`).
