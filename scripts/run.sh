#!/usr/bin/env bash
# Run a bundled linux-computer-use Python tool from any install location.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$HERE/.." && pwd)"
PY="$ROOT/.venv/bin/python"

usage() {
  cat <<EOF
Usage: scripts/run.sh TOOL [ARGS...]

Tools: ax.py, cu.py, ocr.py
Run setup.sh once before using this command.
EOF
}

if (($# == 0)); then
  usage >&2
  exit 2
fi

tool="$1"
shift
case "$tool" in
  ax.py|cu.py|ocr.py) ;;
  *)
    echo "unknown tool: $tool" >&2
    usage >&2
    exit 2
    ;;
esac

if [[ ! -x "$PY" ]]; then
  echo "linux-computer-use is not set up; run $ROOT/setup.sh" >&2
  exit 1
fi

exec "$PY" "$HERE/$tool" "$@"
