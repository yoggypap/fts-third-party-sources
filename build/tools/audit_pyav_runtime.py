#!/usr/bin/env python3
"""Audit PyAV extension linkage and the FFmpeg libraries it loads on macOS."""

from __future__ import annotations

import argparse
import ctypes
import json
import platform
import subprocess
import sys
import sysconfig
from pathlib import Path
from typing import Any


REQUIRED_LIBRARIES = {
    "libavcodec",
    "libavdevice",
    "libavfilter",
    "libavformat",
    "libavutil",
    "libswresample",
    "libswscale",
}
FORBIDDEN_NAMES = ("libx264", "libx265")
FORBIDDEN_FLAGS = (
    "--enable-gpl",
    "--enable-nonfree",
    "--enable-version3",
    "--enable-libx264",
    "--enable-libx265",
)
REQUIRED_FORMAT_CAPABILITIES = {
    "avi": (True, True),
    "matroska": (True, True),
    "mov": (True, True),
    "mp4": (False, True),
}


def _run(*args: str) -> str:
    return subprocess.check_output(args, text=True)


def _dependencies(binary: Path) -> list[str]:
    return [
        line.strip().split(" (compatibility", 1)[0]
        for line in _run("/usr/bin/otool", "-L", str(binary)).splitlines()[1:]
    ]


def _macho_arch(binary: Path) -> list[str]:
    return _run("/usr/bin/lipo", "-archs", str(binary)).split()


