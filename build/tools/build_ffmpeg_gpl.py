#!/usr/bin/env python3
"""Build the OPTIONAL GPL "extended encoders" FFmpeg CLI (x264, x265, SVT-AV1).

This is a separate, independent executable. It does not replace or modify the
LGPL build in ``third_party/ffmpeg`` (built by ``tools/build_ffmpeg.py``), and
PyAV is not involved. The application only runs it as a child process for the
video-encoding pass of x264 / x265 / SVT-AV1 presets, so it stays an optional,
replaceable command-line component (see ``docs/FFMPEG_EXTENDED_ENCODERS.md``).

Every source is pinned (archive SHA-256 or git revision). The exact source
archives used are kept in ``third_party/ffmpeg-gpl/.cache`` so a compliance
package can ship the complete corresponding source together with this script.
All codec libraries are built as static archives into a private prefix; the
build never picks up Homebrew or other system copies (``PKG_CONFIG_LIBDIR`` is
restricted to that prefix and the result is checked with ``otool -L``).

The binaries must not name the build machine: compiler paths are mapped to
``/src``, FFmpeg gets relative include and library paths (it stores its own
configure line), and the result is searched for the work directory and home path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
GPL_ROOT = ROOT / "third_party" / "ffmpeg-gpl"
MANIFEST_PATH = GPL_ROOT / "manifest.json"
LGPL_CACHE = ROOT / "third_party" / "ffmpeg" / ".cache"
CACHE = GPL_ROOT / ".cache"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _download(url: str, target: Path, sha256: str) -> Path:
    if not target.is_file():
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(target.suffix + ".download")
        try:
            with urlopen(url, timeout=120) as response, partial.open("wb") as out:
                shutil.copyfileobj(response, out, length=1024 * 1024)
            partial.replace(target)
        finally:
            partial.unlink(missing_ok=True)
    actual = _sha256(target)
    if actual != sha256:
        raise RuntimeError(f"SHA-256 mismatch for {target.name}: expected {sha256}, got {actual}")
    return target


def _safe_extract(archive_path: Path, destination: Path) -> Path:
    """Extract one archive with a single top directory; reject unsafe members."""
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive_path, "r:*") as archive:
        tops: set[str] = set()
        for member in archive.getmembers():
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts or not path.parts:
                raise ValueError(f"unsafe path in {archive_path.name}: {member.name!r}")
            if member.issym() or member.islnk():
                link = PurePosixPath(member.linkname)
                if link.is_absolute() or ".." in link.parts:
                    raise ValueError(f"unsafe link in {archive_path.name}: {member.name!r}")
            if member.name != "pax_global_header":
                tops.add(path.parts[0])
        tops.discard("pax_global_header")
        if len(tops) != 1:
            raise ValueError(f"{archive_path.name} must contain one top directory, got {sorted(tops)}")
        if hasattr(tarfile, "data_filter"):
            archive.extractall(destination, filter="data")
        else:
            archive.extractall(destination)
    return destination / tops.pop()


def _x264_archive(spec: dict[str, object]) -> Path:
    """Pin x264 by git revision and keep a `git archive` tarball as the source record."""
    revision = str(spec["git_revision"])
    target = CACHE / f"x264-{revision}.tar.gz"
    if target.is_file():
        return target
    CACHE.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="x264-git-", dir=CACHE) as temp:
        clone = Path(temp) / "x264"
        subprocess.run(["git", "init", "-q", str(clone)], check=True)
        subprocess.run(["git", "-C", str(clone), "fetch", "-q", "--depth", "1",
                        str(spec["git_url"]), revision], check=True)
        head = subprocess.run(["git", "-C", str(clone), "rev-parse", "FETCH_HEAD"],
                              check=True, capture_output=True, text=True).stdout.strip()
        if head != revision:
            raise RuntimeError(f"x264 fetched {head}, expected pinned {revision}")
        partial = target.with_suffix(".partial")
        subprocess.run(["git", "-C", str(clone), "archive", "--format=tar.gz",
                        f"--prefix=x264-{revision}/", "-o", str(partial), "FETCH_HEAD"], check=True)
        partial.replace(target)
    return target


def _run(command: list[str], *, cwd: Path, log: Path, env: dict[str, str]) -> None:
    print(f"+ ({cwd.name}) {' '.join(command)}", flush=True)
    with log.open("a", encoding="utf-8") as out:
        out.write(f"\n$ {' '.join(command)}\n")
        out.flush()
        result = subprocess.run(command, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT, check=False)
    if result.returncode:
        tail = log.read_text(encoding="utf-8", errors="replace")[-6000:]
        raise RuntimeError(f"command exited {result.returncode}: {' '.join(command)}\n{tail}")


def _cmake_common(prefix: Path) -> list[str]:
    return [
        "-G", "Unix Makefiles",
        "-DCMAKE_BUILD_TYPE=Release",
        f"-DCMAKE_INSTALL_PREFIX={prefix}",
        "-DCMAKE_OSX_ARCHITECTURES=arm64",
        "-DCMAKE_POLICY_VERSION_MINIMUM=3.5",
        "-DCMAKE_FIND_USE_CMAKE_SYSTEM_PATH=OFF",
        "-DCMAKE_IGNORE_PREFIX_PATH=/opt/homebrew;/usr/local",
    ]


def _build_x264(source: Path, prefix: Path, spec: dict, env: dict, jobs: int, log: Path) -> None:
    _run(["./configure", f"--prefix={prefix}", *map(str, spec["configure_arguments"])],
         cwd=source, log=log, env=env)
    _run(["make", f"-j{jobs}"], cwd=source, log=log, env=env)
    _run(["make", "install-lib-static"], cwd=source, log=log, env=env)


def _build_x265(source: Path, prefix: Path, env: dict, jobs: int, log: Path) -> None:
    """Multilib x265: a 10-bit static library linked into the 8-bit main library."""
    cmake_source = source / "source"
    ten = source / "build-10bit"
    eight = source / "build-8bit"
    ten.mkdir()
    eight.mkdir()
    common = [*_cmake_common(prefix), "-DENABLE_SHARED=OFF", "-DENABLE_CLI=OFF"]
    _run(["cmake", str(cmake_source), *common, "-DHIGH_BIT_DEPTH=ON", "-DEXPORT_C_API=OFF"],
         cwd=ten, log=log, env=env)
    _run(["make", f"-j{jobs}"], cwd=ten, log=log, env=env)
    shutil.copyfile(ten / "libx265.a", eight / "libx265_main10.a")
    _run(["cmake", str(cmake_source), *common, "-DEXTRA_LIB=x265_main10.a",
          f"-DEXTRA_LINK_FLAGS=-L{eight}", "-DLINKED_10BIT=ON"], cwd=eight, log=log, env=env)
    _run(["make", f"-j{jobs}"], cwd=eight, log=log, env=env)
    shutil.move(str(eight / "libx265.a"), str(eight / "libx265_main.a"))
    _run(["libtool", "-static", "-o", "libx265.a", "libx265_main.a", "libx265_main10.a"],
         cwd=eight, log=log, env=env)
    _run(["make", "install"], cwd=eight, log=log, env=env)
    # `make install` re-links nothing; make sure the combined archive is the one installed.
    shutil.copyfile(eight / "libx265.a", prefix / "lib" / "libx265.a")


def _build_svtav1(source: Path, prefix: Path, env: dict, jobs: int, log: Path) -> None:
    build = source / "build-static"
    build.mkdir()
    _run(["cmake", str(source), *_cmake_common(prefix), "-DBUILD_SHARED_LIBS=OFF",
          "-DBUILD_APPS=OFF", "-DBUILD_TESTING=OFF"], cwd=build, log=log, env=env)
    _run(["make", f"-j{jobs}"], cwd=build, log=log, env=env)
    _run(["make", "install"], cwd=build, log=log, env=env)


def _copy_licenses(ffmpeg: Path, x264: Path, x265: Path, svt: Path) -> None:
    target = GPL_ROOT / "LICENSES"
    target.mkdir(parents=True, exist_ok=True)
    for source, name in (
        (ffmpeg / "LICENSE.md", "FFmpeg-LICENSE.md"),
        (ffmpeg / "COPYING.GPLv2", "FFmpeg-COPYING.GPLv2"),
        (ffmpeg / "COPYING.LGPLv2.1", "FFmpeg-COPYING.LGPLv2.1"),
        (x264 / "COPYING", "x264-COPYING"),
        (x265 / "COPYING", "x265-COPYING"),
        (svt / "LICENSE.md", "SVT-AV1-LICENSE.md"),
        (svt / "PATENTS.md", "SVT-AV1-PATENTS.md"),
    ):
        shutil.copyfile(source, target / name)


def _check_no_local_paths(binary: Path, work: Path) -> None:
    data = binary.read_bytes()
    found = [path for path in {str(work), str(work.resolve()), str(Path.home()), str(ROOT)} if path.encode() in data]
    if found:
        raise RuntimeError(f"{binary.name} contains paths of this computer: {found}")


def _otool_check(binary: Path) -> list[str]:
    result = subprocess.run(["otool", "-L", str(binary)], capture_output=True, text=True, check=True)
    libraries = [line.strip().split(" ")[0] for line in result.stdout.splitlines()[1:]]
    foreign = [lib for lib in libraries if not lib.startswith(("/usr/lib/", "/System/Library/"))]
    if foreign:
        raise RuntimeError(f"extended FFmpeg links non-system libraries: {foreign}")
    return libraries


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    parser.add_argument("--work-dir", type=Path, help="parent directory for the temporary build tree")
    parser.add_argument("--audit-only", action="store_true", help="re-run the audit of an existing build")
    args = parser.parse_args()
    if platform.system() != "Darwin" or platform.machine().lower() not in ("arm64", "aarch64"):
        print("The extended FFmpeg build currently targets macOS arm64 only.", file=sys.stderr)
        return 2
    if shutil.which("cmake") is None:
        print("cmake is required for x265 and SVT-AV1 (brew install cmake).", file=sys.stderr)
        return 2

    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    libs = manifest["libraries"]
    ffmpeg_archive = LGPL_CACHE / f"ffmpeg-{manifest['ffmpeg_version']}.tar.xz"
    _download(str(manifest["source_url"]), ffmpeg_archive, str(manifest["source_sha256"]))
    x264_archive = _x264_archive(libs["x264"])
    x265_archive = _download(str(libs["x265"]["source_url"]), CACHE / "x265_4.3.tar.gz",
                             str(libs["x265"]["source_sha256"]))
    svt_archive = _download(str(libs["svt-av1"]["source_url"]), CACHE / "SVT-AV1-v4.3.0.tar.bz2",
                            str(libs["svt-av1"]["source_sha256"]))

    with tarfile.open(ffmpeg_archive, "r:xz") as archive:
        epoch = max(int(member.mtime) for member in archive.getmembers())
    env = os.environ.copy()
    env.update({"SOURCE_DATE_EPOCH": str(epoch), "LC_ALL": "C", "TZ": "UTC", "ZERO_AR_DATE": "1",
                "MACOSX_DEPLOYMENT_TARGET": "13.0"})

    # .absolute(), not .resolve(): x264/x265 install rules break on paths with spaces, so a
    # space-free symlink passed as --work-dir must be kept as given.
    work_parent = (args.work_dir or (GPL_ROOT / ".work")).absolute()
    work_parent.mkdir(parents=True, exist_ok=True)
    output = GPL_ROOT / "build" / "macos-arm64" / "bin"
    if args.audit_only:
        _write_audit(output, manifest, epoch, ffmpeg_archive, x264_archive, x265_archive, svt_archive)
        return 0
    with tempfile.TemporaryDirectory(prefix="ffmpeg-gpl-", dir=work_parent) as temp:
        work = Path(temp)
        prefix = work / "prefix"
        log = work / "build.log"
        if " " in str(work):
            raise RuntimeError("x264 and x265 need a build path without spaces: choose another --work-dir")
        env["PKG_CONFIG_LIBDIR"] = str(prefix / "lib" / "pkgconfig")
        # SVT-AV1 stores __FILE__ names; x264 and CMake read these variables, FFmpeg itself uses relative names.
        for name in ("CFLAGS", "CXXFLAGS"):
            env[name] = " ".join(f"-ffile-prefix-map={path}=/src" for path in sorted({str(work), str(work.resolve())}))
        env.pop("PKG_CONFIG_PATH", None)
        x264 = _safe_extract(x264_archive, work / "src")
        x265 = _safe_extract(x265_archive, work / "src")
        svt = _safe_extract(svt_archive, work / "src")
        ffmpeg = _safe_extract(ffmpeg_archive, work / "src")
        try:
            _build_x264(x264, prefix, libs["x264"], env, args.jobs, log)
            _build_x265(x265, prefix, env, args.jobs, log)
            _build_svtav1(svt, prefix, env, args.jobs, log)
            _run(["./configure", *map(str, manifest["configure_arguments"]),
                  "--extra-cflags=-I../../prefix/include", "--extra-ldflags=-L../../prefix/lib"],
                 cwd=ffmpeg, log=log, env=env)
            _run(["make", f"-j{args.jobs}"], cwd=ffmpeg, log=log, env=env)
        except RuntimeError:
            kept = GPL_ROOT / "last-failed-build.log"
            shutil.copyfile(log, kept)
            print(f"build log kept at {kept}", file=sys.stderr)
            raise
        _copy_licenses(ffmpeg, x264, x265, svt)
        for name in ("ffmpeg", "ffprobe"):
            subprocess.run(["strip", "-x", str(ffmpeg / name)], check=True)
            _check_no_local_paths(ffmpeg / name, work)
        output.mkdir(parents=True, exist_ok=True)
        for name in ("ffmpeg", "ffprobe"):  # only a checked pair replaces the previous build
            shutil.copy2(ffmpeg / name, output / name)
            (output / name).chmod(0o755)

    _write_audit(output, manifest, epoch, ffmpeg_archive, x264_archive, x265_archive, svt_archive)
    return 0


def _write_audit(output: Path, manifest: dict, epoch: int, ffmpeg_archive: Path, x264_archive: Path,
                 x265_archive: Path, svt_archive: Path) -> None:
    libs = manifest["libraries"]
    sys.path.insert(0, str(Path(__file__).resolve().parent))  # also under python -I
    from kit_inspect import audit_extended_binary  # noqa: E402 (standalone check of this source kit, tools/kit_inspect.py)

    report = audit_extended_binary(output / "ffmpeg", manifest=manifest, pinned=True)
    libraries = _otool_check(output / "ffmpeg")
    info_dir = GPL_ROOT / "build-info" / "macos-arm64"
    info_dir.mkdir(parents=True, exist_ok=True)
    (info_dir / "configure-command.txt").write_text(
        "./configure " + " ".join(manifest["configure_arguments"])
        + " --extra-cflags=-I<prefix>/include --extra-ldflags=-L<prefix>/lib\n", encoding="utf-8")
    sources = {
        "ffmpeg": {"archive": ffmpeg_archive.name, "sha256": _sha256(ffmpeg_archive)},
        "x264": {"archive": x264_archive.name, "sha256": _sha256(x264_archive),
                 "git_revision": libs["x264"]["git_revision"]},
        "x265": {"archive": x265_archive.name, "sha256": _sha256(x265_archive)},
        "svt-av1": {"archive": svt_archive.name, "sha256": _sha256(svt_archive)},
    }
    (info_dir / "audit-report.json").write_text(json.dumps({
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_date_epoch": epoch,
        "license_mode": manifest["license_mode"],
        "sources": sources,
        "linked_libraries": libraries,
        **{key: value for key, value in report.items() if not key.startswith("_")},
        # Repository-relative: the committed evidence must not carry the build machine's home path.
        "executable": str(Path(str(report["executable"])).relative_to(ROOT)),
        "configuration_flags": [re.sub(r"^(--extra-(?:c|ld)flags=-[IL]).*?(/(?:include|lib))$", r"\1<prefix>\2", flag)
                                for flag in report["configuration_flags"]],
    }, indent=2) + "\n", encoding="utf-8")
    print(f"Built and audited extended FFmpeg at {output / 'ffmpeg'}")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, tarfile.TarError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Extended FFmpeg build failed: {error}", file=sys.stderr)
        raise SystemExit(2)
