# Frame Timing Studio 1.0.0 build 10, Windows x64: third-party sources

This folder covers the third-party components of **Frame Timing Studio 1.0.0, build 10, Windows x64, commercial
profile**: a portable PyInstaller folder, not code-signed, built by the Windows build workflow (run 47230010095,
portable ZIP SHA-256 `9c589f44510be57aed3450a5057387aa72ae35b345d029584b6817cf9c84d145`).

**Status.** Build 10 is an internal candidate, not the final public Windows release. It contains the LGPL FFmpeg
configuration only. **A Windows build with the extended encoders (x264, x265, SVT-AV1) is not covered by this folder
or by anything else published here for Windows.** The application itself is not published.

| File | Content |
| --- | --- |
| `SHA256SUMS` | Source archives of this folder. All of them are files of the GitHub release [windows-x64-1.0.0-build10](https://github.com/yoggypap/fts-third-party-sources/releases/tag/windows-x64-1.0.0-build10). |
| `MANIFEST.json` | Components, versions, licenses, archives and SHA-256, verification status. |
| `BUILDING.md` | Tool versions and the steps that rebuild the FFmpeg CLI, the FFmpeg DLLs and PyAV. |
| `REPLACING_LGPL_DLLS.md`, `REPLACING_LIBRARIES.txt` | How to build and put modified Qt, PySide6, Shiboken and FFmpeg libraries into your copy. |
| `THIRD_PARTY_NOTICES.txt`, `licenses/` | Current edition of the Windows notices and the license texts of the release. Build 10 carries an earlier edition of the notices without the source address and contact. |
| `build-records/` | Records copied from the release folder (configure commands, audit reports, checksums). Line endings are those of the release. The PE audit is an excerpt without the proprietary binaries. |
| `../../../build/` | Build scripts and manifests, shared with the macOS release (MIT, `build/LICENSE`). |

## Getting the source archives

```sh
cd releases/windows-x64/frame-timing-studio-1.0.0-build10
base=https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10
awk '{print $2}' SHA256SUMS | while read -r name; do curl -fLO "$base/$name"; done
shasum -a 256 -c SHA256SUMS
```

## What was verified (2026-12-05)

* The FFmpeg programs and the seven FFmpeg DLLs of the application equal the workflow's FFmpeg artifacts byte for byte.
* The build scripts and manifests carried by the release equal the files in `build/` apart from line endings.
* All 15 Qt, PySide6 and Shiboken binaries of the release equal the official PyPI wheels byte for byte; only the
  Microsoft Visual C++ runtime copies beside them were replaced.
* The unchanged build scripts start from a copy of `build/` alone. The audit step of the FFmpeg script was replayed on
  macOS with the Build 10 binaries and recorded program outputs, and gave the same component lists.

## Not verified

* A rebuild on Windows from this kit. Byte-for-byte reproduction has not been demonstrated.
* Replacing a library in the application on a real Windows computer.
* The workflow marked its source tree as modified at build time (source commit and tree digest in `MANIFEST.json`).
  The third-party scripts and manifests are not affected, as compared above.

## What the Windows release contains that needs source

| Component | License | Source in the kit |
| --- | --- | --- |
| FFmpeg 9.0.2 CLI (`ffmpeg.exe`, `ffprobe.exe`), LGPL configuration | LGPL-2.1-or-later | FFmpeg 9.0.2 release archive (same SHA-256 as macOS, reused) + Windows configure command, build log records and build script |
| FFmpeg 9.0.2 shared libraries for PyAV (7 DLLs) | LGPL-2.1-or-later | same archive + the PyAV profile, configure command and build script |
| Intel libvpl 2.15.0 dispatcher (static, in both FFmpeg builds) | MIT | archive (new) |
| NVIDIA nv-codec-headers n12.1.14.0, AMD AMF headers 1.5.3 | MIT | archives (new; headers only) |
| zlib 1.3.1 (static, in the FFmpeg DLLs) | Zlib | archive (new) |
| PyAV 18.1.0, rebuilt from source | BSD-3-Clause | `av-18.1.0.tar.gz` (same SHA-256 as macOS, reused) + Windows build script |
| Qt 6.11.0 (Core, Gui, Widgets; plugins qwindows, qoffscreen, qmodernwindowsstyle, qjpeg, qtiff) | LGPLv3 | `qtbase` and `qtimageformats` 6.11.0 archives (reused) |
| PySide6 Essentials 6.11.0, Shiboken6 6.11.0 (official PyPI Windows wheels, unmodified) | LGPLv3 | `pyside-setup` 6.11.0 archive (reused) + wheel SHA-256 |
| `opengl32sw.dll` from the PySide6 wheel (Mesa 11.2.2, LLVM 3.6.2) | MIT and others; LLVM: NCSA | notices in `licenses/opengl32sw-Mesa-LLVM/`; upstream Mesa archive for reference |

Not part of this Windows release, so not in this folder: Sparkle (macOS only), the standalone Python 3.12.14 build
(macOS only), and the GPL extended encoders (x264, x265, SVT-AV1): Build 10 was built with `--extended 0`
(`extended_encoders_included: false` in its build manifest). If a later Windows release includes them, its folder
must add the GPL sources as the macOS kit does.

Components without a source obligation (Python 3.12.10 and its bundled libraries, NumPy, PyYAML, the PyInstaller
bootloader under its exception, the Rust crates and standard library, the Microsoft Visual C++ runtime) are listed in
`MANIFEST.json` for completeness, with the upstream archive where one is recorded.

Nothing in this folder or the kit may contain Frame Timing Studio's closed source, the native protection module,
license secrets, keys or customer data.
