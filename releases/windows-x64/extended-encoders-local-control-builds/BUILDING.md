# Rebuilding the extended-encoder FFmpeg programs (Windows x64)

These steps rebuild `ffmpeg.exe` and `ffprobe.exe` (FFmpeg 9.0.2 with x264, x265 and SVT-AV1, GPL) from the archives of
this folder. They need no Frame Timing Studio license and no part of the closed application: the scripts and manifests
are in `build/` of this repository.

## Tools used for the recorded programs

| Tool | Version |
| --- | --- |
| Windows | Windows 11 (10.0.26300), x64 (the only system these steps were run on) |
| Microsoft Visual C++ | Visual Studio Build Tools 2022 17.14.7, toolset 14.44.35207, `cl` 19.44.35211, x64 |
| Windows SDK | 10.0.26100.0 |
| MSYS2 | `msys2-base-x86_64-20260927`; `make` 4.4.1-3, `nasm` 3.02-1, `pkgconf` 3.0.11-1, `diffutils` 3.12-1, `bash` 5.3.020-1 (MSYS2 runtime 3.6.10-5) |
| CMake, Ninja | 3.31.6 (Visual Studio's), 1.12.1 (for x265 and SVT-AV1) |
| Python | 3.12.10 x64 (python.org build); the script uses only the standard library |

The build uses the pinned archives only; every one is checked against its SHA-256 before use.

## Steps

1. Download the archives of `SHA256SUMS` (see `README.md`) and check them.
2. Copy `build/` of this repository to a folder of your own. It has the layout the scripts expect.
3. Put the archives into the cache folders of that copy:

   | Archive | Name the script expects |
   | --- | --- |
   | `ffmpeg-9.0.2.tar.xz` | `third_party\ffmpeg\.cache\windows\ffmpeg-9.0.2.tar.xz` |
   | `x264-b35605ace3ddf7c1a5d67a2eb553f034aef41d55-windows-crlf.tar.gz` | `third_party\ffmpeg-gpl\.cache\x264-b35605ace3ddf7c1a5d67a2eb553f034aef41d55.tar.gz` (renamed) |
   | `x265_4.3.tar.gz` | `third_party\ffmpeg-gpl\.cache\x265_4.3.tar.gz` |
   | `SVT-AV1-v4.3.0.tar.bz2` | `third_party\ffmpeg-gpl\.cache\SVT-AV1-v4.3.0.tar.bz2` |

   If the x264 archive is absent the script makes one itself with `git archive` from the pinned revision; with Git's
   line-ending conversion off that gives the macOS archive (LF), not the one the recorded programs were built from.
4. Open an "x64 Native Tools" prompt of Visual Studio (so `cl.exe` is on `PATH`) and run, from the copy of `build\`:

   ```
   python -I tools\build_ffmpeg_gpl_windows.py --msys2-root <path to msys64>
   ```

   The script builds x264, x265 (8-bit main library linked with a 10-bit library) and SVT-AV1 as static libraries with
   the static CRT in a private prefix, configures and builds FFmpeg with `third_party\ffmpeg-gpl\manifest.windows-x64.json`,
   checks the license texts, the absence of build-machine paths and that the programs import Windows system DLLs only,
   and writes `third_party\ffmpeg-gpl\build\windows-x64\bin\ffmpeg.exe`, `ffprobe.exe` and
   `third_party\ffmpeg-gpl\build-info\windows-x64\` (configure command, audit report). It took about 10 minutes on a
   16-thread computer.

## Result of the rebuild check (2026-12-07)

The steps above were run on the computer that built the recorded programs, in a fresh clone of this repository (no
Frame Timing Studio files, system Python run with `python -I`, archives copied from the existing local caches so that nothing was downloaded), with
the same tools.

* The configure command and the `-buildconf` output are identical to `build-records/`; the audit passed with
  `libx264`, `libx265` and `libsvtav1`.
* **The programs are not byte-identical**, but nearly: both files have the same size as the recorded ones and differ
  in 11 bytes each: the link time stamp in the PE header and the PDB identifier (GUID and time stamp) of the debug
  directory, which MSVC's linker writes anew on every link. Rebuild SHA-256: `ffmpeg.exe`
  `9ad4a646dd35de6ba9c97171aa49025d251116e2ca3818a407a6ae5fa54a0dc1`, `ffprobe.exe`
  `38994cdc3245f267cf5b60ad4cf6aeff35eb3018d6a71c5acfdb14d2b678362c`.
* The rebuild was made on the same computer with the same tools. The recorded toolchain differs from the one the
  Windows CI runner uses for the LGPL build 10 (MSVC 14.52); a different toolchain gives a different binary.
