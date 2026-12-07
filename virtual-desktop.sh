#!/usr/bin/env bash
# Manage an isolated Xvfb desktop for linux-computer-use.
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PY="$HERE/.venv/bin/python"
DISPLAY_NUMBER="${CU_DISPLAY_NUMBER:-100}"
export DISPLAY=":$DISPLAY_NUMBER"
export XDG_SESSION_TYPE=x11
STATE="${CU_VIRTUAL_STATE:-$HOME/.cache/kiro-computer-use}"
SCREEN="${CU_VIRTUAL_SCREEN:-1440x900x24}"
mkdir -p "$STATE"

pid_alive() {
  [[ -f "$1" ]] || return 1
  local pid
  pid="$(cat "$1")"
  [[ "$pid" =~ ^[0-9]+$ ]] && kill -0 "$pid" 2>/dev/null
}

start() {
  if pid_alive "$STATE/xvfb.pid"; then
    echo "virtual desktop already running on $DISPLAY"
    return
  fi
  command -v Xvfb >/dev/null || { echo "Xvfb is not installed" >&2; exit 1; }
  [[ -x "$PY" ]] || { echo "run ./setup.sh first" >&2; exit 1; }
  if [[ -S "/tmp/.X11-unix/X$DISPLAY_NUMBER" ]]; then
    echo "display $DISPLAY is already owned by another X server" >&2
    exit 1
  fi
  nohup Xvfb "$DISPLAY" -screen 0 "$SCREEN" -ac -nolisten tcp \
    +extension RANDR +extension RENDER +extension XTEST \
    >"$STATE/xvfb.log" 2>&1 &
  echo $! >"$STATE/xvfb.pid"
  for _ in $(seq 1 50); do
    [[ -S "/tmp/.X11-unix/X$DISPLAY_NUMBER" ]] && break
    pid_alive "$STATE/xvfb.pid" || { cat "$STATE/xvfb.log" >&2; exit 1; }
    sleep 0.1
  done
  [[ -S "/tmp/.X11-unix/X$DISPLAY_NUMBER" ]] || { echo "Xvfb did not become ready" >&2; exit 1; }

  nohup env DISPLAY="$DISPLAY" XDG_SESSION_TYPE=x11 "$PY" "$HERE/scripts/tinywm.py" \
    >"$STATE/tinywm.log" 2>&1 &
  echo $! >"$STATE/tinywm.pid"
  sleep 0.3
  pid_alive "$STATE/tinywm.pid" || { cat "$STATE/tinywm.log" >&2; exit 1; }
  echo "started isolated desktop $DISPLAY ($SCREEN)"
}

find_playwright() {
  if [[ -n "${PLAYWRIGHT_MODULE:-}" && -f "$PLAYWRIGHT_MODULE/package.json" ]]; then
    printf '%s\n' "$PLAYWRIGHT_MODULE"
    return
  fi
  local candidate="$HOME/pw/node_modules/playwright"
  [[ -f "$candidate/package.json" ]] || {
    echo "Playwright module not found; set PLAYWRIGHT_MODULE or install Playwright under ~/pw" >&2
    return 1
  }
  printf '%s\n' "$candidate"
}

browser() {
  start
  if pid_alive "$STATE/chrome.pid"; then
    echo "Chromium already running (pid $(cat "$STATE/chrome.pid"))"
    return
  fi
  local playwright url
  playwright="$(find_playwright)"
  url="${1:-about:blank}"
  mkdir -p "$STATE/chrome-profile" "$STATE/config" "$STATE/cache"
  nohup env DISPLAY="$DISPLAY" XDG_SESSION_TYPE=x11 \
    XDG_CONFIG_HOME="$STATE/config" XDG_CACHE_HOME="$STATE/cache" \
    PLAYWRIGHT_BROWSERS_PATH="$HOME/.cache/ms-playwright" \
    node "$HERE/scripts/virtual-browser.js" \
    "$playwright" "$STATE/chrome-profile" "$url" >"$STATE/chrome.log" 2>&1 &
  echo $! >"$STATE/chrome.pid"
  for _ in $(seq 1 100); do
    if env DISPLAY="$DISPLAY" XDG_SESSION_TYPE=x11 "$PY" "$HERE/scripts/cu.py" windows 2>/dev/null | grep -qi 'chrom'; then
      echo "started Chromium on $DISPLAY at $url"
      return
    fi
    pid_alive "$STATE/chrome.pid" || { tail -30 "$STATE/chrome.log" >&2; exit 1; }
    sleep 0.1
  done
  echo "Chromium started but no window appeared" >&2
  tail -30 "$STATE/chrome.log" >&2
  return 1
}

stop_one() {
  local name="$1" file="$STATE/$1.pid"
  if pid_alive "$file"; then
    kill "$(cat "$file")" 2>/dev/null || true
    for _ in $(seq 1 20); do
      pid_alive "$file" || break
      sleep 0.1
    done
    echo "stopped $name"
  fi
  rm -f "$file"
}

stop() {
  stop_one chrome
  stop_one tinywm
  stop_one xvfb
}

status() {
  local name
  echo "display: $DISPLAY ($SCREEN)"
  for name in xvfb tinywm chrome; do
    if pid_alive "$STATE/$name.pid"; then
      echo "$name: running (pid $(cat "$STATE/$name.pid"))"
    else
      echo "$name: stopped"
    fi
  done
  echo "state: $STATE"
}

usage() {
  cat <<EOF
Usage: $0 start|browser [URL]|status|stop|tool COMMAND [ARGS...]|run COMMAND [ARGS...]

  start           start Xvfb and the bundled tiny window manager
  browser [URL]   start Playwright Chromium in the virtual desktop
  status          report component process state
  stop            stop processes started by this script
  tool cu.py ...  run one installed computer-use tool on the virtual display
  run CMD ...     run any command on the virtual display
EOF
}

case "${1:-}" in
  start) start ;;
  browser) shift; browser "${1:-about:blank}" ;;
  status) status ;;
  stop) stop ;;
  tool)
    shift; [[ $# -gt 0 ]] || { usage >&2; exit 2; }
    tool_name="$1"; shift
    [[ "$tool_name" =~ ^[A-Za-z0-9_.-]+$ && -f "$HERE/scripts/$tool_name" ]] || {
      echo "unknown tool: $tool_name" >&2; exit 2;
    }
    start
    exec env DISPLAY="$DISPLAY" XDG_SESSION_TYPE=x11 "$PY" "$HERE/scripts/$tool_name" "$@"
    ;;
  run)
    shift; [[ $# -gt 0 ]] || { usage >&2; exit 2; }
    start
    exec env DISPLAY="$DISPLAY" XDG_SESSION_TYPE=x11 "$@"
    ;;
  *) usage; exit 2 ;;
esac
