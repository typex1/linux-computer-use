#!/usr/bin/env bash
# Install and report capabilities for linux-computer-use.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="${CU_VENV_DIR:-$HERE/.venv}"
PY="$VENV/bin/python"
STRICT=0
PRINT_PACKAGES=0

usage() {
  cat <<EOF
Usage: ./setup.sh [--strict] [--print-system-packages]

  --strict                 fail when AT-SPI bindings are unavailable
  --print-system-packages  print the distro package command and exit

The default setup permits a partial install when AT-SPI is unavailable, but
prints the missing capability prominently. Set CU_VENV_DIR to choose another
virtual-environment directory.
EOF
}

while (($#)); do
  case "$1" in
    --strict) STRICT=1 ;;
    --print-system-packages) PRINT_PACKAGES=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage >&2; exit 2 ;;
  esac
  shift
done

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "ERROR: this skill requires Linux." >&2
  exit 1
fi

OS_RELEASE="${CU_OS_RELEASE:-/etc/os-release}"
ID=unknown
ID_LIKE=""
if [[ -r "$OS_RELEASE" ]]; then
  # os-release is a shell-compatible file supplied by the operating system.
  # shellcheck disable=SC1090
  . "$OS_RELEASE"
fi

matches_distro() {
  local candidate
  for candidate in "${ID:-}" ${ID_LIKE:-}; do
    [[ "$candidate" == "$1" ]] && return 0
  done
  return 1
}

package_command() {
  if matches_distro ubuntu || matches_distro debian; then
    echo "sudo apt-get update && sudo apt-get install -y python3 python3-venv python3-pip python3-pyatspi at-spi2-core imagemagick tesseract-ocr xdotool wmctrl xvfb"
  elif [[ "${ID:-}" == "arch" || "${ID:-}" == "manjaro" ]] || matches_distro arch; then
    echo "sudo pacman -S --needed python python-pip python-atspi at-spi2-core imagemagick tesseract xdotool wmctrl xorg-server-xvfb"
  elif [[ "${ID:-}" == "amzn" ]]; then
    echo "sudo dnf install -y python3 python3-pip at-spi2-core ImageMagick tesseract xdotool wmctrl xorg-x11-server-Xvfb"
  elif matches_distro fedora || matches_distro rhel || matches_distro centos; then
    echo "sudo dnf install -y python3 python3-pip python3-pyatspi at-spi2-core ImageMagick tesseract xdotool wmctrl xorg-x11-server-Xvfb"
  elif command -v zypper >/dev/null 2>&1; then
    echo "sudo zypper install python3 python3-pip python3-atspi at-spi2-core ImageMagick tesseract-ocr xdotool wmctrl xvfb-run"
  else
    echo "Install Python 3 with venv support, Python AT-SPI bindings, at-spi2-core, ImageMagick, Tesseract, and Xvfb with your package manager."
  fi
}

PACKAGE_COMMAND="$(package_command)"
if ((PRINT_PACKAGES)); then
  printf '%s\n' "$PACKAGE_COMMAND"
  if [[ "${ID:-}" == "amzn" ]]; then
    echo "NOTE: Amazon Linux may not provide Python pyatspi. Pixel/OCR and isolated-browser use still work; use a desktop distro package for AT-SPI." >&2
  fi
  exit 0
fi

step() { printf '\n== %s\n' "$*"; }
ok() { printf '   ok    %s\n' "$*"; }
warn() { printf '   WARN  %s\n' "$*"; }
error() { printf '   ERROR %s\n' "$*" >&2; }

step "System dependencies (${PRETTY_NAME:-${ID:-unknown}})"
required_missing=()
command -v python3 >/dev/null 2>&1 || required_missing+=(python3)
command -v import >/dev/null 2>&1 || required_missing+=(imagemagick)

