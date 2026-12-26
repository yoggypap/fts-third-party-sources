# Frame Timing Studio 1.0.1 build 18, macOS arm64: third-party sources

Released. Published as an update on 2026-12-23.

The third-party programs and libraries of this release are those of [build 9](../frame-timing-studio-1.0.0-build9/):
FFmpeg 9.0.2 LGPL programs; FFmpeg 9.0.2 LGPL shared libraries with PyAV 18.1.0; FFmpeg 9.0.2 GPL programs with x264
(b35605a), x265 4.3 and SVT-AV1 4.3.0; Qt 6.11.0, PySide6 6.11.0, Shiboken6 6.11.0. Their source archives are the files
of the GitHub release [macos-arm64-1.0.0](https://github.com/yoggypap/fts-third-party-sources/releases/tag/macos-arm64-1.0.0).

| Path | Contents |
| --- | --- |
| `MANIFEST.json` | Shipped SHA-256, source archives with download addresses, scripts. |
| `SHA256SUMS` | The source archives of this release. |
| `build-records/` | Configure commands, `-buildconf`, component lists and audit reports of the shipped FFmpeg builds and PyAV. |
| `licenses/`, `THIRD_PARTY_NOTICES.txt` | License texts and notices as shipped with this release. |
| `REPLACING_LIBRARIES.txt` | How to put modified Qt, PySide6, Shiboken or FFmpeg libraries into your copy. |
| `qt-pyside6/` | Origin of the official Qt for Python wheels. |

How to rebuild: see "Building (macOS)" in the [kit README](../../../README.md). Not verified for this release: a new
byte-for-byte control build of FFmpeg and a library replacement in the signed application.

## Getting the source archives

```sh
cd releases/macos-arm64/frame-timing-studio-1.0.1-build18
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-extended-encoders-control/SVT-AV1-v4.3.0.tar.bz2
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/av-18.1.0.tar.gz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/ffmpeg-9.0.2.tar.xz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/pyside-setup-everywhere-src-6.11.0.tar.xz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/qtbase-everywhere-src-6.11.0.tar.xz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/qtimageformats-everywhere-src-6.11.0.tar.xz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/macos-arm64-1.0.0/x264-b35605ace3ddf7c1a5d67a2eb553f034aef41d55.tar.gz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-extended-encoders-control/x265_4.3.tar.gz
shasum -a 256 -c SHA256SUMS
```
