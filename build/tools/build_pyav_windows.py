#!/usr/bin/env python3
"""Build PyAV 18.1.0 from source against the project-owned Windows FFmpeg 9.0.2 shared LGPL profile.

Windows counterpart of ``tools/build_pyav_runtime.sh``.  Inputs:

* the pinned PyAV sdist (``third_party/pyav/manifest.json``, fetched and SHA-256 verified),
* the shared FFmpeg built by ``tools/build_ffmpeg_windows.py --profile pyav``
  (``third_party/ffmpeg/build/windows-x64-pyav/prefix``) whose audit report must have passed.

Steps: build a wheel with MSVC (PyAV's ``setup.py`` takes headers and import libraries from ``INCLUDE`` / ``LIB`` on
Windows), remove the binary ``av`` wheel completely (its FFmpeg 8.1.2 is GPL and must never be packaged), install the
source-built wheel, copy the FFmpeg DLLs next to ``av/_core.pyd`` and audit the result.

The DLLs go into ``site-packages/av`` itself: ``av/__init__.py`` always imports ``av._core`` first, the loader finds
its FFmpeg DLLs in the extension's own directory, and every later PyAV extension links the same module names, which
Windows resolves to the already loaded DLLs.  PyInstaller then sees the DLLs as ordinary package binaries.

Must run inside an MSVC x64 developer environment (``cl`` on PATH), from the project virtual environment with the
``packaging`` extra installed (Cython, setuptools, wheel, pip).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from trdrop.packaging_windows import pe_dependencies, pe_machine  # noqa: E402

PYAV_MANIFEST = ROOT / "third_party/pyav/manifest.json"
FFMPEG_PROFILE = ROOT / "third_party/ffmpeg/pyav-profile.windows-x64.json"
FFMPEG_PREFIX = ROOT / "third_party/ffmpeg/build/windows-x64-pyav/prefix"
FFMPEG_AUDIT = ROOT / "third_party/ffmpeg/build-info/windows-x64-pyav/audit-report.json"
WORK_ROOT = ROOT / "third_party/pyav/.work"
REPORT_DIR = ROOT / "third_party/pyav/build-info/windows-x64"

REQUIRED_LIBRARIES = ("avcodec", "avdevice", "avfilter", "avformat", "avutil", "swresample", "swscale")
FORBIDDEN_NAMES = ("libx264", "libx265", "x264", "x265")
FORBIDDEN_FLAGS = ("--enable-gpl", "--enable-nonfree", "--enable-version3", "--enable-libx264", "--enable-libx265")
REQUIRED_FORMAT_CAPABILITIES = {"avi": (True, True), "matroska": (True, True), "mov": (True, True), "mp4": (False, True)}
# DLLs every MSVC build may import: Windows API sets, the system libraries and the dynamic CRT (VCRUNTIME / UCRT).
# The static Intel libvpl dispatcher inside avcodec / avutil is C++ and imports the Visual C++ runtime (MSVCP140*);
# scripts/build_windows.py bundles that runtime from the build toolchain's redistributable folder.
SYSTEM_DLL_PREFIXES = ("api-ms-win-", "ext-ms-win-", "msvcp140", "concrt140")
SYSTEM_DLLS = {
    "advapi32.dll", "bcrypt.dll", "cfgmgr32.dll", "d3d11.dll", "dxgi.dll", "gdi32.dll", "kernel32.dll", "msvcrt.dll",
    "ntdll.dll", "ole32.dll", "oleaut32.dll", "psapi.dll", "setupapi.dll", "shell32.dll", "shlwapi.dll", "user32.dll",
    "vcruntime140.dll", "vcruntime140_1.dll", "ucrtbase.dll", "ws2_32.dll", "dxva2.dll", "secur32.dll",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _run(command: list[str], *, env: dict[str, str] | None = None, cwd: Path | None = None) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True, env=env, cwd=cwd)


def _check_inputs() -> dict[str, object]:
    if sys.platform != "win32":
        raise SystemExit("tools/build_pyav_windows.py builds the Windows PyAV runtime and must run on Windows")
    if shutil.which("cl") is None:
        raise SystemExit("MSVC 'cl' is not on PATH; run inside an x64 developer environment")
    if not FFMPEG_AUDIT.is_file():
        raise SystemExit(f"missing FFmpeg PyAV-profile audit: {FFMPEG_AUDIT} (run tools/build_ffmpeg_windows.py --profile pyav)")
    report = json.loads(FFMPEG_AUDIT.read_text(encoding="utf-8"))
    profile = json.loads(FFMPEG_PROFILE.read_text(encoding="utf-8"))
    if report.get("audit") != "passed" or report.get("ffmpeg_version") != profile["ffmpeg_version"]:
        raise SystemExit(f"FFmpeg PyAV-profile audit has not passed: {FFMPEG_AUDIT}")
    if report.get("architecture") != "x86_64":
        raise SystemExit(f"FFmpeg PyAV-profile audit is for {report.get('architecture')}, not x86_64")
    for sub in ("bin", "lib", "include"):
        if not (FFMPEG_PREFIX / sub).is_dir():
            raise SystemExit(f"FFmpeg PyAV prefix lacks {sub}/: {FFMPEG_PREFIX}")
    return report


def _sdist() -> tuple[Path, dict[str, str]]:
    manifest = json.loads(PYAV_MANIFEST.read_text(encoding="utf-8"))
    archive = ROOT / manifest["source_archive"]
    _run([sys.executable, str(ROOT / "tools/fetch_pyav_source.py"), "--archive", str(archive)])
    if _sha256(archive) != manifest["source_sha256"]:
        raise SystemExit(f"PyAV source SHA-256 mismatch for {archive}")
    return archive, manifest


def _build_wheel(archive: Path, work: Path) -> Path:
    env = os.environ.copy()
    env["INCLUDE"] = os.pathsep.join(filter(None, [str(FFMPEG_PREFIX / "include"), env.get("INCLUDE", "")]))
    env["LIB"] = os.pathsep.join(filter(None, [str(FFMPEG_PREFIX / "lib"), env.get("LIB", "")]))
    env["DISTUTILS_USE_SDK"] = "1"  # use the activated MSVC environment as is
    env["MSSdk"] = "1"
    env["SOURCE_DATE_EPOCH"] = env.get("SOURCE_DATE_EPOCH", "1767225600")
    dist = work / "dist"
    _run([sys.executable, "-m", "pip", "wheel", "--no-deps", "--no-build-isolation", "--no-cache-dir",
          "--disable-pip-version-check", "-w", str(dist), str(archive)], env=env, cwd=work)
    wheels = sorted(dist.glob("av-*.whl"))
    if len(wheels) != 1:
        raise SystemExit(f"expected one PyAV wheel, found {[w.name for w in wheels]}")
    return wheels[0]


def _install(wheel: Path, site_packages: Path) -> list[str]:
    # Remove the binary wheel completely so stale GPL-built FFmpeg DLLs (av.libs) cannot survive.
    _run([sys.executable, "-m", "pip", "uninstall", "-y", "--disable-pip-version-check", "av"])
    for leftover in [site_packages / "av", site_packages / "av.libs", *site_packages.glob("av-*.dist-info")]:
        if leftover.exists():
            raise SystemExit(f"binary PyAV leftover survived the uninstall: {leftover}")
    _run([sys.executable, "-m", "pip", "install", "--no-deps", "--no-cache-dir", "--force-reinstall",
          "--disable-pip-version-check", str(wheel)])
    package = site_packages / "av"
    copied = []
    for dll in sorted((FFMPEG_PREFIX / "bin").glob("*.dll")):
        shutil.copy2(dll, package / dll.name)
        copied.append(dll.name)
    return copied


def audit(site_packages: Path, expected_version: str, expected_ffmpeg: str) -> dict[str, object]:
    package = site_packages / "av"
    dlls = sorted(p for p in package.glob("*.dll") if p.is_file())
    dll_names = {p.name.lower() for p in dlls}
    missing = [lib for lib in REQUIRED_LIBRARIES if not any(n.startswith(lib + "-") for n in dll_names)]
    if missing:
        raise RuntimeError(f"missing project-owned FFmpeg DLLs in {package}: {missing}")
    extensions = sorted(package.rglob("*.pyd"))
    if not extensions:
        raise RuntimeError("no PyAV extension modules were found")
    if (site_packages / "av.libs").exists():
        raise RuntimeError("binary-wheel av.libs directory is present")
    native: list[dict[str, object]] = []
    external: list[dict[str, str]] = []
    forbidden_links: list[dict[str, str]] = []
    for binary in [*extensions, *dlls]:
        machine = pe_machine(binary)
        if machine != "x86_64":
            raise RuntimeError(f"unexpected architecture for {binary}: {machine}")
        dependencies = pe_dependencies(binary)
        for dependency in dependencies:
            low = dependency.lower()
            if any(name in low for name in FORBIDDEN_NAMES):
                forbidden_links.append({"binary": binary.name, "dependency": dependency})
            if low in dll_names or low in SYSTEM_DLLS or low.startswith(SYSTEM_DLL_PREFIXES):
                continue
            if low.startswith("python3") and low.endswith(".dll"):
                continue
            external.append({"binary": binary.name, "dependency": dependency})
        native.append({"path": str(binary.relative_to(site_packages)).replace("\\", "/"), "architecture": machine,
                       "dependencies": dependencies})
    if external or forbidden_links:
        raise RuntimeError(f"PyAV native dependency audit failed: external={external}, forbidden={forbidden_links}")

    # Import from a clean interpreter so this audit sees exactly what the application will load.
    probe = r"""
