# Frame Timing Studio 1.0.3 build 24, Windows x64: third-party sources

Released. Published as an update on 2026-12-31. Every third-party binary is byte for byte the same as in build 19. The application folder is not code-signed.

Components: FFmpeg 9.0.2 LGPL programs and shared libraries with libvpl 2.15.0, nv-codec-headers n12.1.14.0, AMF
headers 1.5.3 and zlib 1.3.1; PyAV 18.1.0; FFmpeg 9.0.2 GPL programs with x264 (b35605a), x265 4.3 and SVT-AV1 4.3.0;
Qt 6.11.0, PySide6 6.11.0, Shiboken6 6.11.0; Mesa 11.2.2 / LLVM 3.6.2 (`opengl32sw.dll`).

The source archives are files of the GitHub releases
[windows-x64-1.0.0-build10](https://github.com/yoggypap/fts-third-party-sources/releases/tag/windows-x64-1.0.0-build10) and
[windows-x64-extended-encoders-control](https://github.com/yoggypap/fts-third-party-sources/releases/tag/windows-x64-extended-encoders-control). The same archives are also inside
the application folder, under `compliance\`.

| Path | Contents |
| --- | --- |
| `MANIFEST.json` | Shipped SHA-256, source archives with download addresses, scripts. |
| `SHA256SUMS` | The source archives of this release. |
| `build-records/` | Configure commands, audit reports, component lists and checksums from this release. |
| `licenses/`, `THIRD_PARTY_NOTICES.txt` | License texts and notices as shipped with this release. |
| `REPLACING_LIBRARIES.txt` | How to put modified Qt, PySide6, Shiboken or FFmpeg libraries into your copy. |

How to rebuild: [build 10 `BUILDING.md`](../frame-timing-studio-1.0.0-build10/BUILDING.md) (LGPL programs, libraries,
PyAV, Qt) and [extended encoders `BUILDING.md`](../extended-encoders-local-control-builds/BUILDING.md) (GPL programs).
Not verified for this release: a byte-for-byte rebuild and a DLL replacement.

## Getting the source archives

```sh
cd releases/windows-x64/frame-timing-studio-1.0.3-build24
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/AMF-headers-v1.5.3.tar.gz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-extended-encoders-control/SVT-AV1-v4.3.0.tar.bz2
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/av-18.1.0.tar.gz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/ffmpeg-9.0.2.tar.xz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/libvpl-2.15.0.tar.gz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/mesa-11.2.2.tar.xz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/nv-codec-headers-n12.1.14.0.tar.gz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/pyside-setup-everywhere-src-6.11.0.tar.xz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/qtbase-everywhere-src-6.11.0.tar.xz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/qtimageformats-everywhere-src-6.11.0.tar.xz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-extended-encoders-control/x264-b35605ace3ddf7c1a5d67a2eb553f034aef41d55-windows-crlf.tar.gz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-extended-encoders-control/x265_4.3.tar.gz
curl -fLO https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-1.0.0-build10/zlib-1.3.1.tar.gz
shasum -a 256 -c SHA256SUMS
```
