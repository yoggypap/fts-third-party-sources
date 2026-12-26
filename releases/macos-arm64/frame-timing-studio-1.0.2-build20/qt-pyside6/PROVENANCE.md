# Qt 6.11.0 and Qt for Python 6.11.0 in Frame Timing Studio 1.0.0 (Build 9), macOS arm64

## Shipped binaries

The application ships the official Qt for Python wheels from PyPI, unmodified:

| Wheel | Tag | License (wheel metadata) |
| --- | --- | --- |
| PySide6_Essentials 6.11.0 | cp310-abi3-macosx_13_0_universal2 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |
| shiboken6 6.11.0 | cp310-abi3-macosx_13_0_universal2 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only |

Frame Timing Studio uses them under the GNU LGPL version 3. PyInstaller (target architecture arm64) keeps only the
arm64 slice of each universal2 binary and the bundle is code-signed; no code is changed. Shipped modules: Qt Core,
Gui, Widgets and D-Bus, the PySide6 extensions QtCore, QtGui, QtWidgets and QtDBus, libpyside6 and libshiboken6, and
the plugins cocoa, offscreen (platforms), macstyle (styles), jpeg and tiff (imageformats).

| File in the application (arm64 slice) | SHA-256 |
| --- | --- |
| Contents/Frameworks/PySide6/Qt/lib/QtCore.framework/Versions/A/QtCore | ceb7f8438aad1fd0d6391f0f2c45c941d8209cb1c48e39aff05af41f455fb1c1 |
| Contents/Frameworks/shiboken6/libshiboken6.abi3.6.11.dylib | 6a486cf3b3a3b1f5e0dd0acc4535065ff9672ae343f9b48d9a893496e20f62e6 |

Wheel RECORD entries of the same files (universal2, before thinning):

    PySide6/Qt/lib/QtCore.framework/Versions/A/QtCore,sha256=VTBELOZrqbHzQuCaD8hUl4Q-_E5eWmNBP_O79wQuSzY,12595880
    shiboken6/libshiboken6.abi3.6.11.dylib,sha256=-hcxs7qXJUcKSL5hVPE6VCSlmQ7SC6Z6VtXIqYTbhQI,1012224

## Corresponding source

The Qt Company publishes the sources of these releases. Copies are in this kit (assets/):

| Archive | SHA-256 | Upstream |
| --- | --- | --- |
| qtbase-everywhere-src-6.11.0.tar.xz | 231ad85979864d914dc9568a1b71c91d6cf20d7b2021d059103bf0eb51cb755e | https://download.qt.io/archive/qt/6.11/6.11.0/submodules/ |
| qtimageformats-everywhere-src-6.11.0.tar.xz | d3adb02ac5e2fe24068dbdaee0d7cc68cc3fa8553291c1bfce77c9fe8e940cc8 | https://download.qt.io/archive/qt/6.11/6.11.0/submodules/ |
| pyside-setup-everywhere-src-6.11.0.tar.xz | 48d5c44d7c3ed861055d5491486e6a220ef5006573cae01a5fae3fb69d786336 | https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.11.0-src/ |

Frame Timing Studio applies no patches to Qt, PySide6 or Shiboken. Build instructions for the wheels are in
pyside-setup (README.pyside6.md, `python setup.py build --qtpaths=...`) and in the Qt documentation.

## Verification (2026-12-03)

* **Binaries are the unmodified official builds.** The two wheels were downloaded from PyPI and match the SHA-256
  pinned in the lock file (uv.lock) of the Frame Timing Studio build (`pyside6_essentials-6.11.0-cp310-abi3-macosx_13_0_universal2.whl`
  `85d6ca87ef35fa6565d385ede72ae48420dd3f63113929d10fc800f6b0360e01`, `shiboken6-6.11.0-cp310-abi3-macosx_13_0_universal2.whl`
  `d88e8a1eb705f2b9ad21db08a61ae1dc0c773e5cd86a069de0754c4cf1f9b43b`). For all 16 Mach-O files the application
  ships (4 Qt frameworks, 5 plugins, 4 PySide6 extension modules, libpyside6, Shiboken and libshiboken6), every
  section of the arm64 slice (code, constants, data) is byte-identical to the wheel's arm64 slice. The only
  differences are the install names and run-path entries that PyInstaller rewrites so that the libraries find each
  other inside the application bundle, and the code signature.
* **Versions agree.** QtCore reports `Qt 6.11.0 (arm64-little_endian-lp64 shared (dynamic) release build)`, the
  PySide6 and Shiboken wheels report 6.11.0 (`_config.py`, built 2026-03-18), and the archives are the 6.11.0
  release sources (`.tag`: qtbase `8ba7ea4b77a4b8f1948760221e264917ddc9e1c8`, qtimageformats
  `ade536558e868143d615512a6873daabb8e9195b`).
* **Every shipped component has its source in the archives:** QtCore, QtGui, QtWidgets, QtDBus and the cocoa,
  offscreen, macstyle and jpeg plugins (with the bundled libjpeg) in qtbase (`src/corelib`, `src/gui`, `src/widgets`,
  `src/dbus`, `src/plugins/...`, `src/3rdparty/libjpeg`); the tiff plugin with the bundled libtiff in qtimageformats;
  the PySide6 modules QtCore, QtGui, QtWidgets, QtDBus, libpyside6 and Shiboken in pyside-setup (`sources/pyside6`,
  `sources/shiboken6`).
* **Build instructions** are part of the same archives: `setup.py`, `build_scripts/`, `coin_build_instructions.py` and
  `coin/` in pyside-setup (the Qt Company's release build of the wheels), and `coin/` and the CMake files in qtbase.

The wheels were not rebuilt from source here: that would rebuild Qt itself, and the result would not be byte-identical
(Qt's own CI and signing). The corresponding source of the unmodified official binaries is the published release
source above; the Qt Company provides the same sources at the listed addresses.

## Replacing the libraries

See REPLACING_LIBRARIES.txt in the application's compliance folder and in this kit's release folder.