def audit(site_packages: Path, expected_version: str, expected_ffmpeg: str) -> dict[str, Any]:
    if platform.system() != "Darwin":
        raise RuntimeError("PyAV release linkage audit requires macOS otool/lipo")
    site_packages = site_packages.resolve()
    package = site_packages / "av"
    if not package.is_dir():
        raise RuntimeError(f"PyAV package directory is missing: {package}")
    import av

    if av.__version__ != expected_version:
        raise RuntimeError(f"PyAV version {av.__version__} != expected {expected_version}")
    format_capabilities: dict[str, dict[str, bool]] = {}
    for name, (requires_input, requires_output) in REQUIRED_FORMAT_CAPABILITIES.items():
        if name not in av.formats_available:
            raise RuntimeError(f"required PyAV container format is missing: {name}")
        item = av.format.ContainerFormat(name)
        actual = {"input": bool(item.is_input), "output": bool(item.is_output)}
        format_capabilities[name] = actual
        if (requires_input and not actual["input"]) or (requires_output and not actual["output"]):
            raise RuntimeError(f"PyAV container {name} has wrong capabilities: {actual}")
    dylib_dir = package / "__dot__dylibs"
    dylibs = sorted(path for path in dylib_dir.glob("*.dylib") if path.is_file())
    library_bases = {path.name.split(".", 1)[0] for path in dylibs}
    missing = REQUIRED_LIBRARIES - library_bases
    if missing:
        raise RuntimeError(f"missing project-owned PyAV FFmpeg libraries: {sorted(missing)}")

    extensions = sorted(package.rglob("*.so"))
    if not extensions:
        raise RuntimeError("no PyAV extension modules were found")
    binaries = [*extensions, *dylibs]
    native_report: list[dict[str, Any]] = []
    external_dependencies: list[dict[str, str]] = []
    unresolved_rpaths: list[dict[str, str]] = []
    linked_forbidden: list[dict[str, str]] = []
    for binary in binaries:
        architectures = _macho_arch(binary)
        if architectures != ["arm64"]:
            raise RuntimeError(f"unexpected architecture for {binary}: {architectures}")
        dependencies = _dependencies(binary)
        for dependency in dependencies:
            if any(name in dependency.lower() for name in FORBIDDEN_NAMES):
                linked_forbidden.append({"binary": binary.name, "dependency": dependency})
            if dependency.startswith("@rpath/"):
                library_name = Path(dependency.removeprefix("@rpath/")).name
                if not (dylib_dir / library_name).is_file():
                    unresolved_rpaths.append({"binary": binary.name, "dependency": dependency})
            elif dependency.startswith("/") and not dependency.startswith(("/System/", "/usr/lib/")):
                external_dependencies.append({"binary": binary.name, "dependency": dependency})
            elif dependency.startswith(("@loader_path/", "@executable_path/")):
                resolved = (binary.parent / dependency.split("/", 1)[1]).resolve()
                if not resolved.is_file():
                    unresolved_rpaths.append({"binary": binary.name, "dependency": dependency})
            elif not dependency.startswith(("/System/", "/usr/lib/")):
                external_dependencies.append({"binary": binary.name, "dependency": dependency})
        native_report.append(
            {
                "path": str(binary.relative_to(site_packages)),
                "architecture": architectures,
                "dependencies": dependencies,
            }
        )
    if external_dependencies or unresolved_rpaths or linked_forbidden:
        raise RuntimeError(
            "PyAV native dependency audit failed: "
            f"external={external_dependencies}, unresolved={unresolved_rpaths}, "
            f"forbidden={linked_forbidden}"
        )

    avcodec_path = next(path for path in dylibs if path.name.startswith("libavcodec."))
    avcodec = ctypes.CDLL(str(avcodec_path))
    avcodec.avcodec_configuration.restype = ctypes.c_char_p
    configuration = avcodec.avcodec_configuration().decode("utf-8", errors="replace")
    avutil_path = next(path for path in dylibs if path.name.startswith("libavutil."))
    avutil = ctypes.CDLL(str(avutil_path))
    avutil.av_version_info.restype = ctypes.c_char_p
    ffmpeg_version = avutil.av_version_info().decode("ascii", errors="replace")
    forbidden_flags = [flag for flag in FORBIDDEN_FLAGS if flag in configuration]
    forbidden_codecs = sorted(codec for codec in av.codecs_available if codec in FORBIDDEN_NAMES)
    file_presence = sorted(
        str(path.relative_to(package))
        for path in package.rglob("*")
        if path.is_file() and any(name in path.name.lower() for name in FORBIDDEN_NAMES)
    )
    if ffmpeg_version != expected_ffmpeg:
        raise RuntimeError(f"PyAV FFmpeg version {ffmpeg_version} != expected {expected_ffmpeg}")
    if forbidden_flags or forbidden_codecs or file_presence:
        raise RuntimeError(
            "PyAV contains a forbidden codec build: "
            f"flags={forbidden_flags}, codec_registry={forbidden_codecs}, files={file_presence}"
        )
    return {
        "status": "passed",
        "pyav_version": av.__version__,
        "ffmpeg_version": ffmpeg_version,
        "ffmpeg_configuration": configuration,
        "license_mode": "LGPL-2.1-or-later FFmpeg shared libraries; separate from FFmpeg CLI",
        "architecture": "arm64",
        "library_versions": {name: list(value) for name, value in av.library_versions.items()},
        "extension_module_count": len(extensions),
        "shared_library_count": len(dylibs),
        "required_format_capabilities": format_capabilities,
        "libx264_libx265_file_presence": file_presence,
        "libx264_libx265_linked_dependencies": linked_forbidden,
        "forbidden_configuration_flags": forbidden_flags,
        "forbidden_codec_registry_entries": forbidden_codecs,
        "external_dependencies": external_dependencies,
        "unresolved_rpaths": unresolved_rpaths,
        "native_binaries": native_report,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site-packages", type=Path, default=Path(sysconfig.get_paths()["purelib"]))
    parser.add_argument("--expected-version", default="18.1.0")
    parser.add_argument("--expected-ffmpeg", default="9.0.2")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = audit(args.site_packages, args.expected_version, args.expected_ffmpeg)
    except Exception as error:
        print(f"PyAV runtime audit failed: {error}", file=sys.stderr)
        return 2
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "native_binaries"}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
