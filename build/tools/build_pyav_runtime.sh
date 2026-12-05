#!/bin/sh
set -eu

PROJECT_ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$PROJECT_ROOT"

PYTHON=${TRDROP_BUILD_PYTHON:-"$PROJECT_ROOT/.venv/bin/python"}
if [ ! -x "$PYTHON" ]; then
    echo "Prepared build Python is required at $PYTHON." >&2
    exit 1
fi
for module in Cython wheel; do
    if ! "$PYTHON" -c "import $module" >/dev/null 2>&1; then
        echo "Missing PyAV source-build tool: $module. Install the packaging build requirements first." >&2
        exit 1
    fi
done

FFMPEG_ROOT="$PROJECT_ROOT/third_party/ffmpeg"
FFMPEG_SOURCE="$FFMPEG_ROOT/.cache/ffmpeg-9.0.2.tar.xz"
PYAV_FFMPEG_ROOT="$FFMPEG_ROOT/build/macos-arm64-pyav"
PYAV_FFMPEG_BUILD_INFO="$FFMPEG_ROOT/build-info/macos-arm64-pyav"
PYAV_FFMPEG_PREFIX="$PYAV_FFMPEG_ROOT/prefix/usr/local"
PYAV_ARCHIVE="$PROJECT_ROOT/third_party/pyav/.cache/av-18.1.0.tar.gz"
PYAV_SITE_PACKAGES=$("$PYTHON" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
PKG_PREFIX_PARENT=$(mktemp -d /private/tmp/trdrop-pyav-pkg.XXXXXX)
PKG_PREFIX="$PKG_PREFIX_PARENT/usr-local"
ln -s "$PYAV_FFMPEG_PREFIX" "$PKG_PREFIX"
trap 'rm -rf "$PKG_PREFIX_PARENT"' EXIT HUP INT TERM

"$PYTHON" tools/fetch_pyav_source.py --verify-only --archive "$PYAV_ARCHIVE"
# The audit report is tracked, the libraries are not: a clean checkout has a passing report and nothing built.
if [ "${TRDROP_REBUILD_PYAV_FFMPEG:-0}" = "1" ] || [ ! -f "$PYAV_FFMPEG_PREFIX/lib/libavcodec.dylib" ] || ! "$PYTHON" - \
    "$PYAV_FFMPEG_BUILD_INFO/audit-report.json" "$PROJECT_ROOT" "$FFMPEG_SOURCE" \
    "$PROJECT_ROOT/third_party/ffmpeg/pyav-profile.json" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

report_path, root, source_path, profile_path = map(Path, sys.argv[1:])
if not report_path.is_file():
    raise SystemExit(1)
report = json.loads(report_path.read_text(encoding="utf-8"))
profile_hash = hashlib.sha256(profile_path.read_bytes()).hexdigest()
source_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()
if (
    report.get("audit") != "passed"
    or report.get("ffmpeg_version") != "9.0.2"
    or report.get("architecture") != "arm64"
    or report.get("profile_sha256") != profile_hash
    or report.get("source_sha256") != source_hash
    or report.get("active_forbidden_features")
):
    raise SystemExit(1)
PY
then
    "$PYTHON" tools/build_pyav_ffmpeg.py --source-archive "$FFMPEG_SOURCE"
fi

# Remove the binary wheel completely so stale GPL-built dylibs cannot survive.
"$PYTHON" -m pip uninstall -y av
PKG_CONFIG="$PROJECT_ROOT/tools/pkg-config-pyav" \
TRDROP_PYAV_FFMPEG_PREFIX="$PKG_PREFIX" \
CFLAGS="-arch arm64 -mmacosx-version-min=15.0 -fPIC" \
LDFLAGS="-arch arm64 -mmacosx-version-min=15.0 -Wl,-no_adhoc_codesign" \
"$PYTHON" -m pip install \
    --no-deps \
    --no-build-isolation \
    --no-cache-dir \
    --force-reinstall \
    "$PYAV_ARCHIVE"

"$PYTHON" tools/relocate_pyav_macos.py \
    --prefix "$PYAV_FFMPEG_PREFIX" \
    --site-packages "$PYAV_SITE_PACKAGES" \
    --report "$PROJECT_ROOT/third_party/pyav/build-info/relocation-report.json"
"$PYTHON" tools/audit_pyav_runtime.py \
    --site-packages "$PYAV_SITE_PACKAGES" \
    --expected-version 18.1.0 \
    --expected-ffmpeg 9.0.2 \
    --output "$PROJECT_ROOT/third_party/pyav/build-info/audit-report.json"
