#!/usr/bin/env bash
# One-time setup and capability check for linux-computer-use.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VENV="$HERE/.venv"
PY="$VENV/bin/python"

if [[ "$(uname -s)" != "Linux" ]]; then
  echo "This skill supports Linux/X11. On macOS, use macos-computer-use." >&2
  exit 1
fi

step() { printf '\n== %s\n' "$*"; }
ok() { printf '   ok   %s\n' "$*"; }
warn() { printf '   WARN %s\n' "$*"; }

step "System dependencies"
missing=()
for tool in import; do
  command -v "$tool" >/dev/null 2>&1 || missing+=("$tool")
done
if ((${#missing[@]})); then
  warn "missing required commands: ${missing[*]}"
else
  ok "ImageMagick screen capture found"
fi
optional_missing=()
for tool in xdotool wmctrl tesseract; do
  command -v "$tool" >/dev/null 2>&1 || optional_missing+=("$tool")
done
if ((${#optional_missing[@]})); then
  warn "optional commands absent: ${optional_missing[*]} (Python fallbacks will be used)"
fi
if [[ -f /etc/os-release ]]; then . /etc/os-release; else ID=unknown; fi
case "${ID:-unknown}" in
  ubuntu|debian)
    package_hint="sudo apt-get install python3-venv python3-pyatspi at-spi2-core xdotool wmctrl imagemagick tesseract-ocr xvfb"
    ;;
  fedora|rhel|centos)
    package_hint="sudo dnf install python3 python3-pip python3-pyatspi at-spi2-core xdotool wmctrl ImageMagick tesseract xorg-x11-server-Xvfb"
    ;;
  arch|manjaro)
    package_hint="sudo pacman -S python python-pyatspi at-spi2-core xdotool wmctrl imagemagick tesseract xorg-server-xvfb"
    ;;
  *) package_hint="Install Python, AT-SPI bindings, ImageMagick, and Xvfb with your package manager." ;;
esac
if ((${#missing[@]})); then echo "   $package_hint"; fi

step "Python environment"
if [[ ! -x "$PY" ]]; then
  python3 -m venv --system-site-packages "$VENV"
fi
"$PY" -m pip install -q --upgrade pip
"$PY" -m pip install -q -r "$HERE/requirements.txt"
ok "venv at $VENV ($("$PY" --version))"
if "$PY" -c 'import pyatspi' >/dev/null 2>&1; then
  ok "Python AT-SPI bindings available"
else
  warn "Python cannot import pyatspi; install the distro AT-SPI Python/GI packages"
fi

step "Desktop session"
if [[ -z "${DISPLAY:-}" ]]; then
  warn 'DISPLAY is empty. Run the agent from the desktop session, or use Xvfb for an isolated desktop.'
elif [[ "${XDG_SESSION_TYPE:-}" == "wayland" ]]; then
  warn 'Wayland detected. This port can control only Xwayland windows; an Xorg session is recommended.'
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
"$PY" "$HERE/scripts/cu.py" --help >/dev/null
"$PY" "$HERE/scripts/ax.py" --help >/dev/null
"$PY" "$HERE/scripts/ocr.py" --help >/dev/null
ok "scripts compile and command help loads"

if [[ -n "${DISPLAY:-}" && "${XDG_SESSION_TYPE:-x11}" != "wayland" ]] && ((${#missing[@]} == 0)); then
  step "Live X11 smoke test"
  "$PY" "$HERE/scripts/cu.py" windows | head -3 || warn "window listing failed"
else
  warn "live desktop smoke test skipped"
fi

cat <<EOF

Done. Commands:
  PY="$PY"
  \$PY "$HERE/scripts/ax.py" apps
  \$PY "$HERE/scripts/cu.py" windows
  \$PY "$HERE/scripts/ocr.py" --app Firefox
Screenshots go to ./.computer-use/screenshots; keep that directory out of version control.
EOF
