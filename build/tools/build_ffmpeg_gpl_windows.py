#!/usr/bin/env python3
"""Build the OPTIONAL GPL "extended encoders" FFmpeg CLI (x264, x265, SVT-AV1) for Windows x64.

The Windows counterpart of ``tools/build_ffmpeg_gpl.py``: the same pinned versions and sources
(``third_party/ffmpeg-gpl/manifest.windows-x64.json``), built with MSVC into a separate, self-contained
``ffmpeg.exe`` / ``ffprobe.exe``.  It never touches the LGPL build in ``third_party/ffmpeg`` or PyAV; the application
only starts it as a child process (``docs/FFMPEG_EXTENDED_ENCODERS.md``).

Requirements: the MSVC x64 developer environment (``cl.exe`` on PATH), CMake + Ninja, and MSYS2 with
``make nasm pkgconf diffutils`` (``--msys2-root`` / ``MSYS2_ROOT``).  All codec libraries are static, with the static
CRT, in a private prefix under a neutral ``subst`` drive; the binaries are checked for build-machine paths and for
imports of anything but Windows itself.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "src"))  # src/trdrop/packaging_windows.py: PE reader of this kit

import build_ffmpeg_gpl as gpl  # noqa: E402 - pinned source handling shared with the macOS build
import build_ffmpeg_windows as win  # noqa: E402 - MSVC / MSYS2 handling shared with the LGPL Windows build

GPL_ROOT = ROOT / "third_party" / "ffmpeg-gpl"
MANIFEST_PATH = GPL_ROOT / "manifest.windows-x64.json"
CACHE = GPL_ROOT / ".cache"
WORK_ROOT = GPL_ROOT / ".work"
OUTPUT = GPL_ROOT / "build" / "windows-x64" / "bin"
BUILD_INFO = GPL_ROOT / "build-info" / "windows-x64"
_CRT = ("-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded", "-DCMAKE_POLICY_DEFAULT_CMP0091=NEW")
# Imports of a self-contained program: Windows itself only (no C++ runtime, no codec DLL).
_FOREIGN_IMPORTS = ("av", "sw", "postproc", "vcruntime", "msvcp", "libx264", "libx265", "svt", "libgcc", "libstdc",
                    "libwinpthread", "msys-")


def sources(manifest: dict) -> dict[str, Path]:
    """The four pinned source archives; downloaded only when missing, always checked."""
    libraries = manifest["libraries"]
    gpl.CACHE = CACHE
    ffmpeg = win.CACHE / "windows" / f"ffmpeg-{manifest['ffmpeg_version']}.tar.xz"  # the LGPL build's verified archive
    return {
        "ffmpeg": gpl._download(str(manifest["source_url"]), ffmpeg, str(manifest["source_sha256"])),
        "x264": gpl._x264_archive(libraries["x264"]),
        "x265": gpl._download(str(libraries["x265"]["source_url"]), CACHE / "x265_4.3.tar.gz",
                              str(libraries["x265"]["source_sha256"])),
        "svt-av1": gpl._download(str(libraries["svt-av1"]["source_url"]), CACHE / "SVT-AV1-v4.3.0.tar.bz2",
                                 str(libraries["svt-av1"]["source_sha256"])),
    }


class Build:
    def __init__(self, manifest: dict, work: Path, msys2_root: Path, jobs: int) -> None:
        self.manifest = manifest
        self.work = work
        self.prefix = work / "prefix"
        self.jobs = jobs
        self.msys2_root = msys2_root
        self.bash = msys2_root / "usr" / "bin" / "bash.exe"
        self.nasm = msys2_root / "usr" / "bin" / "nasm.exe"
        if not self.bash.is_file() or not self.nasm.is_file():
            raise RuntimeError(f"MSYS2 with make, nasm and pkgconf is required; not found under {msys2_root}")
        (self.prefix / "include").mkdir(parents=True)
        (self.prefix / "lib" / "pkgconfig").mkdir(parents=True)

    def shell_env(self, epoch: int) -> dict[str, str]:
        """MSVC tools first (so ``link`` is MSVC's), then MSYS2; only the private prefix is visible to pkg-config."""
        env = os.environ.copy()
        cl = Path(shutil.which("cl") or "")
        env["PATH"] = os.pathsep.join([str(cl.parent), str(self.msys2_root / "usr" / "bin"), env.get("PATH", "")])
        env["INCLUDE"] = os.pathsep.join([str(self.prefix / "include"), env.get("INCLUDE", "")])
        env["LIB"] = os.pathsep.join([str(self.prefix / "lib"), env.get("LIB", "")])
        packages = win._msys_path(self.prefix / "lib" / "pkgconfig")
        env.update({"PKG_CONFIG_PATH": packages, "PKG_CONFIG_LIBDIR": packages, "MSYSTEM": "MSYS",
                    "MSYS2_PATH_TYPE": "inherit", "CHERE_INVOKING": "1", "LC_ALL": "C", "TZ": "UTC",
                    "SOURCE_DATE_EPOCH": str(epoch)})
        return env

    def sh(self, script: str, cwd: Path, name: str, env: dict[str, str]) -> None:
        log = self.work / f"{name}.log"
        file = log.with_suffix(".sh")
        file.write_text("set -eu\n" + script + "\n", encoding="utf-8", newline="\n")
        win._run([str(self.bash), "--noprofile", "--norc", win._msys_path(file)], cwd=cwd, log=log, env=env)

    def cmake(self, name: str, source: Path, build: Path, arguments: list[str], env: dict[str, str]) -> None:
        common = ["-G", "Ninja", "-DCMAKE_BUILD_TYPE=Release", "-DCMAKE_C_COMPILER=cl", "-DCMAKE_CXX_COMPILER=cl",
                  f"-DCMAKE_ASM_NASM_COMPILER={win._mixed(self.nasm)}", "-DCMAKE_POLICY_VERSION_MINIMUM=3.5",
                  f"-DCMAKE_INSTALL_PREFIX={win._mixed(self.prefix)}", *_CRT]
        win._run(["cmake", "-S", str(source), "-B", str(build), *common, *arguments], cwd=self.work,
                 log=self.work / f"cmake-{name}.log", env=env)
        win._run(["cmake", "--build", str(build), "--parallel", str(self.jobs)], cwd=self.work,
                 log=self.work / f"make-{name}.log", env=env)

    def x264(self, source: Path, env: dict[str, str]) -> None:
        arguments = " ".join(map(str, self.manifest["libraries"]["x264"]["configure_arguments"]))
        self.sh(f'CC=cl ./configure --host=x86_64-w64-mingw32 --prefix="{win._mixed(self.prefix)}" {arguments}\n'
                f"make -j{self.jobs}\nmake install-lib-static", source, "x264", env)
        # FFmpeg's MSVC toolchain turns "-lx264" into "x264.lib"; x264 installs "libx264.lib".
        shutil.copyfile(self.prefix / "lib" / "libx264.lib", self.prefix / "lib" / "x264.lib")

    def x265(self, source: Path, env: dict[str, str]) -> None:
        """Multilib x265, as on macOS: a 10-bit static library linked into the 8-bit main library."""
        spec = list(map(str, self.manifest["libraries"]["x265"]["cmake_arguments"]))
        cmake_source = source / "source"
        ten, eight = source / "build-10bit", source / "build-8bit"
        eight.mkdir()
        self.cmake("x265-10bit", cmake_source, ten, [*spec, "-DHIGH_BIT_DEPTH=ON", "-DEXPORT_C_API=OFF"], env)
        shutil.copyfile(ten / "x265-static.lib", eight / "x265_main10.lib")
        self.cmake("x265-8bit", cmake_source, eight,
                   [*spec, "-DEXTRA_LIB=x265_main10.lib", f"-DEXTRA_LINK_FLAGS=/LIBPATH:{win._mixed(eight)}",
                    "-DLINKED_10BIT=ON"], env)
        win._run(["lib", "/NOLOGO", f"/OUT:{self.prefix / 'lib' / 'x265.lib'}", str(eight / "x265-static.lib"),
                  str(eight / "x265_main10.lib")], cwd=eight, log=self.work / "lib-x265.log", env=env)
        for header, folder in ((cmake_source / "x265.h", cmake_source), (eight / "x265_config.h", eight)):
            shutil.copyfile(folder / header.name, self.prefix / "include" / header.name)
        # x265 writes no pkg-config file for MSVC; FFmpeg's configure finds the library only through one.
        version = str(self.manifest["libraries"]["x265"]["version"])
        (self.prefix / "lib" / "pkgconfig" / "x265.pc").write_text(
            f"prefix={win._mixed(self.prefix)}\nlibdir=${{prefix}}/lib\nincludedir=${{prefix}}/include\n\n"
            f"Name: x265\nDescription: H.265/HEVC video encoder\nVersion: {version}\n"
            "Libs: -L${libdir} -lx265\nLibs.private: -ladvapi32\nCflags: -I${includedir}\n",
            encoding="utf-8", newline="\n")

    def svtav1(self, source: Path, env: dict[str, str]) -> None:
        build = source / "build-static"
        self.cmake("svtav1", source, build, list(map(str, self.manifest["libraries"]["svt-av1"]["cmake_arguments"])), env)
        win._run(["cmake", "--install", str(build)], cwd=self.work, log=self.work / "install-svtav1.log", env=env)
        # With --static, "Cflags.private: -UEB_DLL" also reaches the MSVC linker, which warns (LNK4044) about the unknown
        # option - and FFmpeg's configure counts that warning as a failed test.  EB_DLL is never defined for the static
        # library anyway, so the line is dropped from the generated pkg-config file; no source is changed.
        pc = self.prefix / "lib" / "pkgconfig" / "SvtAv1Enc.pc"
        lines = pc.read_text(encoding="utf-8").splitlines()
        if "Cflags.private: -UEB_DLL" not in lines:
            raise RuntimeError("unexpected SvtAv1Enc.pc: the -UEB_DLL line to drop is not there")
        pc.write_text("\n".join(line for line in lines if line != "Cflags.private: -UEB_DLL") + "\n",
                      encoding="utf-8", newline="\n")

    def compiler_banner_shim(self) -> str:
        """Shell lines that let FFmpeg's configure recognise a ``cl.exe`` without the English language pack.

        configure takes a compiler for MSVC only when the banner of an empty call starts with "Microsoft"; it asks for
        English with VSLANG=1033, which a localized-only Build Tools installation cannot answer.  The shim prints that
        one line for the empty call and hands every other call to the real compiler unchanged; sources and configure
        arguments stay as pinned.  Nothing is added where ``cl`` already answers in English (CI).
        """
        cl = Path(shutil.which("cl") or "")
        reply = subprocess.run([str(cl), "-nologo-"], capture_output=True, env={**os.environ, "VSLANG": "1033"},
                               check=False)
        banner = reply.stderr + reply.stdout
        if banner.startswith(b"Microsoft"):
            return ""
        version = re.search(rb"\b(\d+\.\d+\.\d+)", banner)
        if version is None:
            raise RuntimeError("cannot read the compiler version from the cl banner")
        shim = self.work / "cl-shim"
        shim.mkdir()
        text = ('#!/bin/sh\nif [ "$#" -eq 0 ] || [ "$*" = "-nologo-" ]; then\n'
                f'  echo "Microsoft (R) C/C++ Optimizing Compiler Version {version.group(1).decode()} for x64"\n'
                f'  exit 0\nfi\nexec "{win._msys_path(cl)}" "$@"\n')
        for name in ("cl", "cl.exe"):
            (shim / name).write_text(text, encoding="ascii", newline="\n")
        return f'export PATH="{win._msys_path(shim)}:$PATH"\n'

    def ffmpeg(self, source: Path, env: dict[str, str]) -> Path:
        shim = self.compiler_banner_shim()
        arguments = " ".join(win._shell_quote(str(arg)) for arg in self.manifest["configure_arguments"])
        self.sh(shim + "which cl link nasm make pkg-config\n"
                f"if ! ./configure {arguments} > configure.out 2>&1; then tail -n 80 ffbuild/config.log; "
                "tail -n 20 configure.out; exit 1; fi\ncat configure.out", source, "ffmpeg-configure", env)
        self.sh(f"{shim}make -j{self.jobs}", source, "ffmpeg-make", env)
        self.sh(f'{shim}make DESTDIR="{win._mixed(self.work / "stage")}" install', source, "ffmpeg-install", env)
        return self.work / "stage" / "usr" / "local" / "bin"


def check_licenses(ffmpeg: Path, x264: Path, x265: Path, svt: Path) -> None:
    """The committed license texts must be the ones of the sources actually built (line endings aside)."""
    for source, name in ((ffmpeg / "LICENSE.md", "FFmpeg-LICENSE.md"), (ffmpeg / "COPYING.GPLv2", "FFmpeg-COPYING.GPLv2"),
                         (ffmpeg / "COPYING.LGPLv2.1", "FFmpeg-COPYING.LGPLv2.1"), (x264 / "COPYING", "x264-COPYING"),
                         (x265 / "COPYING", "x265-COPYING"), (svt / "LICENSE.md", "SVT-AV1-LICENSE.md"),
                         (svt / "PATENTS.md", "SVT-AV1-PATENTS.md")):
        committed = GPL_ROOT / "LICENSES" / name
        if committed.read_bytes().replace(b"\r\n", b"\n").strip() != source.read_bytes().replace(b"\r\n", b"\n").strip():
            raise RuntimeError(f"{committed} differs from the license text in the built sources ({source.name})")


def audit(manifest: dict, epoch: int, archives: dict[str, Path]) -> dict:
    from kit_inspect import audit_extended_binary  # standalone check of this source kit, tools/kit_inspect.py
    from trdrop.packaging_windows import pe_dependencies, pe_machine

    report = audit_extended_binary(OUTPUT / "ffmpeg.exe", manifest=manifest, pinned=True)
    missing = sorted(set(manifest["required_encoders"]) - report["_info"].encoders)
    if missing:
        raise RuntimeError(f"extended FFmpeg lacks required encoders: {missing}")
    imports = {}
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        if pe_machine(OUTPUT / name) != "x86_64":
            raise RuntimeError(f"{name} is not an x64 image")
        imports[name] = pe_dependencies(OUTPUT / name)
        foreign = [d for d in imports[name] if d.lower().startswith(_FOREIGN_IMPORTS)]
        if foreign:
            raise RuntimeError(f"{name} is not self-contained; it imports {foreign}")
    probe = subprocess.run([str(OUTPUT / "ffprobe.exe"), "-version"], capture_output=True, text=True, check=True).stdout
    if not probe.startswith(f"ffprobe version {manifest['ffmpeg_version']}"):
        raise RuntimeError("ffprobe version does not match the pinned FFmpeg build")
    BUILD_INFO.mkdir(parents=True, exist_ok=True)
    (BUILD_INFO / "configure-command.txt").write_text(
        "./configure " + " ".join(manifest["configure_arguments"]) + "\n", encoding="utf-8", newline="\n")
    full = {
        "built_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_date_epoch": epoch,
        "license_mode": manifest["license_mode"],
        "manifest_sha256": win._sha256(MANIFEST_PATH),
        "toolchain": win._toolchain(),
        "sources": {name: {"archive": path.name, "sha256": win._sha256(path)} for name, path in archives.items()},
        "binary_sha256": {name: win._sha256(OUTPUT / name) for name in imports},
        "binary_imports": imports,
        **{key: value for key, value in report.items() if not key.startswith("_")},
        "executable": (OUTPUT / "ffmpeg.exe").relative_to(ROOT).as_posix(),
    }
    (BUILD_INFO / "audit-report.json").write_text(json.dumps(full, indent=2) + "\n", encoding="utf-8")
    return full


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--msys2-root", type=Path, default=Path(os.environ.get("MSYS2_ROOT", r"C:\msys64")))
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--audit-only", action="store_true", help="re-run the audit of an existing build")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    win._check_windows()
    archives = sources(manifest)
    with tarfile.open(archives["ffmpeg"]) as archive:
        epoch = max(int(member.mtime) for member in archive.getmembers())
    if args.audit_only:
        audit(manifest, epoch, archives)
        return 0
    WORK_ROOT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ffmpeg-gpl-win-", dir=WORK_ROOT) as temp, \
            win._neutral_drive(Path(temp)) as work:
        build = Build(manifest, work, args.msys2_root, max(1, args.jobs))
        env = build.shell_env(epoch)
        trees = {name: gpl._safe_extract(path, work / "src") for name, path in archives.items()}
        try:
            build.x264(trees["x264"], env)
            build.x265(trees["x265"], env)
            build.svtav1(trees["svt-av1"], env)
            installed = build.ffmpeg(trees["ffmpeg"], env)
        except RuntimeError as error:
            (GPL_ROOT / "last-failed-build.log").write_text(str(error), encoding="utf-8")
            raise
        check_licenses(trees["ffmpeg"], trees["x264"], trees["x265"], trees["svt-av1"])
        built = [installed / "ffmpeg.exe", installed / "ffprobe.exe"]
        win._check_no_build_paths(built, win._build_path_markers(Path(temp), CACHE, args.msys2_root))
        OUTPUT.mkdir(parents=True, exist_ok=True)
        for binary in built:  # only a checked pair replaces the previous build
            shutil.copy2(binary, OUTPUT / binary.name)
    report = audit(manifest, epoch, archives)
    print(json.dumps({k: report[k] for k in ("ffmpeg_version", "license_mode", "extended_encoders", "audit")}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, tarfile.TarError, ValueError, subprocess.CalledProcessError) as error:
        print(f"Windows extended FFmpeg build failed: {error}", file=sys.stderr)
        raise SystemExit(2)
