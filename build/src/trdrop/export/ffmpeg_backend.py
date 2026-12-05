"""Stand-in for the one check that tools/build_ffmpeg_windows.py imports under this module name.

The Windows release was built with the check of the Frame Timing Studio application, which is not part of this
source kit.  This file is written for the kit and contains no application code: it reuses tools/kit_inspect.py, which
asks the built program for its version, configuration and component lists and compares them with the pinned manifest.
It lets the unchanged build script finish its audit.  It does not affect how FFmpeg is configured or compiled.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools"))

from kit_inspect import Info, inspect_ffmpeg_binary as _inspect  # noqa: E402


def inspect_ffmpeg_binary(binary: Path | str, *, manifest: dict) -> Info:
    info = _inspect(binary, manifest=manifest)
    for kind in ("decoders", "muxers", "demuxers", "filters"):
        missing = sorted(set(manifest.get(f"required_{kind}", ())) - getattr(info, kind))
        if missing:
            raise RuntimeError(f"required {kind} missing: {missing}")
    return info
