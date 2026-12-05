#!/usr/bin/env python3
"""Bundle project-built FFmpeg shared libraries beside PyAV's extensions."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
from pathlib import Path


def _run(*args: str) -> str:
    return subprocess.check_output(args, text=True)


def _dependencies(binary: Path) -> list[str]:
    return [
        line.strip().split(" (compatibility", 1)[0]
        for line in _run("/usr/bin/otool", "-L", str(binary)).splitlines()[1:]
    ]


def _rpaths(binary: Path) -> list[str]:
    output = _run("/usr/bin/otool", "-l", str(binary)).splitlines()
    paths: list[str] = []
    for index, line in enumerate(output):
        if line.strip() == "cmd LC_RPATH":
            for following in output[index + 1 : index + 4]:
                if following.strip().startswith("path "):
                    paths.append(following.strip().split(" (offset", 1)[0][5:])
                    break
    return paths


def _change_dependency(binary: Path, old: str, new: str) -> None:
    subprocess.run(["/usr/bin/install_name_tool", "-change", old, new, str(binary)], check=True)


def _add_rpath(binary: Path, rpath: str) -> None:
    if rpath not in _rpaths(binary):
        subprocess.run(["/usr/bin/install_name_tool", "-add_rpath", rpath, str(binary)], check=True)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def relocate(prefix: Path, package: Path) -> dict[str, object]:
    source_lib = (prefix / "lib").resolve()
    target_lib = package / "__dot__dylibs"
    target_lib.mkdir(parents=True, exist_ok=True)
    dylibs = sorted(path for path in source_lib.glob("*.dylib") if not path.is_symlink())
    if not dylibs:
        raise RuntimeError(f"no FFmpeg dylibs found in {source_lib}")
    copied_libraries: list[Path] = []
    for source in dylibs:
        install_name = _run("/usr/bin/otool", "-D", str(source)).splitlines()[1:]
        if not install_name or not install_name[0].startswith("@rpath/"):
            raise RuntimeError(f"FFmpeg library has an unexpected install id: {source.name}: {install_name}")
        target = target_lib / Path(install_name[0]).name
        shutil.copy2(source, target)
        copied_libraries.append(target)
        identifier = _run("/usr/bin/otool", "-D", str(target)).splitlines()[1:]
        if identifier and identifier[0] != f"@rpath/{target.name}":
            subprocess.run(["/usr/bin/install_name_tool", "-id", f"@rpath/{target.name}", str(target)], check=True)
        for dependency in _dependencies(target):
            if dependency.startswith(str(source_lib) + "/"):
                _change_dependency(target, dependency, f"@rpath/{Path(dependency).name}")
        _add_rpath(target, "@loader_path")

    extensions = sorted(package.rglob("*.so"))
    if not extensions:
        raise RuntimeError(f"no PyAV extension modules found in {package}")
    for extension in extensions:
        for dependency in _dependencies(extension):
            if dependency.startswith(str(source_lib) + "/"):
                _change_dependency(extension, dependency, f"@rpath/{Path(dependency).name}")
        relative = Path(__import__("os").path.relpath(target_lib, extension.parent)).as_posix()
        _add_rpath(extension, f"@loader_path/{relative}")

    for binary in [*extensions, *sorted(target_lib.glob("*.dylib"))]:
        archs = _run("/usr/bin/lipo", "-archs", str(binary)).split()
        if archs != ["arm64"]:
            raise RuntimeError(f"unexpected PyAV/FFmpeg architecture for {binary.name}: {archs}")
        for dependency in _dependencies(binary):
            if dependency.startswith(str(prefix)):
                raise RuntimeError(f"unrelocated PyAV dependency in {binary}: {dependency}")
            if dependency.startswith("@rpath/"):
                name = dependency.removeprefix("@rpath/")
                candidates = [target_lib / name]
                if not any(path.is_file() for path in candidates):
                    raise RuntimeError(f"unbundled FFmpeg dependency in {binary}: {dependency}")

    return {
        "status": "passed",
        "pyav_package": str(package),
        "shared_library_directory": str(target_lib),
        "extension_module_count": len(extensions),
        "shared_library_count": len(dylibs),
        "shared_libraries": [
            {"name": item.name, "sha256": _sha256(item)} for item in copied_libraries
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, required=True)
    parser.add_argument("--site-packages", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    package = (args.site_packages / "av").resolve()
    report = relocate(args.prefix.resolve(), package)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
