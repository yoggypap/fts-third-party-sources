# Rebuilding the LGPL components of Frame Timing Studio 1.0.0 build 10 (Windows x64)

These steps rebuild, from the archives in the kit, the FFmpeg programs and libraries and PyAV with the same
configuration as the Windows release. They need no Frame Timing Studio license and no part of the closed application;
the scripts and manifests they use are in the `build\` folder next to this file.

## Tools used for build 10

| Tool | Version |
| --- | --- |
| Windows | Windows Server 2025 (10.0.26100), x64 (the only system these steps were run on) |
| Microsoft Visual C++ | MSVC 14.52.37025 (Visual Studio 18, developer prompt `VSCMD_VER` 18.12.1), x64 |
| Windows SDK | 10.0.26100.0 |
| MSYS2 | `make`, `nasm`, `pkgconf`, `diffutils` (installed with `pacman -S --needed make nasm pkgconf diffutils`) |
| CMake, Ninja | 4.5.0, 1.13.2 (libvpl and zlib) |
| Python | 3.12.10 x64 (python.org build), with Cython 3.1.0, setuptools 84.0.0, wheel and pip (PyAV) |

The recorded configure command, `ffmpeg -buildconf` output and audit reports of build 10 are in the release folder
under `compliance\ffmpeg\` (CLI) and `compliance\pyav-ffmpeg\` (DLLs for PyAV). A rebuild must reproduce the same
configure arguments; `-buildconf` then matches the manifest exactly.

## 1. Prepare

1. Open an "x64 Native Tools Command Prompt" of Visual Studio (so `cl.exe` is on `PATH`).
2. Install MSYS2 to `C:\msys64` (or pass `--msys2-root`) and the four MSYS2 packages above.
3. Copy the contents of the repository's top-level `build\` folder into a working folder; it already has the layout the
   scripts expect:
   `tools\build_ffmpeg_windows.py`, `tools\build_pyav_windows.py`, `tools\fetch_pyav_source.py` (checks and unpacks
   the PyAV archive; `build_pyav_windows.py` always runs it), `src\trdrop\packaging_windows.py` (the PE reader that
   both build scripts import for their audit; required), `src\trdrop\export\ffmpeg_backend.py` with
   `tools\kit_inspect.py` (stand-alone check used by the audit of the FFmpeg programs; written for this kit in place of
   the application's own check), `third_party\ffmpeg\manifest.windows-x64.json`,
   `pyav-profile.windows-x64.json`, `windows-deps.json`, `third_party\pyav\manifest.json`.
4. Put the archives listed in `SHA256SUMS` of this folder where the scripts look for them; otherwise they download the same pinned URLs.
   Every archive is checked against its SHA-256 before use and a mismatch stops the build. The scripts expect these
   names (relative to the working folder):

   | Archive | Name the script expects |
   | --- | --- |
   | `ffmpeg-9.0.2.tar.xz` | `third_party\ffmpeg\.cache\windows\ffmpeg-9.0.2.tar.xz` |
   | `libvpl-2.15.0.tar.gz` | `third_party\ffmpeg\.cache\windows\libvpl.tar.gz` |
   | `nv-codec-headers-n12.1.14.0.tar.gz` | `third_party\ffmpeg\.cache\windows\nv-codec-headers.tar.gz` |
   | `AMF-headers-v1.5.3.tar.gz` | `third_party\ffmpeg\.cache\windows\amf-headers.tar.gz` |
   | `zlib-1.3.1.tar.gz` | `third_party\ffmpeg\.cache\windows\zlib.tar.gz` |
   | `av-18.1.0.tar.gz` | `third_party\pyav\.cache\av-18.1.0.tar.gz` |

## 2. FFmpeg programs (LGPL, static, `/MT`)

```
python tools\build_ffmpeg_windows.py --profile cli
```

Output: `third_party\ffmpeg\build\windows-x64\bin\ffmpeg.exe` and `ffprobe.exe`, with build records in
`third_party\ffmpeg\build-info\windows-x64\`. Build 10 shipped `ffmpeg.exe` with SHA-256
`8deb9ceef6125221cc52d96405918751a2826fe9d8c75ef6b22749259a51b886` and `ffprobe.exe` with SHA-256
`5f22137d6fae220b32d4f760598f375832a489c121524c1501471011fd28b8ab`. A byte-for-byte equal rebuild has not been
demonstrated on Windows yet; the configure arguments and the audit must match.

## 3. FFmpeg libraries for PyAV (LGPL, shared DLLs, dynamic CRT)

```
python tools\build_ffmpeg_windows.py --profile pyav
```

Output: `third_party\ffmpeg\build\windows-x64-pyav\prefix` with `avcodec-63.dll`, `avdevice-63.dll`, `avfilter-12.dll`,
`avformat-63.dll`, `avutil-61.dll`, `swresample-7.dll`, `swscale-10.dll`, their import libraries and headers.

## 4. PyAV 18.1.0 from source

In a Python 3.12 x64 environment with Cython, setuptools, wheel and pip:

```
python tools\build_pyav_windows.py
```

It builds the PyAV wheel with MSVC against the DLLs of step 3, installs it, copies the FFmpeg DLLs next to
`av\_core.pyd` and audits that every PyAV extension links only those DLLs. The PyPI binary wheel of PyAV is never used.

## 5. Qt, PySide6 and Shiboken

Build 10 uses the official PyPI wheels `pyside6_essentials-6.11.0-cp310-abi3-win_amd64.whl` and
`shiboken6-6.11.0-cp310-abi3-win_amd64.whl` unchanged (SHA-256 in `MANIFEST.json`). Their source is the Qt 6.11.0
`qtbase` and `qtimageformats` archives and the `pyside-setup` 6.11.0 archive in `assets\`. Build them with the
upstream instructions of those archives (Qt: CMake configure with MSVC; Qt for Python: `setup.py` / `build_scripts`
of `pyside-setup`). Keep the Qt version, the MSVC x64 ABI and the Qt build options of the wheels so that the result
can replace the shipped DLLs.
