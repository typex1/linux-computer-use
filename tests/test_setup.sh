#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

check_hint() {
  local id="$1" expected="$2" like="${3:-}"
  cat >"$TMP/os-release" <<EOF
ID=$id
ID_LIKE="$like"
PRETTY_NAME=Test
EOF
  output="$(CU_OS_RELEASE="$TMP/os-release" "$ROOT/setup.sh" --print-system-packages 2>/dev/null)"
  [[ "$output" == *"$expected"* ]] || {
    echo "package hint for $id did not contain $expected: $output" >&2
    exit 1
  }
}

check_hint debian apt-get
check_hint fedora dnf
check_hint arch pacman
check_hint amzn dnf fedora

"$ROOT/setup.sh" --help >/dev/null
"$ROOT/scripts/run.sh" ax.py --help >/dev/null
"$ROOT/scripts/run.sh" cu.py --help >/dev/null
"$ROOT/scripts/run.sh" ocr.py --help >/dev/null

echo "setup and runner checks passed"
