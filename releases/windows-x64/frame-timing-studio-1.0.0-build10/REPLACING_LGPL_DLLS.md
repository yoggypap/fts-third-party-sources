# Replacing the LGPL libraries in Frame Timing Studio 1.0.0 build 10 (Windows x64)

The short version ships with the application as `compliance\REPLACING_LIBRARIES.txt`. This page adds the build side.

## Where the files are

Inside the `Frame Timing Studio` folder, under `_internal`:

| Library | Files |
| --- | --- |
| Qt 6.11.0 | `PySide6\Qt6Core.dll`, `Qt6Gui.dll`, `Qt6Widgets.dll` |
| Qt plugins | `PySide6\plugins\platforms\qwindows.dll`, `qoffscreen.dll`; `PySide6\plugins\styles\qmodernwindowsstyle.dll`; `PySide6\plugins\imageformats\qjpeg.dll`, `qtiff.dll` |
| PySide6 6.11.0 | `PySide6\*.pyd`, `PySide6\pyside6.abi3.dll` |
| Shiboken6 6.11.0 | `shiboken6\shiboken6.abi3.dll` and the `shiboken6` module |
| FFmpeg 9.0.2 libraries used by PyAV | `av\avcodec-63.dll`, `avdevice-63.dll`, `avfilter-12.dll`, `avformat-63.dll`, `avutil-61.dll`, `swresample-7.dll`, `swscale-10.dll` |
| FFmpeg programs (separate executables) | `Resources\ffmpeg\bin\ffmpeg.exe`, `ffprobe.exe` |

`compliance\windows-pe-audit.json` of the release lists every PE file and the DLLs it imports.

## Build a compatible replacement

* FFmpeg libraries: follow `BUILDING.md` step 3, change the FFmpeg source as you like, and keep the file names, the
  exported functions that PyAV 18.1.0 uses, x64 and the dynamic Visual C++ runtime. The DLLs import the Visual C++
  runtime that sits next to them in `av\`.
* Qt and PySide6 / Shiboken: build Qt 6.11.0 (and, if needed, Qt for Python 6.11.0) with MSVC x64 from the archives
  of the kit, keeping the DLL names and binary interface of the 6.11.0 wheels.
* FFmpeg programs: follow `BUILDING.md` step 2. Before using `Resources\ffmpeg\bin\ffmpeg.exe`, Frame Timing Studio
  checks that it reports FFmpeg 9.0.2, the configure arguments and the components listed in
  `Resources\ffmpeg\manifest.json`, and that it has no GPL encoders, so that this configuration stays LGPL. A modified
  build with the same version, configure arguments and components passes that check. `ffprobe.exe` is used as it is.
  The programs can also be used, changed and redistributed on their own under their licenses.

## Put it into your copy

1. Close Frame Timing Studio. Copy the whole `Frame Timing Studio` folder to a folder you own and keep the original.
2. Replace the file in the copy. Keep its name.
3. Start `Frame Timing Studio.exe` in the copy. The release is not code-signed, so there is no signature to renew.
   Windows SmartScreen or security software may ask you to confirm the start, as for the original.
4. An update installs the original libraries again; repeat the replacement after an update.

This procedure has not yet been tried on a real Windows computer with a modified library. Use a copy until it
has.
