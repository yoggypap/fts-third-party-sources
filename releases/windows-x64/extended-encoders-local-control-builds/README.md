# Frame Timing Studio, Windows x64: extended-encoder FFmpeg programs (x264, x265, SVT-AV1)

This folder holds the source materials for the two GPL programs `ffmpeg.exe` and `ffprobe.exe` (FFmpeg 9.0.2 built
with x264, x265 and SVT-AV1) that the **local Windows x64 control builds 4 to 8** of Frame Timing Studio 1.0.0 carry in
`_internal\Resources\ffmpeg-gpl\bin\`.

**Status: this is not an official release.** The control builds are local checkpoints of the Windows port. The
internal candidate [build 10](../frame-timing-studio-1.0.0-build10/) was built without these programs. The
programs are the same, byte for byte, in all five control builds (SHA-256 below). A future Windows release that
ships them gets its own folder; this one then stays as the record of these programs.

The application starts these programs only as separate child processes (command-line arguments, raw frames on a
pipe). It does not link them.

| Program | SHA-256 |
| --- | --- |
| `ffmpeg.exe` (26,043,904 bytes) | `4b7c04343c819afd53ec9505ab0c2b803df3eb3ad150abe5b3521bcf88582f16` |
| `ffprobe.exe` (25,811,456 bytes) | `9eabcac9950e766419d24b17a0f7218d02715d677e33fa15a0440d5e16295067` |

| File | Content |
| --- | --- |
| `MANIFEST.json` | Programs, toolchain, source archives with SHA-256, scripts with SHA-256, limits. |
| `SHA256SUMS` | The four source archives of this folder. They are files of the GitHub release [windows-x64-extended-encoders-control](https://github.com/yoggypap/fts-third-party-sources/releases/tag/windows-x64-extended-encoders-control). |
| `BUILDING.md` | How to rebuild the programs from the kit, and the result of the rebuild check. |
| `build-records/` | Configure command, `-buildconf`, `-version`, component lists, audit reports, SHA-256 of the programs and archives, as recorded for the programs. |
| `licenses/FFmpeg-extended-9.0.2/` | GPL v2, LGPL v2.1, FFmpeg, x264, x265 and SVT-AV1 license texts and the SVT-AV1 patent grant. |
| `../../../build/` | The build scripts and manifests (MIT, `build/LICENSE`): `tools/build_ffmpeg_gpl_windows.py`, `third_party/ffmpeg-gpl/manifest.windows-x64.json`. |

## The x264 archive of the Windows build

The x264 source of the Windows programs is `git archive` of revision `b35605ace3ddf7c1a5d67a2eb553f034aef41d55`,
made on a Windows computer with Git's automatic line-ending conversion enabled. 270 text files in it have CRLF line
endings. It is published here under the name `x264-b35605ace3ddf7c1a5d67a2eb553f034aef41d55-windows-crlf.tar.gz`
(SHA-256 `65187fb65312f1108771d96d82451c75c88f8687275aeb4b38e320919c386fbc`). The macOS release uses the archive of the
same revision with LF endings (`x264-b35605ace3ddf7c1a5d67a2eb553f034aef41d55.tar.gz`, SHA-256 `4f1c35d1...`); both
contain the same files, modes and times, and differ only in those line endings.

## Getting the source archives

```sh
cd releases/windows-x64/extended-encoders-local-control-builds
base=https://github.com/yoggypap/fts-third-party-sources/releases/download/windows-x64-extended-encoders-control
awk '{print $2}' SHA256SUMS | while read -r name; do curl -fLO "$base/$name"; done
shasum -a 256 -c SHA256SUMS
```

## Not here

The programs themselves, any Frame Timing Studio code, the native module, protection material, keys or license data.
