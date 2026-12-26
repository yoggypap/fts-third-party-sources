# Frame Timing Studio 1.0.0 build 16, Windows x64: third-party sources

Released. Folder added 2026-12-27.

Build 16 was built from the same third-party sources, pinned configurations and build scripts as
[build 17](../frame-timing-studio-1.0.1-build17/); the two releases contain the same list of files and differ in
application files only. Use that folder's license texts, notices, build records and replacement instructions. The
binaries of build 16 were not measured again when this folder was added.

## Getting the source archives

```sh
cd releases/windows-x64/frame-timing-studio-1.0.0-build16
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
