#!/usr/bin/env python3
"""Build the pinned LGPL FFmpeg release from its checksum-verified source."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
FFMPEG_ROOT = ROOT / "third_party" / "ffmpeg"
MANIFEST_PATH = FFMPEG_ROOT / "manifest.json"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _safe_extract(archive_path: Path, destination: Path, top_directory: str) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, "r:xz") as archive:
        members = archive.getmembers()
        for member in members:
            member_path = PurePosixPath(member.name)
            if (
                member_path.is_absolute()
                or ".." in member_path.parts
                or not member_path.parts
                or member_path.parts[0] != top_directory
            ):
                raise ValueError(f"unsafe path in source archive: {member.name!r}")
            if member.issym() or member.islnk():
                target = PurePosixPath(member.linkname)
                if target.is_absolute() or ".." in target.parts:
                    raise ValueError(f"unsafe link in source archive: {member.name!r}")
        if hasattr(tarfile, "data_filter"):
            archive.extractall(destination, filter="data")
        else:  # Python 3.11.0–3.11.3 lacks the standardized extraction filter.
            archive.extractall(destination)
    return destination / top_directory


def _download_if_needed(url: str, archive: Path) -> None:
    if archive.is_file():
        return
    archive.parent.mkdir(parents=True, exist_ok=True)
    temp_path = archive.with_suffix(archive.suffix + ".download")
    try:
        with urlopen(url, timeout=60) as response, temp_path.open("wb") as target:
            shutil.copyfileobj(response, target, length=1024 * 1024)
        temp_path.replace(archive)
    finally:
        temp_path.unlink(missing_ok=True)


def _run(
    command: list[str],
    *,
    cwd: Path,
    log_path: Path,
    env: dict[str, str] | None = None,
) -> None:
    print(f"+ {' '.join(command)}")
    with log_path.open("w", encoding="utf-8") as log:
        result = subprocess.run(
            command,
            cwd=cwd,
            env=env,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=False,
        )
    if result.returncode != 0:
        tail = log_path.read_text(encoding="utf-8", errors="replace")[-6000:]
        raise RuntimeError(
            f"command exited {result.returncode}: {' '.join(command)}\n{tail}"
        )


def _copy_licenses(source: Path) -> None:
    destination = FFMPEG_ROOT / "LICENSES"
    destination.mkdir(parents=True, exist_ok=True)
    for source_name, target_name in (
        ("LICENSE.md", "FFmpeg-LICENSE.md"),
        ("COPYING.LGPLv2.1", "COPYING.LGPLv2.1"),
    ):
        shutil.copyfile(source / source_name, destination / target_name)


def _source_date_epoch(archive_path: Path) -> int:
    """Use the pinned source archive's maximum member timestamp as build epoch."""
    with tarfile.open(archive_path, "r:xz") as archive:
        timestamps = [int(member.mtime) for member in archive.getmembers()]
    if not timestamps:
        raise ValueError("FFmpeg source archive is empty")
    return max(timestamps)


