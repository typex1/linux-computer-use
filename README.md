# linux-computer-use

An X11 port of [macos-computer-use](https://github.com/typex1/macos-computer-use)
for coding agents such as Kiro. It keeps the original semantic-first approach:

1. Chrome DevTools for web content
2. AT-SPI2 for accessible desktop applications
3. local Tesseract OCR for image-only text
4. screenshots and synthetic X11 input as a fallback

The command surface remains close to the macOS skill: `ax.py`, `cu.py`, and
`ocr.py`.

## Support

- **Supported:** Xorg desktop sessions and isolated Xvfb sessions
- **Partial:** Xwayland applications when `CU_ALLOW_XWAYLAND=1`
- **Not supported:** native Wayland desktop-wide capture or input

The agent must run in the desktop user's session. A remote/headless Kiro host
cannot control the GUI on the computer where the Kiro client is displayed.

## Install

Copy this directory to `~/.kiro/skills/linux-computer-use` or a workspace's
`.kiro/skills/linux-computer-use`, then run:

```bash
./setup.sh
```

`setup.sh` prints the system-package command for Debian/Ubuntu, Fedora/RHEL/
Amazon Linux, or Arch when dependencies are absent. It creates a Python venv
with `--system-site-packages`, which is required for distro-provided AT-SPI
bindings.

Typical Debian/Ubuntu dependencies are:

```bash
sudo apt-get install python3-venv python3-pyatspi at-spi2-core \
  xdotool wmctrl imagemagick tesseract-ocr
```

For GNOME, enable the accessibility bridge if needed:

```bash
gsettings set org.gnome.desktop.interface toolkit-accessibility true
```

Chromium and Electron applications may need `--force-renderer-accessibility`.

## Isolated virtual desktop

When the host has Xvfb but no logged-in desktop, use the bundled launcher. It
runs Xvfb, a small Python window manager, and the Playwright Chromium already
installed for the current user:

```bash
./virtual-desktop.sh start
./virtual-desktop.sh browser http://127.0.0.1:8000
./virtual-desktop.sh tool cu.py windows
./virtual-desktop.sh tool cu.py --screen screenshot desktop --full
./virtual-desktop.sh status
./virtual-desktop.sh stop
```

State and Chromium's isolated profile are kept under
`~/.cache/kiro-computer-use`. The X server listens only on a local Unix socket;
TCP listening is disabled. This desktop is isolated and cannot see or control
a GUI on another computer.

`python-xlib` replaces `xdotool` and `wmctrl` when those commands are absent.
`tesserocr` replaces the Tesseract command. AT-SPI still requires the system
`pyatspi` package and a session accessibility bus; browser semantics remain
available through Playwright or Chrome DevTools when AT-SPI is unavailable.

## Quick check

```bash
PY=.venv/bin/python
$PY scripts/cu.py windows
$PY scripts/ax.py apps
$PY scripts/ax.py --app Calculator tree --depth 8
$PY scripts/cu.py --app Calculator screenshot calculator
$PY scripts/ocr.py --app Calculator
```

Read [`SKILL.md`](SKILL.md) for the complete agent workflow, safety rules, and
command reference.

## Architecture

- `scripts/x11.py`: window discovery, focus, and X11 session checks
- `scripts/ax.py`: AT-SPI tree traversal, search, state, and actions
- `scripts/cu.py`: screenshots, mouse, keyboard, drag, and scrolling
- `scripts/ocr.py`: Tesseract TSV parsing and clickable text centres

The port retains the original project's MIT license and attribution. The Linux
backend is a clean platform replacement; it does not copy code from unrelated
Linux automation projects.
