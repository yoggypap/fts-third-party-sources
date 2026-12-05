#!/usr/bin/env python3
"""Build the pinned LGPL FFmpeg 9.0.2 for Windows x64 from checksum-verified sources.

Two profiles, the Windows counterparts of ``tools/build_ffmpeg.py`` and ``tools/build_pyav_ffmpeg.py``:

* ``cli``  - static ``ffmpeg.exe`` / ``ffprobe.exe`` (``third_party/ffmpeg/manifest.windows-x64.json``), static CRT,
  output ``third_party/ffmpeg/build/windows-x64/bin``;
* ``pyav`` - shared FFmpeg DLLs, import libraries and headers for the PyAV source build
  (``third_party/ffmpeg/pyav-profile.windows-x64.json``), dynamic CRT (the one Python itself uses), output
  ``third_party/ffmpeg/build/windows-x64-pyav/prefix``.

Requirements (the GitHub Actions workflow provides them): the MSVC x64 developer environment (``cl.exe`` on PATH),
CMake + Ninja, and MSYS2 with ``make nasm pkgconf diffutils`` (``--msys2-root``, default ``C:\\msys64``).  The
build-time dependencies (NVENC / AMF headers, libvpl, zlib) are pinned in ``third_party/ffmpeg/windows-deps.json``.

No global FFmpeg is used or produced.  Build-machine paths never enter the configure arguments: dependency locations
reach the compiler through INCLUDE / LIB / PKG_CONFIG_PATH, so ``ffmpeg -buildconf`` matches the manifest exactly.
"""

from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import os
import platform
import shutil
import string
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
FFMPEG_ROOT = ROOT / "third_party" / "ffmpeg"
DEPS_PATH = FFMPEG_ROOT / "windows-deps.json"
PROFILES = {
    "cli": {
        "manifest": FFMPEG_ROOT / "manifest.windows-x64.json",
        "output": FFMPEG_ROOT / "build" / "windows-x64",
        "build_info": FFMPEG_ROOT / "build-info" / "windows-x64",
        "crt": "MultiThreaded",
    },
    "pyav": {
        "manifest": FFMPEG_ROOT / "pyav-profile.windows-x64.json",
        "output": FFMPEG_ROOT / "build" / "windows-x64-pyav",
        "build_info": FFMPEG_ROOT / "build-info" / "windows-x64-pyav",
        "crt": "MultiThreadedDLL",
    },
}
CACHE = FFMPEG_ROOT / ".cache"
WORK_ROOT = FFMPEG_ROOT / ".work"
PYAV_LIBRARIES = ("avcodec", "avdevice", "avfilter", "avformat", "avutil", "swresample", "swscale")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _download(url: str, target: Path, attempts: int = 4) -> None:
    if target.is_file():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".download")
    for attempt in range(1, attempts + 1):
        try:
            request = Request(url, headers={"User-Agent": "fts-build"})
            with urlopen(request, timeout=120) as response, partial.open("wb") as out:
                shutil.copyfileobj(response, out, length=1024 * 1024)
            partial.replace(target)
            return
        except OSError as error:
            if attempt == attempts:
                raise
            print(f"download of {url} failed ({error}); retry {attempt}/{attempts - 1}", flush=True)
            time.sleep(5 * attempt)
        finally:
            partial.unlink(missing_ok=True)


def _verified_archive(name: str, url: str, expected: str | None, *, allow_unpinned: bool) -> Path:
    suffix = ".tar.xz" if url.endswith(".tar.xz") else ".tar.gz"
    archive = CACHE / "windows" / f"{name}{suffix}"
    _download(url, archive)
    actual = _sha256(archive)
    print(f"source {name}: {url} sha256={actual}", flush=True)
    if expected is None:
        if not allow_unpinned:
            raise RuntimeError(f"{name} has no pinned SHA-256 in windows-deps.json (computed {actual})")
    elif actual != expected:
        raise RuntimeError(f"{name} SHA-256 mismatch: expected {expected}, got {actual}")
    return archive


