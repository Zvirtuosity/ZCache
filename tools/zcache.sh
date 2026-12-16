#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

PY_BIN=""
if command -v python3 >/dev/null 2>&1; then
  PY_BIN="python3"
elif command -v python >/dev/null 2>&1; then
  PY_BIN="python"
else
  echo "ERROR: Python 3 runtime not found." >&2
  exit 1
fi

if [[ "${1:-}" == "probe" ]]; then
  shift
  exec "$PY_BIN" "$SCRIPT_DIR/zcache_probe.py" "$@"
else
  exec "$PY_BIN" "$SCRIPT_DIR/zcache_cli.py" "$@"
fi