def _capture_toolchain() -> str:
    """Record tool versions that affect rebuilding this platform candidate."""
    commands = (
        ("sw_vers", "-productVersion"),
        ("uname", "-sr"),
        ("uname", "-m"),
        ("clang", "--version"),
        ("make", "--version"),
        ("xcode-select", "-p"),
        ("xcrun", "--sdk", "macosx", "--show-sdk-version"),
        ("xcrun", "--sdk", "macosx", "--show-sdk-path"),
    )
    entries: list[str] = []
    for executable, *arguments in commands:
        try:
            result = subprocess.run(
                [executable, *arguments],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=False,
                timeout=10,
            )
            output = (result.stdout or result.stderr).strip()
            entries.append(
                f"$ {executable} {' '.join(arguments)}\n"
                f"exit={result.returncode}\n{output}\n"
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            entries.append(f"$ {executable} {' '.join(arguments)}\nerror={error}\n")
    return "\n".join(entries)


def _audit_and_capture(
    binary: Path,
    ffprobe: Path,
    manifest: dict[str, object],
    *,
    source_date_epoch: int,
    build_environment: dict[str, str],
) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # also under python -I
    from kit_inspect import inspect_ffmpeg_binary  # noqa: E402 (standalone check of this source kit, tools/kit_inspect.py)

    info = inspect_ffmpeg_binary(binary, manifest=manifest)
    lipo = Path("/usr/bin/lipo")
    if not lipo.is_file():
        raise RuntimeError("cannot verify the FFmpeg Mach-O architecture: lipo is missing")
    architecture_result = subprocess.run(
        [str(lipo), "-archs", str(binary)],
        capture_output=True,
        text=True,
        check=False,
    )
    if architecture_result.returncode != 0:
        raise RuntimeError(
            "cannot inspect FFmpeg Mach-O architectures: "
            + architecture_result.stderr.strip()
        )
    binary_architectures = architecture_result.stdout.split()
    if info.architecture not in binary_architectures:
        raise RuntimeError(
            f"FFmpeg binary architectures {binary_architectures} do not include "
            f"the pinned {info.architecture} target"
        )
    ffprobe_result = subprocess.run(
        [str(ffprobe), "-version"],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        check=False,
    )
    if ffprobe_result.returncode != 0 or not ffprobe_result.stdout.startswith(
        f"ffprobe version {manifest['ffmpeg_version']}"
    ):
        raise RuntimeError("ffprobe version does not match the pinned FFmpeg build")

    info_dir = FFMPEG_ROOT / "build-info" / "macos-arm64"
    info_dir.mkdir(parents=True, exist_ok=True)
    for name, value in (
        ("ffmpeg-version.txt", info.version_output),
        ("ffmpeg-buildconf.txt", info.buildconf_output),
        ("ffmpeg-encoders.txt", info.encoders_output),
        ("ffmpeg-decoders.txt", info.decoders_output),
        ("ffmpeg-muxers.txt", info.muxers_output),
        ("ffmpeg-demuxers.txt", info.demuxers_output),
        ("ffmpeg-filters.txt", info.filters_output),
        ("ffprobe-version.txt", ffprobe_result.stdout),
    ):
        (info_dir / name).write_text(value, encoding="utf-8")
    (info_dir / "configure-command.txt").write_text(
        "./configure " + " ".join(map(str, manifest["configure_arguments"])) + "\n",
        encoding="utf-8",
    )
    (info_dir / "build-environment.txt").write_text(
        _capture_toolchain()
        + "\nDeterministic build environment:\n"
        + "\n".join(
            f"{key}={build_environment[key]}"
            for key in ("SOURCE_DATE_EPOCH", "LC_ALL", "TZ", "ZERO_AR_DATE")
        )
        + "\n",
        encoding="utf-8",
    )
    report = {
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "build_date_is_informational": True,
        "source_date_epoch": source_date_epoch,
        "deterministic_environment": {
            key: build_environment[key]
            for key in ("SOURCE_DATE_EPOCH", "LC_ALL", "TZ", "ZERO_AR_DATE")
        },
        "ffmpeg_version": info.version,
        "license_mode": info.license_mode,
        "architecture": info.architecture,
        "binary_architectures": binary_architectures,
        "backend_path": str(binary.relative_to(ROOT)),
        "ffprobe_path": str(ffprobe.relative_to(ROOT)),
        "source_url": manifest["source_url"],
        "source_sha256": manifest["source_sha256"],
        "source_modified": manifest["source_modified"],
        "configure_arguments": manifest["configure_arguments"],
        "configuration_flags": list(info.configuration_flags),
        "enabled_encoders": sorted(info.encoders),
        "enabled_decoders": sorted(info.decoders),
        "enabled_muxers": sorted(info.muxers),
        "enabled_demuxers": sorted(info.demuxers),
        "enabled_filters": sorted(info.filters),
        "audit": "passed",
    }
    (info_dir / "audit-report.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-archive",
        type=Path,
        help="use an existing ffmpeg-9.0.2.tar.xz instead of fetching the pinned URL",
    )
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    if platform.system() != "Darwin" or platform.machine().lower() not in ("arm64", "aarch64"):
        print("The pinned build currently targets macOS arm64 only.", file=sys.stderr)
        return 2

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    archive = args.source_archive or (
        FFMPEG_ROOT / ".cache" / f"ffmpeg-{manifest['ffmpeg_version']}.tar.xz"
    )
    archive = archive.expanduser().resolve()
    if args.source_archive is None:
        _download_if_needed(str(manifest["source_url"]), archive)
    actual_hash = _sha256(archive)
    expected_hash = str(manifest["source_sha256"])
    if actual_hash != expected_hash:
        print(
            f"Source archive SHA-256 mismatch: expected {expected_hash}, got {actual_hash}",
            file=sys.stderr,
        )
        return 2

    source_date_epoch = _source_date_epoch(archive)
    build_environment = os.environ.copy()
    build_environment.update(
        {
            "SOURCE_DATE_EPOCH": str(source_date_epoch),
            "LC_ALL": "C",
            "TZ": "UTC",
            "ZERO_AR_DATE": "1",
        }
    )

    output = FFMPEG_ROOT / "build" / "macos-arm64"
    work_root = FFMPEG_ROOT / ".work"
    work_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ffmpeg-9.0.2-", dir=work_root) as temp:
        work = Path(temp)
        source = _safe_extract(
            archive,
            work / "source",
            f"ffmpeg-{manifest['ffmpeg_version']}",
        )
        version = (source / "VERSION").read_text(encoding="utf-8").strip()
        if version != str(manifest["ffmpeg_version"]):
            raise RuntimeError(f"source tree version is {version}, not the pinned release")
        _copy_licenses(source)
        configure = str(source / "configure")
        _run(
            [configure, *map(str, manifest["configure_arguments"])],
            cwd=source,
            log_path=work / "configure.log",
            env=build_environment,
        )
        _run(
            ["make", f"-j{args.jobs}"],
            cwd=source,
            log_path=work / "make.log",
            env=build_environment,
        )
        stage = work / "install"
        _run(
            ["make", f"DESTDIR={stage}", "install"],
            cwd=source,
            log_path=work / "install.log",
            env=build_environment,
        )
        staged_bin = stage / "usr" / "local" / "bin"
        output_bin = output / "bin"
        output_bin.mkdir(parents=True, exist_ok=True)
        for executable_name in ("ffmpeg", "ffprobe"):
            staged = staged_bin / executable_name
            if not staged.is_file():
                raise RuntimeError(f"build did not create expected executable: {staged}")
            shutil.copy2(staged, output_bin / executable_name)
            (output_bin / executable_name).chmod(0o755)

    _audit_and_capture(
        output / "bin" / "ffmpeg",
        output / "bin" / "ffprobe",
        manifest,
        source_date_epoch=source_date_epoch,
        build_environment=build_environment,
    )
    print(f"Built and audited FFmpeg {manifest['ffmpeg_version']} at {output / 'bin' / 'ffmpeg'}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, tarfile.TarError, ValueError) as error:
        print(f"FFmpeg build failed: {error}", file=sys.stderr)
        raise SystemExit(2)
