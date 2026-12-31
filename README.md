# Frame Timing Studio: third-party source materials

This repository publishes the third-party sources, build configurations, build and install scripts, license texts
and notices for Frame Timing Studio. It does not contain Frame Timing Studio itself or its source code.

**Covered: the releases listed below.** macOS 1.0.0 (builds 6, 8, 9), 1.0.1 (build 18), 1.0.2 (build 20) and 1.0.3 (build 23); Windows 1.0.0 (build 16),
1.0.1 (build 17), 1.0.2 (build 19) and 1.0.3 (build 24). The folders of the Windows build 10 candidate and of the local control builds 4
to 8 describe builds which are **not** official releases. If you received a copy for a release or configuration that is
not listed, use the source materials or instructions supplied with it, or ask at the contact address.

Use **yoggypap@gmail.com** for source and library replacement requests. The components are licensed under their
own terms (GNU GPL, GNU LGPL, BSD, MIT and others), listed per release. Access to source materials is
independent of application purchase, activation and acceptance of the Frame Timing Studio License Agreement.

## Layout

| Path | Contents |
| --- | --- |
| `releases/<os>-<arch>/frame-timing-studio-<version>-build<N>/` | One folder per application release: `MANIFEST.json` (each shipped binary → source archive → configuration → scripts → license, with SHA-256), the exact build records of the shipped FFmpeg builds, Qt provenance, `REPLACING_LIBRARIES.txt` and the complete license texts (`licenses/`). |
| `assets/` | `SHA256SUMS` of the upstream source archives. The archives themselves are files of the GitHub release (see below), one copy each, shared by all configurations. |
| `build/` | Stand-alone build and install scripts with the pinned manifests, in the directory layout they expect (`build/tools`, `build/third_party/...`). They use no code of the application. MIT License (`build/LICENSE`). |
| `WRITTEN_OFFER.md` | Build-specific GPLv2 written offer for copies supplied under section 3(b). |

## Releases

| Release | OS / architecture | Components |
| --- | --- | --- |
| [1.0.3 (Build 24)](releases/windows-x64/frame-timing-studio-1.0.3-build24/) | Windows x64 | Same third-party materials as build 19 |
| [1.0.2 (Build 19)](releases/windows-x64/frame-timing-studio-1.0.2-build19/) | Windows x64 | FFmpeg 9.0.2 LGPL and GPL programs (x264, x265, SVT-AV1) and LGPL shared libraries with libvpl, nv-codec-headers, AMF headers and zlib; PyAV 18.1.0; Qt, PySide6 and Shiboken6 6.11.0; Mesa/LLVM `opengl32sw.dll` |
| [1.0.1 (Build 17)](releases/windows-x64/frame-timing-studio-1.0.1-build17/) | Windows x64 | Same third-party materials as build 19 |
| [1.0.0 (Build 16)](releases/windows-x64/frame-timing-studio-1.0.0-build16/) | Windows x64 | Same third-party materials as build 17 |
| [1.0.2 (Build 20)](releases/macos-arm64/frame-timing-studio-1.0.2-build20/) | macOS arm64 | Same FFmpeg, PyAV and Qt binaries as build 9 |
| [1.0.3 (Build 23)](releases/macos-arm64/frame-timing-studio-1.0.3-build23/) | macOS arm64 | Same FFmpeg, PyAV and Qt binaries as build 9 |
| [1.0.1 (Build 18)](releases/macos-arm64/frame-timing-studio-1.0.1-build18/) | macOS arm64 | Same FFmpeg, PyAV and Qt binaries as build 9 |
| 1.0.0 (Build 10, internal candidate; see its folder) | Windows x64 | FFmpeg 9.0.2 LGPL programs and shared libraries with libvpl, nv-codec-headers, AMF headers and zlib; PyAV 18.1.0; Qt 6.11.0, PySide6 6.11.0 and Shiboken6 6.11.0 |
| Local control builds 4 to 8 (not an official release; see its folder) | Windows x64 | FFmpeg 9.0.2 GPL programs with x264 (b35605a), x265 4.3 and SVT-AV1 4.3.0 |
| 1.0.0 (Build 9; builds 6 and 8 ship the same FFmpeg, PyAV and Qt binaries) | macOS arm64 | FFmpeg 9.0.2 LGPL programs; FFmpeg 9.0.2 LGPL shared libraries with PyAV 18.1.0; FFmpeg 9.0.2 GPL programs with x264 (b35605a), x265 4.3 and SVT-AV1 4.3.0; Qt 6.11.0, PySide6 6.11.0 and Shiboken6 6.11.0 |

