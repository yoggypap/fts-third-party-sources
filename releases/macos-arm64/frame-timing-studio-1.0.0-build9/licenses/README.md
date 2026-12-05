# Third-party license texts for Frame Timing Studio for macOS

Use these files with [THIRD_PARTY_NOTICES.txt](../THIRD_PARTY_NOTICES.txt). The tree contains verbatim upstream texts and pointers for the reviewed build. Release-specific source delivery, replacement or relinking instructions and later Windows materials are tracked in the project's release checklist.

| Directory | Material |
| --- | --- |
| GNU/ | GPLv2 and GPLv3, LGPLv2.1 and LGPLv3 in full. |
| TRDrop/ and FjallaOne/ | Upstream MIT and SIL OFL 1.1 with copyright. |
| FFmpeg-9.0.2/ | Upstream project licensing and notice for the LGPL configurations. |
| FFmpeg-extended-9.0.2/ | FFmpeg, x264, x265, SVT-AV1 and patent grant texts, version-matched to the extended build. |
| Qt-6.11.0/ | License and copyright material from exact-tag Qt Base, Qt Image Formats and Qt for Python source distributions. The upstream attribution index lists components that can enter the selected modules and plugins. Applicability is determined by the platform build and per-component evidence. |
| Python-3.12.14/ | CPython notices and the matching standalone build's relevant embedded-library terms. |
| av-18.1.0/, numpy-2.5.3/, PyYAML-6.0.3/, pyinstaller-6.22.2/ | Wheel and build environment notices, including the PyInstaller exception and Apache-2.0 for the runtime hooks. NumPy notices can cover other platforms or build configurations. |
| LibYAML-0.2.5/, sparkle/ | LibYAML and complete Sparkle attributions. |
| rust/ and Rust-std-1.99.1/ | Third-party crate inventory, individual text/copyright files and matching Rust standard library attributions. The crate inventory includes target-conditional and build-time dependencies. |

Qt archive identifiers and SHA-256:

- Qt Base 6.11.0. SHA-256 231ad85979864d914dc9568a1b71c91d6cf20d7b2021d059103bf0eb51cb755e. [Qt Base source](https://download.qt.io/archive/qt/6.11/6.11.0/submodules/qtbase-everywhere-src-6.11.0.tar.xz)
- Qt Image Formats 6.11.0. SHA-256 d3adb02ac5e2fe24068dbdaee0d7cc68cc3fa8553291c1bfce77c9fe8e940cc8. [Qt Image Formats source](https://download.qt.io/archive/qt/6.11/6.11.0/submodules/qtimageformats-everywhere-src-6.11.0.tar.xz)
- Qt for Python 6.11.0. SHA-256 48d5c44d7c3ed861055d5491486e6a220ef5006573cae01a5fae3fb69d786336. [PySide/Shiboken source](https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.11.0-src/pyside-setup-everywhere-src-6.11.0.tar.xz)

The SHA-256 values identify the archives inspected. The source releases are inputs to the matching-source assessment. Confirm the exact build inputs and any vendor or FTS changes for each shipped wheel before using these archives for source delivery.
