#!/usr/bin/env python3
"""Fetch the pinned PyAV source archive and verify its published SHA-256."""

from __future__ import annotations

import hashlib
import argparse
import json
import shutil
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "third_party/pyav/manifest.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    archive = args.archive or (ROOT / manifest["source_archive"])
    archive = archive.resolve()
    expected = manifest["source_sha256"]
    if not archive.is_file() and args.verify_only:
        raise SystemExit(f"pinned PyAV source archive is missing: {archive}")
    archive.parent.mkdir(parents=True, exist_ok=True)
    if not archive.is_file() or hashlib.sha256(archive.read_bytes()).hexdigest() != expected:
        if args.verify_only:
            raise SystemExit(f"PyAV source SHA-256 mismatch for {archive}")
        temporary = archive.with_suffix(archive.suffix + ".download")
        try:
            with urllib.request.urlopen(manifest["source_url"], timeout=60) as response:
                with temporary.open("wb") as target:
                    shutil.copyfileobj(response, target, length=1024 * 1024)
            actual = hashlib.sha256(temporary.read_bytes()).hexdigest()
            if actual != expected:
                raise SystemExit(f"PyAV source SHA-256 mismatch: expected {expected}, got {actual}")
            temporary.replace(archive)
        finally:
            temporary.unlink(missing_ok=True)
    print(f"Verified {archive} sha256={expected}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
