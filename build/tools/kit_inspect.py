"""Independent check of a built FFmpeg / FFprobe for this source kit.

Replaces the inspection helpers of the Frame Timing Studio application that the original build scripts imported, so
that this kit runs on its own.  It only asks the built program for its version, configuration and component lists and
compares them with the pinned manifest; it does not use any Frame Timing Studio code.
"""
from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

_VERSION = re.compile(r"^ffmpeg version (?:n)?(\S+)", re.MULTILINE)
_LISTED = re.compile(r"^\s*[A-Z.]{6}\s+([A-Za-z0-9_.-]+)\s+", re.MULTILINE)
_FILTER = re.compile(r"^\s*[TSC.]{2,3}\s+([A-Za-z0-9_.-]+)\s+.+->", re.MULTILINE)
EXTENDED_ENCODERS = ("libx264", "libx265", "libsvtav1")
PATH_FLAGS = ("--extra-cflags", "--extra-ldflags", "--prefix", "--pkg-config")


def _run(binary: Path, flag: str) -> str:
    # The same output as the recorded ffmpeg-*.txt files of each release: banner included, stderr merged.
    result = subprocess.run([str(binary), flag], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", check=False,
                            timeout=60)
    if result.returncode != 0:
        raise RuntimeError(f"{binary} {flag} failed: {result.stdout.strip()[-400:]}")
    return result.stdout


def configure_flags(buildconf: str) -> tuple[str, ...]:
    lines = buildconf.splitlines()
    for index, line in enumerate(lines):
        if line.strip() == "configuration:":
            # FFmpeg prints shell quoting (--enable-encoder='aac,...'); compare the arguments themselves
            return tuple(item.strip().replace("'", "") for item in lines[index + 1:] if item.strip().startswith("--"))
    raise RuntimeError("no configuration in -buildconf output")


@dataclass
class Info:
    architecture: str
    version: str
    version_output: str
    buildconf_output: str
    encoders_output: str
    decoders_output: str
    muxers_output: str
    demuxers_output: str
    filters_output: str
    flags: tuple[str, ...]
    license_mode: str = "unknown"

    # The fields the build scripts write into their audit reports.
    @property
    def configuration_flags(self) -> tuple[str, ...]:
        return self.flags

    @property
    def encoders(self) -> frozenset[str]:
        return frozenset(_LISTED.findall(self.encoders_output))

    @property
    def decoders(self) -> frozenset[str]:
        return frozenset(_LISTED.findall(self.decoders_output))

    @property
    def muxers(self) -> frozenset[str]:
        return _format_names(self.muxers_output, "E")

    @property
    def demuxers(self) -> frozenset[str]:
        return _format_names(self.demuxers_output, "D")

    @property
    def filters(self) -> frozenset[str]:
        return frozenset(_FILTER.findall(self.filters_output))


def _format_names(output: str, required_flag: str) -> frozenset[str]:
    names: set[str] = set()
    for line in output.splitlines():
        fields = line.split()
        if len(fields) < 2:
            continue
        flags, name = fields[0], fields[1]
        if flags and set(flags).issubset({"D", "E", "."}) and required_flag in flags:
            aliases = name.split(",")
            if all(re.fullmatch(r"[A-Za-z0-9_.-]+", alias) for alias in aliases):
                names.update(aliases)
    return frozenset(names)


def _check(binary: Path, manifest: dict) -> Info:
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise RuntimeError(f"executable not found: {binary}")
    out = {flag: _run(binary, flag) for flag in ("-version", "-buildconf", "-encoders", "-decoders", "-muxers",
                                                  "-demuxers", "-filters")}
    match = _VERSION.search(out["-version"])
    version = match.group(1) if match else "unknown"
    if version != str(manifest["ffmpeg_version"]):
        raise RuntimeError(f"version {version} != pinned {manifest['ffmpeg_version']}")
    flags = configure_flags(out["-buildconf"])
    comparable = tuple(f for f in flags if not f.startswith(PATH_FLAGS))
    expected = tuple(f for f in map(str, manifest["configure_arguments"]) if not f.startswith(PATH_FLAGS))
    if comparable != expected:
        raise RuntimeError("configure arguments differ from the manifest: "
                           + ", ".join(sorted(set(comparable).symmetric_difference(expected))))
    if "--enable-nonfree" in flags:
        raise RuntimeError("built with --enable-nonfree")
    encoders = set(_LISTED.findall(out["-encoders"]))
    missing = sorted(set(manifest.get("required_encoders", ())) - encoders)
    if missing:
        raise RuntimeError(f"required encoders missing: {missing}")
    for name in manifest.get("disallowed_encoders", ()):
        if name in encoders:
            raise RuntimeError(f"disallowed encoder present: {name}")
    return Info(str(manifest.get("build_architecture") or "arm64"), version, out["-version"], out["-buildconf"],
                out["-encoders"], out["-decoders"], out["-muxers"], out["-demuxers"], out["-filters"], flags,
                str(manifest.get("license_mode") or "unknown"))


def inspect_ffmpeg_binary(binary: Path | str, *, manifest: dict) -> Info:
    """LGPL configuration (tools/build_ffmpeg.py): no GPL or version-3 code."""
    info = _check(Path(binary).absolute(), manifest)
    if "--enable-gpl" in info.flags or "--enable-version3" in info.flags:
        raise RuntimeError("the LGPL configuration must not enable GPL or version-3 code")
    return info


def audit_extended_binary(executable: Path | str, *, manifest: dict, pinned: bool = True) -> dict:
    """GPL extended-encoder configuration (tools/build_ffmpeg_gpl.py)."""
    path = Path(executable).absolute()
    info = _check(path, manifest)
    return {"executable": str(path), "ffmpeg_version": info.version, "pinned": pinned,
            "license_mode": "GPL-2.0-or-later" if "--enable-gpl" in info.flags else "unknown",
            "configuration_flags": list(info.flags),
            "extended_encoders": sorted(info.encoders.intersection(EXTENDED_ENCODERS)), "audit": "passed",
            "_info": info}  # "_info": for the Windows script, which reads the encoder list; keys with "_" are not recorded
