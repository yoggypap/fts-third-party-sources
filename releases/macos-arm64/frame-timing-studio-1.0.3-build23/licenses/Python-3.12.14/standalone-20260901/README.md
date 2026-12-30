# CPython 3.12.14 on macOS arm64

The packaged dylib matches the upstream Python Build Standalone 20260901 installation artifact in Mach-O UUID (4C4C448F-5555-3144-A184-797157E826EE) and SHA-256 of its __TEXT,__text section (9763e479274bf96f445cd0b8dc07e38ea466b64a0e04eb705b762aadcf0abc33). Package re-signing and relocation can change the whole-file hash. The Python copyright terms are one directory up. The individual texts here come from the release-pinned build project. BUILD-DEPENDENCIES.tsv records the relevant pinned inputs and upstream license terms.

macOS dylib imports libedit, ncurses, panel and zlib from the operating system. The official Python installation archive also contains packaging tools and resources that are outside the audited FTS delivery. Only the app's delivered modules and data determine the final attributions.

[Upstream binary and source releases](https://github.com/astral-sh/python-build-standalone/releases/tag/20260901) · [Pinned dependency definitions](https://github.com/astral-sh/python-build-standalone/blob/20260901/pythonbuild/downloads.py)