if ((${#required_missing[@]})); then
  error "missing required system dependencies: ${required_missing[*]}"
  printf '   Install with:\n     %s\n' "$PACKAGE_COMMAND" >&2
  exit 1
fi
ok "Python 3 and ImageMagick capture found"

if ! python3 -c 'import venv' >/dev/null 2>&1; then
  error "Python's venv module is unavailable"
  printf '   Install with:\n     %s\n' "$PACKAGE_COMMAND" >&2
  exit 1
fi

optional_missing=()
for tool in xdotool wmctrl Xvfb; do
  command -v "$tool" >/dev/null 2>&1 || optional_missing+=("$tool")
done
if ((${#optional_missing[@]})); then
  warn "optional commands absent: ${optional_missing[*]}"
else
  ok "xdotool, wmctrl, and Xvfb found"
fi

system_atspi=0
if python3 -c 'import pyatspi' >/dev/null 2>&1; then
  system_atspi=1
  ok "system Python AT-SPI bindings found"
else
  warn "system Python cannot import pyatspi; desktop accessibility will be unavailable"
  printf '   Suggested packages:\n     %s\n' "$PACKAGE_COMMAND"
  if [[ "${ID:-}" == "amzn" ]]; then
    warn "Amazon Linux may not ship pyatspi; use the browser, OCR, and pixel layers or run on a desktop distro"
  fi
fi

step "Python environment"
if [[ ! -x "$PY" ]]; then
  python3 -m venv --system-site-packages "$VENV"
fi
if [[ ! -r "$VENV/pyvenv.cfg" ]] || ! grep -Eiq '^include-system-site-packages[[:space:]]*=[[:space:]]*true' "$VENV/pyvenv.cfg"; then
  error "$VENV was not created with --system-site-packages"
  echo "   Move it aside and rerun ./setup.sh so distro AT-SPI bindings remain visible." >&2
  exit 1
fi
"$PY" -m pip install -q -r "$HERE/requirements.txt"
ok "venv at $VENV ($("$PY" --version))"

if command -v tesseract >/dev/null 2>&1; then
  ok "Tesseract command found"
elif "$PY" -c 'import tesserocr' >/dev/null 2>&1; then
  ok "tesserocr fallback found"
else
  warn "Tesseract command absent; installing the optional tesserocr fallback"
  if ! "$PY" -m pip install -q 'tesserocr>=2.9.0'; then
    error "no OCR backend is available"
    printf '   Install system Tesseract with:\n     %s\n' "$PACKAGE_COMMAND" >&2
    exit 1
  fi
  ok "tesserocr fallback installed"
fi

atspi_available=0
if "$PY" -c 'import pyatspi' >/dev/null 2>&1; then
  atspi_available=1
  ok "venv can import Python AT-SPI bindings"
else
  warn "PARTIAL INSTALL: ax.py cannot use AT-SPI; browser, OCR, screenshots, and X11 input remain available"
fi

step "Desktop session"
if [[ -z "${DISPLAY:-}" && "${XDG_SESSION_TYPE:-}" != "wayland" ]]; then
  warn 'No desktop session detected. Use virtual-desktop.sh for an isolated Xvfb desktop.'
elif [[ "${XDG_SESSION_TYPE:-}" == "wayland" ]]; then
  ok "Wayland session detected; AT-SPI semantic actions can work"
  warn 'native Wayland capture and coordinate input are unavailable; CU_ALLOW_XWAYLAND=1 enables Xwayland-only pixel tools'
else
  ok "X11 display ${DISPLAY}"
fi
if command -v gsettings >/dev/null 2>&1; then
  value="$(gsettings get org.gnome.desktop.interface toolkit-accessibility 2>/dev/null || true)"
  if [[ "$value" == "true" ]]; then
    ok "GNOME toolkit accessibility enabled"
  elif [[ -n "$value" ]]; then
    warn "GNOME toolkit accessibility is disabled; enable with: gsettings set org.gnome.desktop.interface toolkit-accessibility true"
  fi
fi

step "Optional Chrome semantic layer"
if command -v chrome-devtools >/dev/null 2>&1; then
  ok "chrome-devtools CLI present"
else
  warn "chrome-devtools CLI absent; optionally install: npm install -g chrome-devtools-mcp@latest"
fi

step "Static smoke test"
"$PY" -m compileall -q "$HERE/scripts"
"$HERE/scripts/run.sh" cu.py --help >/dev/null
"$HERE/scripts/run.sh" ax.py --help >/dev/null
"$HERE/scripts/run.sh" ocr.py --help >/dev/null
ok "scripts compile and command help loads"

if [[ -n "${DISPLAY:-}" && "${XDG_SESSION_TYPE:-x11}" != "wayland" ]]; then
  step "Live X11 smoke test"
  "$HERE/scripts/run.sh" cu.py windows | head -3 || warn "window listing failed"
else
  warn "live X11 smoke test skipped"
fi

if ((STRICT)) && ((atspi_available == 0)); then
  error "strict setup requires Python AT-SPI bindings"
  exit 1
fi

cat <<EOF

Done. Use the location-independent runner from SKILL.md:
  scripts/run.sh ax.py apps
  scripts/run.sh cu.py windows
  scripts/run.sh ocr.py --app Firefox

Capability: AT-SPI=$([[ $atspi_available == 1 ]] && echo yes || echo no) OCR=yes X11-capture=yes
Screenshots go to the calling workspace's .computer-use/screenshots directory.
EOF