## Getting the source archives

The commands here are for macOS; for Windows see the README of its release folder.

Download all files of the release
[macos-arm64-1.0.0](https://github.com/yoggypap/fts-third-party-sources/releases/tag/macos-arm64-1.0.0)
into `assets/` of a copy of this repository. No account is needed. The automatic "Source code" archives of GitHub
contain only this repository, not the upstream sources.

```sh
git clone https://github.com/yoggypap/fts-third-party-sources.git
cd fts-third-party-sources/assets
base=https://github.com/yoggypap/fts-third-party-sources/releases/download/macos-arm64-1.0.0
awk '{print $2}' SHA256SUMS | while read -r name; do curl -fLO "$base/$name"; done
shasum -a 256 -c SHA256SUMS
```

## Building (macOS)

To rebuild a component, copy its archives into the cache folder named in its manifest (for example
`build/third_party/ffmpeg/.cache/ffmpeg-9.0.2.tar.xz`, `build/third_party/ffmpeg-gpl/.cache/` for x264, x265 and
SVT-AV1, `build/third_party/pyav/.cache/av-18.1.0.tar.gz`) and run the script from `build/`:

| Component | Command (macOS 15 arm64, Xcode command line tools) |
| --- | --- |
| FFmpeg LGPL programs | `python3 tools/build_ffmpeg.py` |
| FFmpeg GPL programs | `python3 tools/build_ffmpeg_gpl.py --work-dir <path without spaces>` (also needs CMake; NASM is not used on arm64) |
| FFmpeg shared libraries and PyAV | `python3 tools/build_pyav_ffmpeg.py`, then `TRDROP_BUILD_PYTHON=<python3.12> sh tools/build_pyav_runtime.sh` (Cython and wheel in that Python). The second step replaces the `av` package of that Python: use a separate virtual environment. `tools/audit_pyav_runtime.py` checks the result |

Each script checks the result against the pinned version and configuration (`tools/kit_inspect.py`). The recorded
`configure-command.txt`, `ffmpeg-buildconf.txt` and `build-environment.txt` of each release are the reference. The
scripts need only the Python standard library and the listed tools, and also run isolated (`python3 -I`, empty
environment, no network once the archives are in place). `CONTROL_BUILD.md` of a release records a reproduction.

The Qt for Python wheels are the official PyPI builds; see `qt-pyside6/PROVENANCE.md` of the release.
`python3 tools/verify_qt_binaries.py "Frame Timing Studio.app" <unpacked wheels>` compares the shipped Qt, PySide6
and Shiboken binaries with the wheels section by section.

## Replacing libraries in the application

Each release folder has `REPLACING_LIBRARIES.txt`, for use with the matching application build.

## GPL version 2 programs

The extended-encoder FFmpeg and FFprobe programs are under the GNU GPL version 2 or later. The release manifest
identifies their matching source materials. If your copy was supplied with the GPLv2 section 3(b) offer, see
`WRITTEN_OFFER.md` for the request procedure. A copy delivered with its corresponding source uses the direct
delivery route under section 3(a). The Qt/PySide6/Shiboken and other LGPL materials follow their own license terms.

## Licenses of this repository

Each component and its source archive keeps its own license; the texts are in `releases/*/*/licenses/` and
`build/third_party/*/LICENSES/`. The scripts and manifests in `build/` are under the MIT License (`build/LICENSE`).
