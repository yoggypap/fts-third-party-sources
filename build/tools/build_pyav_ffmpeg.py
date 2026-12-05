#!/usr/bin/env python3
"""Build the minimal project-owned FFmpeg shared libraries used by PyAV."""

from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath


ROOT = Path(__file__).resolve().parents[1]
FFMPEG_ROOT = ROOT / "third_party" / "ffmpeg"
PROFILE_PATH = FFMPEG_ROOT / "pyav-profile.json"
BASE_MANIFEST_PATH = FFMPEG_ROOT / "manifest.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _source_epoch(archive_path: Path) -> int:
    with tarfile.open(archive_path, "r:xz") as archive:
        timestamps = [int(member.mtime) for member in archive.getmembers()]
    if not timestamps:
        raise RuntimeError("FFmpeg source archive is empty")
    return max(timestamps)


def _extract(archive_path: Path, work: Path, top_name: str) -> Path:
    source = work / top_name
    shutil.rmtree(source, ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, "r:xz") as archive:
        for member in archive.getmembers():
            name = PurePosixPath(member.name)
            if name.is_absolute() or ".." in name.parts or not name.parts or name.parts[0] != top_name:
                raise RuntimeError(f"unsafe member in FFmpeg source archive: {member.name}")
            if member.issym() or member.islnk():
                target = PurePosixPath(member.linkname)
                if target.is_absolute() or ".." in target.parts:
                    raise RuntimeError(f"unsafe FFmpeg archive link: {member.name}")
        if hasattr(tarfile, "data_filter"):
            archive.extractall(work, filter="data")
        else:
            archive.extractall(work)
    return source


def _run(command: list[str], *, cwd: Path, log_path: Path, env: dict[str, str]) -> None:
    print(f"+ {' '.join(command)}", flush=True)
    with log_path.open("w", encoding="utf-8") as log:
        result = subprocess.run(command, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
    if result.returncode:
        tail = log_path.read_text(encoding="utf-8", errors="replace")[-8000:]
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(command)}\n{tail}")


def _otool_dependencies(path: Path) -> list[str]:
    output = subprocess.check_output(["/usr/bin/otool", "-L", str(path)], text=True)
    return [line.strip().split(" (compatibility", 1)[0] for line in output.splitlines()[1:]]


