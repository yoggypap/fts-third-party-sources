#!/usr/bin/env python3
"""Check that the Qt / PySide6 / Shiboken binaries of a Frame Timing Studio application are the official wheels.

    python3 tools/verify_qt_binaries.py "Frame Timing Studio.app" UNPACKED_WHEELS_DIR

UNPACKED_WHEELS_DIR holds the PyPI wheels PySide6_Essentials and shiboken6 (same version) unzipped into one folder.
For every Mach-O under Contents/Frameworks/PySide6 and Contents/Frameworks/shiboken6 the arm64 slice of the shipped
file and of the wheel file are compared section by section (code, constants, data). Install names, run paths and the
code signature are expected to differ (PyInstaller rewrites them so that the libraries find each other in the
bundle) and are only listed. Exit status 0 when every section of every file is identical. Uses only the Python
standard library and the macOS `lipo` tool.
"""
from __future__ import annotations

import hashlib
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

LC_SEGMENT_64 = 0x19
PATH_COMMANDS = {0xC: "load", 0xD: "id", 0x8000001C: "rpath", 0x8000001F: "reexport", 0x80000018: "weak"}
ZEROFILL = {0x1, 0xC, 0x12}
MAGIC = (b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbe")


def sections(data: bytes) -> tuple[dict[str, str], set[tuple[str, str]]]:
    magic, _cpu, _sub, _type, ncmds, _size, _flags, _ = struct.unpack_from("<IiiIIIII", data, 0)
    if magic != 0xFEEDFACF:
        raise ValueError("not a thin 64-bit Mach-O")
    offset, found, paths = 32, {}, set()
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from("<II", data, offset)
        if cmd == LC_SEGMENT_64:
            count = struct.unpack_from("<I", data, offset + 64)[0]
            entry = offset + 72
            for _ in range(count):
                name = data[entry:entry + 16].rstrip(b"\0").decode()
                segment = data[entry + 16:entry + 32].rstrip(b"\0").decode()
                _addr, size, file_offset = struct.unpack_from("<QQI", data, entry + 32)
                if struct.unpack_from("<I", data, entry + 64)[0] & 0xFF not in ZEROFILL:
                    found[f"{segment},{name}"] = hashlib.sha256(data[file_offset:file_offset + size]).hexdigest()
                entry += 80
        elif cmd in PATH_COMMANDS:
            start = struct.unpack_from("<I", data, offset + 8)[0]
            paths.add((PATH_COMMANDS[cmd], data[offset + start:offset + cmdsize].split(b"\0")[0].decode()))
        offset += cmdsize
    return found, paths


def arm64(path: Path, scratch: Path) -> bytes:
    archs = subprocess.run(["lipo", "-archs", str(path)], capture_output=True, text=True, check=True).stdout.split()
    if archs == ["arm64"]:
        return path.read_bytes()
    out = scratch / "slice"
    subprocess.run(["lipo", str(path), "-thin", "arm64", "-output", str(out)], check=True)
    return out.read_bytes()


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__, file=sys.stderr)
        return 2
    frameworks = Path(sys.argv[1]) / "Contents" / "Frameworks"
    wheels = Path(sys.argv[2])
    failures = 0
    checked = 0
    with tempfile.TemporaryDirectory() as temp:
        scratch = Path(temp)
        for top in ("PySide6", "shiboken6"):
            for path in sorted((frameworks / top).rglob("*")):
                if path.is_symlink() or not path.is_file() or path.read_bytes()[:4] not in MAGIC:
                    continue
                relative = path.relative_to(frameworks)
                original = wheels / relative
                if not original.is_file():
                    print(f"NOT IN WHEELS  {relative}")
                    failures += 1
                    continue
                shipped_sections, shipped_paths = sections(arm64(path, scratch))
                wheel_sections, wheel_paths = sections(arm64(original, scratch))
                differing = sorted(k for k in shipped_sections.keys() | wheel_sections.keys()
                                   if shipped_sections.get(k) != wheel_sections.get(k))
                checked += 1
                if differing:
                    failures += 1
                    print(f"DIFFERENT      {relative}: {', '.join(differing)}")
                else:
                    changed = len(shipped_paths ^ wheel_paths)
                    print(f"identical      {relative} ({len(shipped_sections)} sections; "
                          f"{changed} install-name / run-path entries rewritten)")
    print(f"{checked} files checked, {failures} with differences")
    return 1 if failures or not checked else 0


if __name__ == "__main__":
    raise SystemExit(main())
