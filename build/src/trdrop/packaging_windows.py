"""Small, dependency-free PE (Windows executable / DLL) inspection for the Windows build audits.

The macOS tools use ``lipo`` / ``otool``; on Windows the same questions (which CPU, which DLLs does it load) are
answered by reading the PE headers directly.  Pure Python, so the audits also run on a Linux or macOS host against
copied files.
"""

from __future__ import annotations

import struct
from pathlib import Path

_MACHINES = {0x8664: "x86_64", 0xAA64: "arm64", 0x14C: "x86"}


class PEFormatError(ValueError):
    pass


class _PE:
    def __init__(self, data: bytes) -> None:
        self.data = data
        if data[:2] != b"MZ":
            raise PEFormatError("not an MZ executable")
        (pe_offset,) = struct.unpack_from("<I", data, 0x3C)
        if data[pe_offset:pe_offset + 4] != b"PE\0\0":
            raise PEFormatError("missing PE signature")
        coff = pe_offset + 4
        self.machine, sections, _, _, _, optional_size, self.characteristics = struct.unpack_from("<HHIIIHH", data, coff)
        optional = coff + 20
        (magic,) = struct.unpack_from("<H", data, optional)
        if magic == 0x20B:  # PE32+
            directories = optional + 112
        elif magic == 0x10B:  # PE32
            directories = optional + 96
        else:
            raise PEFormatError(f"unknown optional header magic 0x{magic:x}")
        (count,) = struct.unpack_from("<I", data, directories - 4)
        self.directories = [struct.unpack_from("<II", data, directories + 8 * i) for i in range(min(count, 16))]
        self.sections = []
        table = optional + optional_size
        for index in range(sections):
            entry = table + 40 * index
            virtual_size, virtual_address, raw_size, raw_pointer = struct.unpack_from("<IIII", data, entry + 8)
            self.sections.append((virtual_address, max(virtual_size, raw_size), raw_pointer))

    def offset(self, rva: int) -> int:
        for virtual_address, size, raw_pointer in self.sections:
            if virtual_address <= rva < virtual_address + size:
                return raw_pointer + rva - virtual_address
        raise PEFormatError(f"RVA 0x{rva:x} is outside every section")

    def string(self, rva: int) -> str:
        start = self.offset(rva)
        end = self.data.index(b"\0", start)
        return self.data[start:end].decode("ascii", errors="replace")

    def imports(self) -> list[str]:
        names: list[str] = []
        if len(self.directories) > 1 and self.directories[1][0]:
            position = self.offset(self.directories[1][0])
            while True:
                lookup, _, _, name_rva, thunk = struct.unpack_from("<IIIII", self.data, position)
                if not (lookup or name_rva or thunk):
                    break
                names.append(self.string(name_rva))
                position += 20
        if len(self.directories) > 13 and self.directories[13][0]:
            position = self.offset(self.directories[13][0])
            while True:
                attributes, name_rva, *_rest = struct.unpack_from("<IIIIIIII", self.data, position)
                if not name_rva:
                    break
                names.append(self.string(name_rva))
                position += 32
        return names

    def exports(self) -> list[str]:
        if not self.directories or not self.directories[0][0]:
            return []
        position = self.offset(self.directories[0][0])
        _flags, _stamp, _major, _minor, _name, _base, _functions, count, _addresses, names_rva, _ordinals = struct.unpack_from(
            "<IIHHIIIIIII", self.data, position)
        if not count:
            return []
        table = self.offset(names_rva)
        return [self.string(struct.unpack_from("<I", self.data, table + 4 * index)[0]) for index in range(count)]

    def rcdata(self, name: str) -> bytes | None:
        """Bytes of the RT_RCDATA resource called ``name`` (first language), or None."""
        if len(self.directories) <= 2 or not self.directories[2][0]:
            return None
        root = self.offset(self.directories[2][0])

        def entries(directory: int) -> list[tuple[int | str, int]]:
            named, numbered = struct.unpack_from("<HH", self.data, directory + 12)
            found: list[tuple[int | str, int]] = []
            for index in range(named + numbered):
                key, target = struct.unpack_from("<II", self.data, directory + 16 + 8 * index)
                if key & 0x80000000:
                    position = root + (key & 0x7FFFFFFF)
                    (length,) = struct.unpack_from("<H", self.data, position)
                    label: int | str = self.data[position + 2:position + 2 + 2 * length].decode("utf-16-le")
                else:
                    label = key
                found.append((label, target))
            return found

        for kind, kind_target in entries(root):
            if kind != 10 or not kind_target & 0x80000000:  # RT_RCDATA
                continue
            for label, label_target in entries(root + (kind_target & 0x7FFFFFFF)):
                if label != name or not label_target & 0x80000000:
                    continue
                languages = entries(root + (label_target & 0x7FFFFFFF))
                if not languages or languages[0][1] & 0x80000000:
                    return None
                rva, size = struct.unpack_from("<II", self.data, root + languages[0][1])
                start = self.offset(rva)
                return self.data[start:start + size]
        return None

    def debug_paths(self) -> list[str]:
        """Program database paths named by the CodeView entries of the debug directory."""
        if len(self.directories) <= 6 or not self.directories[6][0]:
            return []
        start, size = self.offset(self.directories[6][0]), self.directories[6][1]
        paths = []
        for position in range(start, start + size - 27, 28):
            kind, length, _address, pointer = struct.unpack_from("<IIII", self.data, position + 12)
            record = self.data[pointer:pointer + length]
            if kind == 2 and record[:4] == b"RSDS":
                paths.append(record[24:].split(b"\0", 1)[0].decode("utf-8", "replace"))
        return paths

    def section(self, name: str) -> bytes:
        """Raw bytes of the first section called ``name`` (e.g. ``.text``)."""
        coff = struct.unpack_from("<I", self.data, 0x3C)[0] + 4
        count = struct.unpack_from("<H", self.data, coff + 2)[0]
        optional_size = struct.unpack_from("<H", self.data, coff + 16)[0]
        table = coff + 20 + optional_size
        for index in range(count):
            entry = table + 40 * index
            if self.data[entry:entry + 8].rstrip(b"\0").decode("ascii", "replace") == name:
                raw_size, raw_pointer = struct.unpack_from("<II", self.data, entry + 16)
                return self.data[raw_pointer:raw_pointer + raw_size]
        raise PEFormatError(f"no {name} section")


