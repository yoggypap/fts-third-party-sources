# Rebuild check of this kit on Windows (2026-12-07)

Run in a fresh clone of this repository (no Frame Timing Studio files; scripts run with a system Python 3.12.10 and
`python -I`; archives copied from local caches, nothing downloaded), on one Windows 11 x64 computer with Visual Studio
Build Tools 2022 17.14.7 (MSVC 14.44.35207). This is a different toolchain from the CI runner (MSVC 14.52.37025) that
built the internal candidate build 10, so equal bytes are not expected for the LGPL profiles.

| Step | Result |
| --- | --- |
| Extended encoders (`tools/build_ffmpeg_gpl_windows.py`) | Built, audit passed (`libx264`, `libx265`, `libsvtav1`). Same size as the recorded programs, 11 bytes different each (link time stamp and PDB identifier). See `extended-encoders-local-control-builds/BUILDING.md`. |
| FFmpeg LGPL programs (`build_ffmpeg_windows.py --profile cli`) | Built, audit passed. `ffmpeg.exe` `00659b2cfc3be86e91a04c275e20d409b1d3b298b0a9b6a6ca21c4e18154dc92`, `ffprobe.exe` `6074b028e4d8c1807bc3dd2d9cec7412ceac18be78cf57bf7ea8b86b2f028c1b`; build 10 (CI toolchain) has `8deb9cee...b886` and `5f22137d...28b8ab`: different toolchain, not compared further. |
| FFmpeg LGPL DLLs for PyAV (`--profile pyav`) | Built, audit passed (7 DLLs). |
| PyAV 18.1.0 (`build_pyav_windows.py`, in a throw-away virtual environment) | Wheel built and installed, linkage audit passed; a small FFV1 encode and decode through the rebuilt PyAV worked. |
| Modified-DLL replacement (`REPLACING_LGPL_DLLS.md`) | A copy of a Windows control build of the application was started with the seven rebuilt FFmpeg DLLs in `_internal\av\`. The program loaded `avcodec-63.dll`, `avformat-63.dll`, `avutil-61.dll` and `swscale-10.dll` from the copy (different SHA-256 from the shipped ones) and showed its first window. Decoding inside the application was not exercised. |

Limit for the LGPL profiles on a computer whose Visual Studio has no English language pack: `cl.exe` prints a
localized banner and FFmpeg's `configure` then does not recognize it as MSVC. The check used a verification copy of
`build_ffmpeg_windows.py` with the compiler-banner shim that `build_ffmpeg_gpl_windows.py` already contains; the file in
this kit is unchanged. On an English installation (as on the CI runner) no shim is needed.