def _safe_extract(archive: Path, destination: Path) -> Path:
    """Extract a source archive with one top-level directory; refuse absolute paths, '..' and escaping links."""
    destination.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tar:
        members = tar.getmembers()
        tops = {PurePosixPath(m.name).parts[0] for m in members if PurePosixPath(m.name).parts}
        if len(tops) != 1:
            raise RuntimeError(f"{archive.name}: expected one top-level directory, found {sorted(tops)[:5]}")
        for member in members:
            path = PurePosixPath(member.name)
            if path.is_absolute() or ".." in path.parts:
                raise RuntimeError(f"unsafe path in {archive.name}: {member.name!r}")
            if member.issym() or member.islnk():
                link = PurePosixPath(member.linkname)
                if link.is_absolute() or ".." in link.parts:
                    raise RuntimeError(f"unsafe link in {archive.name}: {member.name!r}")
        tar.extractall(destination, filter="data")
    return destination / tops.pop()


def _source_date_epoch(archive: Path) -> int:
    with tarfile.open(archive) as tar:
        return max(int(member.mtime) for member in tar.getmembers())


def _run(command: list[str], *, cwd: Path, log: Path, env: dict[str, str]) -> None:
    print("+ " + " ".join(command), flush=True)
    with log.open("w", encoding="utf-8") as stream:
        result = subprocess.run(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT, check=False)
    if result.returncode:
        tail = log.read_text(encoding="utf-8", errors="replace")[-60000:]
        raise RuntimeError(f"command exited {result.returncode}: {' '.join(command)}\n{tail}")


def _mixed(path: Path) -> str:
    """``C:/x/y`` - a Windows path both MSVC and MSYS2 tools accept.

    ``absolute()``, not ``resolve()``: resolving would turn a path on the neutral build drive (``_neutral_drive``)
    back into the real directory and bring the build machine's path into the binaries again.
    """
    return str(path.absolute()).replace("\\", "/")


def _msys_path(path: Path) -> str:
    resolved = str(path.absolute()).replace("\\", "/")
    if len(resolved) > 1 and resolved[1] == ":":
        return f"/{resolved[0].lower()}{resolved[2:]}"
    return resolved


@contextlib.contextmanager
def _neutral_drive(directory: Path):
    """Map ``directory`` to a free drive letter (``subst``) for the length of the build and yield its root.

    Compilers record some source and header locations as given (MSVC's ``__FILE__`` of a header found through
    INCLUDE or an ``-I`` directory, CMake's absolute source paths).  Built under ``W:\\`` those locations name
    only the neutral drive, never the checkout or the user profile, and they are the same on every machine.
    ``_check_no_build_paths`` proves the result.
    """
    used = {letter for letter in string.ascii_uppercase if os.path.exists(f"{letter}:\\")}
    letter = next((c for c in "WVUTSRQPONMLKJIH" if c not in used), None)
    if letter is None:
        raise RuntimeError("no free drive letter for the neutral build drive")
    drive = f"{letter}:"
    subprocess.run(["subst", drive, str(directory)], check=True)
    try:
        yield Path(drive + "\\")
    finally:
        subprocess.run(["subst", drive, "/D"], check=False)


def _build_path_markers(*directories: Path) -> list[bytes]:
    """Byte strings that would name the build machine: the checkout, the real work folder and the user profile."""
    texts = {str(ROOT), str(ROOT.resolve())} | {str(d) for d in directories} | {str(d.resolve()) for d in directories}
    profile = os.environ.get("USERPROFILE")
    if profile:
        texts.add(profile)
    texts |= {text.replace("\\", "/") for text in texts}
    markers = {text.lower().encode("utf-8") for text in texts if len(text) > 3}
    markers |= {text.lower().encode("utf-16-le") for text in texts if len(text) > 3}
    return sorted(markers)


def _check_no_build_paths(binaries: list[Path], markers: list[bytes]) -> None:
    """Refuse binaries that name the build machine; print where each mention sits so that its origin can be found."""
    found: list[str] = []
    for binary in binaries:
        data = binary.read_bytes().lower()
        for marker in markers:
            start = data.find(marker)
            for _ in range(3):
                if start < 0:
                    break
                context = data[max(0, start - 120):start + len(marker) + 160]
                text = "".join(chr(b) if 32 <= b < 127 else "." for b in context)
                found.append(f"{binary.name} @{start:#x}: {text}")
                start = data.find(marker, start + 1)
    if found:
        raise RuntimeError("build-machine paths in the FFmpeg binaries:\n" + "\n".join(found))