def _read(path: Path | str) -> _PE:
    return _PE(Path(path).read_bytes())


def pe_machine(path: Path | str) -> str:
    """``x86_64``, ``arm64`` or ``x86`` (``unknown-0x....`` otherwise)."""
    machine = _read(path).machine
    return _MACHINES.get(machine, f"unknown-0x{machine:04x}")


def pe_dependencies(path: Path | str) -> list[str]:
    """DLL names from the import and delay-import tables, in table order (duplicates removed)."""
    seen: dict[str, None] = {}
    for name in _read(path).imports():
        seen.setdefault(name, None)
    return list(seen)


def is_pe(path: Path | str) -> bool:
    try:
        with Path(path).open("rb") as stream:
            return stream.read(2) == b"MZ"
    except OSError:
        return False


def pe_exports(path: Path | str) -> list[str]:
    """Names in the export table (empty for executables without exports)."""
    return _read(path).exports()


def pe_section(path: Path | str, name: str = ".text") -> bytes:
    return _read(path).section(name)


def pe_rcdata(path: Path | str, name: str) -> bytes | None:
    """The RT_RCDATA resource ``name`` (the legal notice of the native module is ``FTS_NOTICE``), or None."""
    return _read(path).rcdata(name)


def pe_debug_paths(path: Path | str) -> list[str]:
    """PDB paths recorded in the debug directory (a release build records the bare file name only)."""
    return _read(path).debug_paths()