def build(archive_path: Path, jobs: int) -> dict[str, object]:
    if platform.system() != "Darwin" or platform.machine().lower() not in {"arm64", "aarch64"}:
        raise RuntimeError("the PyAV shared profile currently targets macOS arm64 only")
    profile = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    base_manifest = json.loads(BASE_MANIFEST_PATH.read_text(encoding="utf-8"))
    if profile["ffmpeg_version"] != base_manifest["ffmpeg_version"]:
        raise RuntimeError("PyAV profile and standalone CLI manifest use different FFmpeg versions")
    digest = _sha256(archive_path)
    if digest != profile["source_sha256"] or digest != base_manifest["source_sha256"]:
        raise RuntimeError(f"FFmpeg source hash mismatch: {digest}")

    build_root = FFMPEG_ROOT / "build" / "macos-arm64-pyav"
    prefix = build_root / "prefix"
    info_dir = FFMPEG_ROOT / "build-info" / "macos-arm64-pyav"
    work = FFMPEG_ROOT / ".work" / "pyav-shared"
    source = _extract(archive_path, work, f"ffmpeg-{profile['ffmpeg_version']}")
    shutil.rmtree(build_root, ignore_errors=True)
    prefix.mkdir(parents=True, exist_ok=True)
    info_dir.mkdir(parents=True, exist_ok=True)

    args = [value.format(prefix="/usr/local") for value in profile["configure_arguments"]]
    for forbidden in profile["disallowed_configure_tokens"]:
        if any(argument == forbidden or argument.startswith(forbidden + "=") for argument in args):
            raise RuntimeError(f"disallowed configure option appears in PyAV profile: {forbidden}")
    command = ["./configure", *args]
    epoch = _source_epoch(archive_path)
    env = os.environ.copy()
    env.update({
        "CC": "clang",
        "SOURCE_DATE_EPOCH": str(epoch),
        "LC_ALL": "C",
        "TZ": "UTC",
        "ZERO_AR_DATE": "1",
    })
    _run(command, cwd=source, log_path=info_dir / "configure.log", env=env)
    _run(["make", f"-j{jobs}"], cwd=source, log_path=info_dir / "make.log", env=env)
    _run(["make", "install", f"DESTDIR={prefix}"], cwd=source, log_path=info_dir / "install.log", env=env)

    install_root = prefix / "usr" / "local"
    lib_dir = install_root / "lib"
    dylibs = sorted(path for path in lib_dir.glob("*.dylib") if not path.is_symlink())
    if not dylibs:
        raise RuntimeError("FFmpeg shared profile did not install any dylibs")
    expected_prefixes = {name.removeprefix("lib") for name in profile["required_libraries"]}
    installed_prefixes = {path.name.split(".", 1)[0].removeprefix("lib") for path in dylibs}
    missing = expected_prefixes - installed_prefixes
    if missing:
        raise RuntimeError(f"FFmpeg shared profile is missing libraries: {sorted(missing)}")

    for dylib in dylibs:
        load_commands = subprocess.check_output(["/usr/bin/otool", "-l", str(dylib)], text=True)
        if "path @loader_path (offset" not in load_commands:
            subprocess.run(
                ["/usr/bin/install_name_tool", "-add_rpath", "@loader_path", str(dylib)],
                check=True,
            )

    binaries: list[dict[str, object]] = []
    forbidden_external: list[dict[str, str]] = []
    for dylib in dylibs:
        archs = subprocess.check_output(["/usr/bin/lipo", "-archs", str(dylib)], text=True).split()
        if archs != ["arm64"]:
            raise RuntimeError(f"unexpected FFmpeg dylib architecture {dylib.name}: {archs}")
        install_id = subprocess.check_output(["/usr/bin/otool", "-D", str(dylib)], text=True).splitlines()[1:]
        if not install_id or not install_id[0].startswith("@rpath/"):
            raise RuntimeError(f"FFmpeg dylib has a non-relocatable install id: {dylib.name}: {install_id}")
        dependencies = _otool_dependencies(dylib)
        for dependency in dependencies:
            if dependency.startswith("/") and not dependency.startswith(("/System/", "/usr/lib/")):
                forbidden_external.append({"binary": dylib.name, "dependency": dependency})
        binaries.append({"path": dylib.name, "architecture": archs, "dependencies": dependencies})

    if forbidden_external:
        raise RuntimeError(f"external FFmpeg shared-library dependencies: {forbidden_external}")

    avcodec_path = next(lib_dir.glob("libavcodec*.dylib"))
    avcodec = ctypes.CDLL(str(avcodec_path))
    avcodec.avcodec_configuration.restype = ctypes.c_char_p
    configuration = avcodec.avcodec_configuration().decode("utf-8", errors="replace")
    avutil_path = next(lib_dir.glob("libavutil*.dylib"))
    avutil = ctypes.CDLL(str(avutil_path))
    avutil.av_version_info.restype = ctypes.c_char_p
    ffmpeg_version = avutil.av_version_info().decode("ascii", errors="replace")
    if ffmpeg_version != profile["ffmpeg_version"]:
        raise RuntimeError(f"shared FFmpeg version mismatch: {ffmpeg_version}")
    forbidden_features = ("--enable-gpl", "--enable-nonfree", "--enable-version3", "--enable-libx264", "--enable-libx265")
    active_forbidden = [feature for feature in forbidden_features if feature in configuration]
    if active_forbidden:
        raise RuntimeError(f"forbidden FFmpeg build flags detected: {active_forbidden}")
    if "--enable-shared" not in configuration or "--disable-static" not in configuration:
        raise RuntimeError(f"PyAV FFmpeg libraries do not report the shared-only profile: {configuration}")

    (info_dir / "configure-command.txt").write_text(" ".join(command) + "\n", encoding="utf-8")
    (info_dir / "ffmpeg-version.txt").write_text(ffmpeg_version + "\n", encoding="utf-8")
    (info_dir / "ffmpeg-buildconf.txt").write_text(configuration + "\n", encoding="utf-8")
    report: dict[str, object] = {
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "profile": profile["profile"],
        "ffmpeg_version": ffmpeg_version,
        "source_sha256": digest,
        "profile_sha256": _sha256(PROFILE_PATH),
        "architecture": "arm64",
        "minimum_macos_version": profile["minimum_macos_version"],
        "license_mode": profile["license_mode"],
        "configuration": configuration,
        "active_forbidden_features": active_forbidden,
        "shared_libraries": binaries,
        "prefix": str(install_root),
        "audit": "passed",
    }
    (info_dir / "audit-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-archive", type=Path)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    archive = args.source_archive or (FFMPEG_ROOT / ".cache" / "ffmpeg-9.0.2.tar.xz")
    if not archive.is_file():
        parser.error(f"pinned FFmpeg source archive is missing: {archive}")
    report = build(archive.resolve(), args.jobs)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