def _check_windows() -> None:
    if platform.system() != "Windows" or platform.machine().lower() not in ("amd64", "x86_64"):
        raise RuntimeError("this build targets Windows x64 and must run on Windows x64")
    if shutil.which("cl") is None:
        raise RuntimeError("cl.exe is not on PATH: run inside the MSVC x64 developer environment")


class Builder:
    def __init__(self, profile: str, *, msys2_root: Path, jobs: int, allow_unpinned: bool) -> None:
        self.profile = profile
        self.config = PROFILES[profile]
        self.manifest = json.loads(Path(self.config["manifest"]).read_text(encoding="utf-8"))
        self.deps = json.loads(DEPS_PATH.read_text(encoding="utf-8"))["dependencies"]
        self.msys2_root = msys2_root
        self.jobs = jobs
        self.allow_unpinned = allow_unpinned
        self.bash = msys2_root / "usr" / "bin" / "bash.exe"
        if not self.bash.is_file():
            raise RuntimeError(f"MSYS2 bash not found at {self.bash}")
        self.crt = str(self.config["crt"])
        self.prefix_tag = "mt" if self.crt == "MultiThreaded" else "md"
        self.source_records: dict[str, dict[str, str]] = {}

    # -- environment ---------------------------------------------------------------------------------------------
    def _msvc_first_env(self, deps_prefix: Path) -> dict[str, str]:
        """PATH: MSVC tools first (so ``link`` is MSVC's, not coreutils'), then MSYS2, then the rest."""
        env = os.environ.copy()
        cl = Path(shutil.which("cl") or "")
        msys_bin = self.msys2_root / "usr" / "bin"
        env["PATH"] = os.pathsep.join([str(cl.parent), str(msys_bin), env.get("PATH", "")])
        env["INCLUDE"] = os.pathsep.join([str(deps_prefix / "include"), env.get("INCLUDE", "")])
        env["LIB"] = os.pathsep.join([str(deps_prefix / "lib"), env.get("LIB", "")])
        # Only the pinned dependencies: LIBDIR replaces pkg-config's default search path (MSYS2's own .pc files).
        # zlib's CMake install puts zlib.pc in share/pkgconfig.
        pkg_dirs = ":".join(_msys_path(deps_prefix / sub / "pkgconfig") for sub in ("lib", "share"))
        env["PKG_CONFIG_PATH"] = pkg_dirs
        env["PKG_CONFIG_LIBDIR"] = pkg_dirs
        env["MSYSTEM"] = "MSYS"
        env["MSYS2_PATH_TYPE"] = "inherit"
        env["CHERE_INVOKING"] = "1"
        env["LC_ALL"] = "C"
        env["TZ"] = "UTC"
        return env

    def _bash(self, script: str, *, cwd: Path, log: Path, env: dict[str, str]) -> None:
        script_path = log.with_suffix(".sh")
        script_path.write_text("set -eu\n" + script + "\n", encoding="utf-8", newline="\n")
        _run([str(self.bash), "--noprofile", "--norc", _msys_path(script_path)], cwd=cwd, log=log, env=env)

    # -- dependencies --------------------------------------------------------------------------------------------
    def _dep_archive(self, name: str) -> Path:
        entry = self.deps[name]
        archive = _verified_archive(name, entry["source_url"], entry["source_sha256"], allow_unpinned=self.allow_unpinned)
        self.source_records[name] = {
            "version": entry["version"],
            "license": entry["license"],
            "source_url": entry["source_url"],
            "source_sha256": _sha256(archive),
        }
        return archive

    def build_dependencies(self, work: Path, deps_prefix: Path) -> None:
        wanted = [name for name, entry in self.deps.items() if self.profile in entry["used_by"]]
        deps_prefix.mkdir(parents=True, exist_ok=True)
        (deps_prefix / "include").mkdir(exist_ok=True)
        (deps_prefix / "lib" / "pkgconfig").mkdir(parents=True, exist_ok=True)
        env = self._msvc_first_env(deps_prefix)
        for name in wanted:
            source = _safe_extract(self._dep_archive(name), work / "deps-src")
            log = work / f"dep-{name}.log"
            if name == "nv-codec-headers":
                self._bash(f'make PREFIX="{_mixed(deps_prefix)}" install', cwd=source, log=log, env=env)
            elif name == "amf-headers":
                factories = sorted(source.rglob("core/Factory.h"))
                if not factories:
                    raise RuntimeError("AMF header archive has no core/Factory.h")
                amf_root = factories[0].parent.parent  # .../AMF (holds core/ and components/)
                target = deps_prefix / "include" / "AMF"
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(amf_root, target)
            elif name in ("libvpl", "zlib"):
                self._cmake(name, source, work, deps_prefix, env)
            else:
                raise RuntimeError(f"no build recipe for dependency {name}")

    def _cmake(self, name: str, source: Path, work: Path, deps_prefix: Path, env: dict[str, str]) -> None:
        build = work / f"build-{name}"
        common = [
            "-G", "Ninja",
            "-DCMAKE_BUILD_TYPE=Release",
            "-DBUILD_SHARED_LIBS=OFF",
            f"-DCMAKE_MSVC_RUNTIME_LIBRARY={self.crt}",
            "-DCMAKE_POLICY_DEFAULT_CMP0091=NEW",
            "-DCMAKE_POLICY_VERSION_MINIMUM=3.5",
            "-DCMAKE_C_COMPILER=cl",
            "-DCMAKE_CXX_COMPILER=cl",
            f"-DCMAKE_INSTALL_PREFIX={_mixed(deps_prefix)}",
        ]
        if name == "libvpl":
            common += ["-DBUILD_TESTS=OFF", "-DBUILD_EXAMPLES=OFF", "-DINSTALL_EXAMPLES=OFF", "-DBUILD_TOOLS=OFF"]
        else:
            common += ["-DZLIB_BUILD_EXAMPLES=OFF"]
        native_env = os.environ.copy()
        native_env["LC_ALL"] = "C"
        _run(["cmake", "-S", str(source), "-B", str(build), *common], cwd=work, log=work / f"cmake-{name}.log", env=native_env)
        _run(["cmake", "--build", str(build), "--parallel", str(self.jobs)], cwd=work, log=work / f"make-{name}.log", env=native_env)
        _run(["cmake", "--install", str(build)], cwd=work, log=work / f"install-{name}.log", env=native_env)
        if name == "libvpl":
            # The static dispatcher calls registry (advapi32) and COM (ole32) functions; its pkg-config file does not
            # list them, so FFmpeg's static link test would fail.  Add them as private libraries.
            pc = deps_prefix / "lib" / "pkgconfig" / "vpl.pc"
            text = pc.read_text(encoding="utf-8")
            lines = [line for line in text.splitlines() if not line.startswith("Libs.private:")]
            private = [line for line in text.splitlines() if line.startswith("Libs.private:")]
            existing = private[0].split(":", 1)[1].strip() if private else ""
            lines.append(f"Libs.private: {existing} -ladvapi32 -lole32".replace("  ", " "))
            pc.write_text("\n".join(lines) + "\n", encoding="utf-8")
        if name == "zlib":
            # FFmpeg's MSVC toolchain turns "-lz" into "zlib.lib" (compat/windows mslink naming).  zlib's CMake installs
            # zlib.lib as the import library of zlib1.dll: replace it with the static library so nothing needs the DLL.
            static = deps_prefix / "lib" / "zlibstatic.lib"
            if not static.is_file():
                raise RuntimeError("zlib build did not produce zlibstatic.lib")
            shutil.copyfile(static, deps_prefix / "lib" / "zlib.lib")
            for dll in (deps_prefix / "bin").glob("zlib*.dll") if (deps_prefix / "bin").is_dir() else ():
                dll.unlink()
            # zconf.h tests "#ifdef HAVE_UNISTD_H" (meant for zlib's own ./configure).  FFmpeg's config.h defines
            # HAVE_UNISTD_H as 0 on MSVC, so the #ifdef is true and zconf.h includes <unistd.h>, which MSVC lacks.
            # MSVC has no unistd.h in any case: make that one test false.
            zconf = deps_prefix / "include" / "zconf.h"
            header = zconf.read_text(encoding="utf-8")
            marker = "#ifdef HAVE_UNISTD_H"
            if header.count(marker) != 1:
                raise RuntimeError(f"unexpected zconf.h: {header.count(marker)} occurrences of {marker!r}")
            zconf.write_text(header.replace(marker, "#if 0 /* MSVC: no unistd.h (was: #ifdef HAVE_UNISTD_H) */"),
                             encoding="utf-8")

    # -- FFmpeg --------------------------------------------------------------------------------------------------
    def build(self) -> dict[str, object]:
        _check_windows()
        ffmpeg_archive = _verified_archive(
            f"ffmpeg-{self.manifest['ffmpeg_version']}", str(self.manifest_source_url()),
            str(self.manifest["source_sha256"]), allow_unpinned=False,
        )
        epoch = _source_date_epoch(ffmpeg_archive)
        output = Path(self.config["output"])
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=f"ffmpeg-win-{self.profile}-", dir=WORK_ROOT) as temp, \
                _neutral_drive(Path(temp)) as work:
            deps_prefix = work / f"deps-{self.prefix_tag}"
            self.build_dependencies(work, deps_prefix)
            source = _safe_extract(ffmpeg_archive, work / "src")
            if (source / "VERSION").read_text(encoding="utf-8").strip() != str(self.manifest["ffmpeg_version"]):
                raise RuntimeError("FFmpeg source tree version differs from the pinned release")
            env = self._msvc_first_env(deps_prefix)
            env["SOURCE_DATE_EPOCH"] = str(epoch)
            stage = work / "stage"
            arguments = " ".join(_shell_quote(arg) for arg in self.manifest["configure_arguments"])
            self._bash(
                "which cl link nasm make pkg-config\n"
                f"if ! ./configure {arguments} > configure.out 2>&1; then "
                "tail -n 60 ffbuild/config.log; tail -n 20 configure.out; "
                # Diagnostics for the pinned dependencies as configure saw them (printed last: the log tail shows them).
                "echo '=== pkg-config'; ls -la \"${PKG_CONFIG_LIBDIR%%:*}\" || true; "
                "for pc in $(pkg-config --list-all 2>/dev/null | cut -d' ' -f1); do "
                "echo \"pkg-config $pc: $(pkg-config --cflags --libs --static $pc 2>&1)\"; done; "
                # A library 'requested but not found': print its own checks, not only the end of config.log.
                "for lib in $(grep -ho '[A-Za-z0-9_]* requested but not found' configure.out ffbuild/config.log | cut -d' ' -f1 | sort -u); do "
                "echo \"=== config.log checks for $lib\"; "
                "grep -n -A60 -E \"^(check_pkg_config|require_pkg_config|check_lib|require) $lib \" ffbuild/config.log | head -n 200; done; "
                "exit 1; fi\n"
                "cat configure.out",
                cwd=source, log=work / "configure.log", env=env,
            )
            self._bash(f"make -j{self.jobs}", cwd=source, log=work / "make.log", env=env)
            self._bash(f'make DESTDIR="{_mixed(stage)}" install', cwd=source, log=work / "install.log", env=env)
            installed = stage / "usr" / "local"
            if self.profile == "cli":
                bin_dir = output / "bin"
                bin_dir.mkdir(parents=True, exist_ok=True)
                for exe in ("ffmpeg.exe", "ffprobe.exe"):
                    staged = installed / "bin" / exe
                    if not staged.is_file():
                        raise RuntimeError(f"build did not create {staged}")
                    shutil.copy2(staged, bin_dir / exe)
            else:
                prefix = output / "prefix"
                if prefix.exists():
                    shutil.rmtree(prefix)
                shutil.copytree(installed, prefix)
                # FFmpeg's win32/win64 install rule puts each import library (avcodec.lib, ...) next to its DLL in bin/
                # (SLIB_INSTALL_EXTRA_SHLIB); compilers and PyAV's setup.py look for import libraries in lib/.
                (prefix / "lib").mkdir(exist_ok=True)
                for library in PYAV_LIBRARIES:
                    implib = prefix / "bin" / f"{library}.lib"
                    if implib.is_file():
                        shutil.move(str(implib), str(prefix / "lib" / implib.name))
            shutil.copy2(source / "COPYING.LGPLv2.1", work / "COPYING.LGPLv2.1")
            self._copy_licenses(source)
            shipped = sorted((output / "bin").glob("*.exe")) if self.profile == "cli" else \
                sorted((output / "prefix" / "bin").glob("*.dll"))
            _check_no_build_paths(shipped, _build_path_markers(Path(temp), CACHE))
        return self.audit(epoch)

    def manifest_source_url(self) -> str:
        if "source_url" in self.manifest:
            return str(self.manifest["source_url"])
        base = json.loads(PROFILES["cli"]["manifest"].read_text(encoding="utf-8"))  # type: ignore[union-attr]
        return str(base["source_url"])

    def _copy_licenses(self, source: Path) -> None:
        destination = FFMPEG_ROOT / "LICENSES"
        destination.mkdir(parents=True, exist_ok=True)
        for name, target in (("LICENSE.md", "FFmpeg-LICENSE.md"), ("COPYING.LGPLv2.1", "COPYING.LGPLv2.1")):
            shutil.copyfile(source / name, destination / target)

    # -- audit ---------------------------------------------------------------------------------------------------
    def audit(self, epoch: int) -> dict[str, object]:
        sys.path.insert(0, str(ROOT / "src"))
        from trdrop.packaging_windows import pe_dependencies, pe_machine

        info_dir = Path(self.config["build_info"])
        info_dir.mkdir(parents=True, exist_ok=True)
        output = Path(self.config["output"])
        report: dict[str, object] = {
            "built_at_utc": datetime.now(timezone.utc).isoformat(),
            "build_date_is_informational": True,
            "profile": self.profile,
            "source_date_epoch": epoch,
            "ffmpeg_version": self.manifest["ffmpeg_version"],
            "source_sha256": self.manifest["source_sha256"],
            "configure_arguments": self.manifest["configure_arguments"],
            "build_dependencies": self.source_records,
            "toolchain": _toolchain(),
            "manifest_sha256": _sha256(Path(self.config["manifest"])),
            "deps_sha256": _sha256(DEPS_PATH),
        }
        if self.profile == "cli":
            from trdrop.export.ffmpeg_backend import inspect_ffmpeg_binary

            ffmpeg = output / "bin" / "ffmpeg.exe"
            ffprobe = output / "bin" / "ffprobe.exe"
            info = inspect_ffmpeg_binary(ffmpeg, manifest=self.manifest)
            for binary in (ffmpeg, ffprobe):
                if pe_machine(binary) != "x86_64":
                    raise RuntimeError(f"{binary.name} is not an x64 PE image")
                forbidden = [d for d in pe_dependencies(binary) if d.lower().startswith(("av", "sw", "postproc", "vcruntime", "msvcp"))]
                if forbidden:
                    raise RuntimeError(f"{binary.name} is not self-contained; it imports {forbidden}")
            probe = subprocess.run([str(ffprobe), "-version"], capture_output=True, text=True, check=False)
            if probe.returncode or not probe.stdout.startswith(f"ffprobe version {self.manifest['ffmpeg_version']}"):
                raise RuntimeError("ffprobe version does not match the pinned FFmpeg build")
            for name, value in (
                ("ffmpeg-version.txt", info.version_output),
                ("ffmpeg-buildconf.txt", info.buildconf_output),
                ("ffmpeg-encoders.txt", info.encoders_output),
                ("ffmpeg-decoders.txt", info.decoders_output),
                ("ffmpeg-muxers.txt", info.muxers_output),
                ("ffmpeg-demuxers.txt", info.demuxers_output),
                ("ffmpeg-filters.txt", info.filters_output),
                ("ffprobe-version.txt", probe.stdout),
            ):
                (info_dir / name).write_text(value, encoding="utf-8")
            report.update({
                "license_mode": info.license_mode,
                "architecture": info.architecture,
                "binary_imports": {b.name: pe_dependencies(b) for b in (ffmpeg, ffprobe)},
                "enabled_encoders": sorted(info.encoders),
                "enabled_decoders": sorted(info.decoders),
                "enabled_muxers": sorted(info.muxers),
                "enabled_demuxers": sorted(info.demuxers),
                "enabled_filters": sorted(info.filters),
            })
        else:
            prefix = output / "prefix"
            dlls = sorted(p.name for p in (prefix / "bin").glob("*.dll"))
            for library in PYAV_LIBRARIES:
                if not any(name.lower().startswith(library + "-") for name in dlls):
                    raise RuntimeError(f"shared build lacks {library}-*.dll")
                if not (prefix / "lib" / f"{library}.lib").is_file():
                    raise RuntimeError(f"shared build lacks the import library {library}.lib")
            imports = {name: pe_dependencies(prefix / "bin" / name) for name in dlls}
            for name, deps in imports.items():
                if pe_machine(prefix / "bin" / name) != "x86_64":
                    raise RuntimeError(f"{name} is not an x64 PE image")
                strange = [d for d in deps if d.lower().startswith(("libx264", "libx265", "libsvt", "zlib", "libvpl"))]
                if strange:
                    raise RuntimeError(f"{name} imports unexpected DLLs {strange}")
            config_h = (prefix / "include" / "libavutil" / "avconfig.h")
            if not config_h.is_file():
                raise RuntimeError("shared build lacks headers")
            license_text, configuration = _ffmpeg_dll_license(prefix)
            if license_text != "LGPL version 2.1 or later":
                raise RuntimeError(f"shared FFmpeg reports licence {license_text!r}")
            import shlex

            if shlex.split(configuration) != list(map(str, self.manifest["configure_arguments"])):
                raise RuntimeError(f"avcodec_configuration() differs from the profile: {configuration}")
            report["avcodec_configuration"] = configuration
            report.update({"license_mode": "LGPL-2.1-or-later", "architecture": "x86_64", "dlls": dlls, "dll_imports": imports,
                           "avcodec_license": license_text})
        report["audit"] = "passed"
        (info_dir / "configure-command.txt").write_text(
            "./configure " + " ".join(map(str, self.manifest["configure_arguments"])) + "\n", encoding="utf-8")
        (info_dir / "audit-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report


def _ffmpeg_dll_license(prefix: Path) -> tuple[str, str]:
    import ctypes

    bin_dir = prefix / "bin"
    handle = os.add_dll_directory(str(bin_dir))  # type: ignore[attr-defined]
    try:
        avutil = next(bin_dir.glob("avutil-*.dll"))
        avcodec = next(bin_dir.glob("avcodec-*.dll"))
        ctypes.WinDLL(str(avutil))  # type: ignore[attr-defined]
        library = ctypes.WinDLL(str(avcodec))  # type: ignore[attr-defined]
        library.avcodec_license.restype = ctypes.c_char_p
        library.avcodec_configuration.restype = ctypes.c_char_p
        return library.avcodec_license().decode("ascii"), library.avcodec_configuration().decode("utf-8")
    finally:
        handle.close()


def _shell_quote(value: str) -> str:
    if value and all(ch.isalnum() or ch in "-_=,./+:" for ch in value):
        return value
    return "'" + value.replace("'", "'\\''") + "'"


def _toolchain() -> dict[str, str]:
    records: dict[str, str] = {"windows": platform.platform(), "python": sys.version.split()[0]}
    for key in ("VCToolsVersion", "WindowsSDKVersion", "VSCMD_VER"):
        if os.environ.get(key):
            records[key] = os.environ[key].strip("\\")
    for name, command in (("cmake", ["cmake", "--version"]), ("ninja", ["ninja", "--version"])):
        try:
            records[name] = subprocess.run(command, capture_output=True, text=True, check=False).stdout.splitlines()[0]
        except (OSError, IndexError):
            records[name] = "unavailable"
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--profile", choices=sorted(PROFILES), required=True)
    parser.add_argument("--msys2-root", type=Path, default=Path(os.environ.get("MSYS2_ROOT", r"C:\msys64")))
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--allow-unpinned-deps", action="store_true",
                        help="accept dependencies without a pinned SHA-256 (prints the computed value; bootstrap only)")
    args = parser.parse_args()
    builder = Builder(args.profile, msys2_root=args.msys2_root, jobs=max(1, args.jobs), allow_unpinned=args.allow_unpinned_deps)
    report = builder.build()
    print(json.dumps({k: report[k] for k in ("profile", "ffmpeg_version", "license_mode", "architecture", "audit")}))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, tarfile.TarError, ValueError) as error:
        print(f"Windows FFmpeg build failed: {error}", file=sys.stderr)
        raise SystemExit(2)