import json, av, av.format
caps = {}
for name in ("avi", "matroska", "mov", "mp4"):
    item = av.format.ContainerFormat(name)
    caps[name] = {"input": bool(item.is_input), "output": bool(item.is_output)} if name in av.formats_available else None
import ctypes, pathlib
pkg = pathlib.Path(av.__file__).resolve().parent
avcodec = ctypes.WinDLL(str(next(pkg.glob("avcodec-*.dll"))))
avcodec.avcodec_configuration.restype = ctypes.c_char_p
avcodec.avcodec_license.restype = ctypes.c_char_p
avutil = ctypes.WinDLL(str(next(pkg.glob("avutil-*.dll"))))
avutil.av_version_info.restype = ctypes.c_char_p
print(json.dumps({
    "version": av.__version__, "file": av.__file__, "caps": caps,
    "codecs": sorted(av.codecs_available),
    "library_versions": {k: list(v) for k, v in av.library_versions.items()},
    "configuration": avcodec.avcodec_configuration().decode("utf-8", "replace"),
    "license": avcodec.avcodec_license().decode("ascii", "replace"),
    "ffmpeg": avutil.av_version_info().decode("ascii", "replace"),
}))
"""
    env = {k: v for k, v in os.environ.items() if k.upper() != "PATH"}
    env["PATH"] = os.environ.get("SystemRoot", r"C:\Windows") + r"\System32"
    output = subprocess.run([sys.executable, "-I", "-c", probe], check=True, capture_output=True, text=True, env=env)
    info = json.loads(output.stdout.strip().splitlines()[-1])
    if Path(info["file"]).resolve().parent != package.resolve():
        raise RuntimeError(f"imported PyAV from {info['file']}, not {package}")
    if info["version"] != expected_version:
        raise RuntimeError(f"PyAV version {info['version']} != expected {expected_version}")
    if info["ffmpeg"] != expected_ffmpeg:
        raise RuntimeError(f"PyAV FFmpeg version {info['ffmpeg']} != expected {expected_ffmpeg}")
    if info["license"] != "LGPL version 2.1 or later":
        raise RuntimeError(f"PyAV FFmpeg reports licence {info['license']!r}")
    for name, (needs_input, needs_output) in REQUIRED_FORMAT_CAPABILITIES.items():
        caps = info["caps"][name]
        if caps is None or (needs_input and not caps["input"]) or (needs_output and not caps["output"]):
            raise RuntimeError(f"PyAV container {name} has wrong capabilities: {caps}")
    forbidden_flags = [flag for flag in FORBIDDEN_FLAGS if flag in info["configuration"]]
    forbidden_codecs = [codec for codec in info["codecs"] if codec in ("libx264", "libx265", "libsvtav1")]
    forbidden_files = sorted(str(p.relative_to(package)) for p in package.rglob("*")
                             if p.is_file() and any(name in p.name.lower() for name in FORBIDDEN_NAMES))
    if forbidden_flags or forbidden_codecs or forbidden_files:
        raise RuntimeError(f"PyAV contains a forbidden codec build: flags={forbidden_flags}, codecs={forbidden_codecs}, "
                           f"files={forbidden_files}")
    return {
        "status": "passed",
        "platform": "windows-x64",
        "pyav_version": info["version"],
        "ffmpeg_version": info["ffmpeg"],
        "ffmpeg_configuration": info["configuration"],
        "avcodec_license": info["license"],
        "license_mode": "LGPL-2.1-or-later FFmpeg shared libraries; separate from FFmpeg CLI",
        "architecture": "x86_64",
        "library_versions": info["library_versions"],
        "extension_module_count": len(extensions),
        "shared_library_count": len(dlls),
        "shared_libraries": [p.name for p in dlls],
        "required_format_capabilities": info["caps"],
        "forbidden_configuration_flags": forbidden_flags,
        "forbidden_codec_registry_entries": forbidden_codecs,
        "libx264_libx265_file_presence": forbidden_files,
        "libx264_libx265_linked_dependencies": forbidden_links,
        "external_dependencies": external,
        "native_binaries": native,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--site-packages", type=Path, default=Path(sysconfig.get_paths()["purelib"]))
    parser.add_argument("--audit-only", action="store_true", help="audit the installed PyAV without rebuilding")
    args = parser.parse_args()
    site_packages = args.site_packages.resolve()
    manifest = json.loads(PYAV_MANIFEST.read_text(encoding="utf-8"))
    ffmpeg_report = _check_inputs()
    build_info: dict[str, object] = {}
    if not args.audit_only:
        archive, manifest = _sdist()
        WORK_ROOT.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="pyav-win-", dir=WORK_ROOT) as temp:
            wheel = _build_wheel(archive, Path(temp))
            build_info = {"wheel": wheel.name, "wheel_sha256": _sha256(wheel)}
            copied = _install(wheel, site_packages)
        build_info.update({
            "source_archive": archive.name,
            "source_sha256": manifest["source_sha256"],
            "ffmpeg_profile_sha256": _sha256(FFMPEG_PROFILE),
            "ffmpeg_audit_sha256": _sha256(FFMPEG_AUDIT),
            "ffmpeg_dlls": copied,
            "python": sys.version.split()[0],
            "ffmpeg_audit_profile": ffmpeg_report.get("profile"),
        })
    try:
        report = audit(site_packages, manifest["version"], "9.0.2")
    except Exception as error:  # noqa: BLE001 - the message is the audit result
        print(f"PyAV runtime audit failed: {error}", file=sys.stderr)
        return 2
    report["build"] = build_info
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    (REPORT_DIR / "audit-report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k not in ("native_binaries", "ffmpeg_configuration")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
