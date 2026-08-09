#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SITE_DIR="$ROOT_DIR/_site"
PYTHON_BIN="$(command -v python3 || command -v python)"

rm -rf "$SITE_DIR"
mkdir -p "$SITE_DIR/python" "$SITE_DIR/fx_rates"

cp -R "$ROOT_DIR/web/." "$SITE_DIR/"

if "$PYTHON_BIN" -m build --version >/dev/null 2>&1; then
    "$PYTHON_BIN" -m build --wheel --outdir "$ROOT_DIR/dist"
elif command -v uv >/dev/null 2>&1; then
    uv build --wheel --out-dir "$ROOT_DIR/dist"
else
    echo "Install python build or uv to build the Pages artifact." >&2
    exit 1
fi

wheel_path="$(find "$ROOT_DIR/dist" -maxdepth 1 -name '*.whl' | sort | tail -n 1)"
wheel_name="$(basename "$wheel_path")"
cp "$wheel_path" "$SITE_DIR/python/$wheel_name"
printf '{"wheel":"python/%s"}\n' "$wheel_name" > "$SITE_DIR/python/manifest.json"

find "$ROOT_DIR/fx_rates" -maxdepth 1 -name '*.csv' -exec cp {} "$SITE_DIR/fx_rates/" \;
"$PYTHON_BIN" - "$SITE_DIR/fx_rates" <<'PY'
import json
import sys
from pathlib import Path

fx_dir = Path(sys.argv[1])
files = sorted(path.name for path in fx_dir.glob("*.csv"))
(fx_dir / "manifest.json").write_text(json.dumps({"files": files}) + "\n")
PY
