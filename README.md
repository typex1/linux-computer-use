# linux-computer-use

A Linux desktop-control skill for Kiro, Claude Code, and other clients that
implement the [Agent Skills](https://agentskills.io/specification) `SKILL.md`
format. It ports the semantic-first approach from
[macos-computer-use](https://github.com/typex1/macos-computer-use):

1. Chrome DevTools for web content
2. AT-SPI2 for accessible desktop applications
3. local Tesseract OCR for image-only text
4. screenshots and synthetic X11 input as a fallback

The command surface remains close to the macOS skill: `ax.py`, `cu.py`, and
`ocr.py`.

## Client compatibility

The skill uses only the standard `name`, `description`, and `compatibility`
frontmatter fields. Its commands use paths relative to the skill root, as the
Agent Skills specification recommends. It does not depend on a Kiro-only or
Claude-only prompt feature.

- Kiro discovers personal skills under `~/.kiro/skills/` and project skills
  under `.kiro/skills/`. See the
  [Kiro Agent Skills documentation](https://kiro.dev/docs/skills).
- Claude Code discovers personal skills under `~/.claude/skills/` and project
  skills under `.claude/skills/`. See the
  [Claude Code skills documentation](https://code.claude.com/docs/en/slash-commands#where-skills-live).
- Other Agent Skills clients can install this directory in their documented
  skill location.

## Platform support

| Session | AT-SPI inspection/actions | Screenshots and coordinate input |
|---|---|---|
| Xorg | Supported | Supported |
| Xvfb | Depends on the app and accessibility bus | Supported |
| Wayland | Supported when the app exposes AT-SPI | Native windows not yet supported |
| Xwayland under Wayland | Supported | Partial, with `CU_ALLOW_XWAYLAND=1` |

Wayland does not block AT-SPI itself. `ax.py` can inspect applications and
invoke actions exposed through accessibility APIs in a native Wayland session.
The current pixel backend still uses X11, so it cannot capture or inject input
into native Wayland windows. The opt-in only permits X11 tools to operate on
known Xwayland targets; it does not make native windows visible.

The agent must run as the logged-in desktop user so it can reach the session
D-Bus and AT-SPI bus. A remote or headless agent cannot control the GUI shown
on another computer merely because its client runs there.

See [the Wayland roadmap](docs/wayland.md) for the remaining capture and input
work.

## Install

Clone the repository into the skill directory for your client, then run its
setup script.

### Kiro

```bash
git clone https://github.com/typex1/linux-computer-use.git \
  ~/.kiro/skills/linux-computer-use
~/.kiro/skills/linux-computer-use/setup.sh
```

For a project-scoped install, clone to `.kiro/skills/linux-computer-use`.

### Claude Code

```bash
git clone https://github.com/typex1/linux-computer-use.git \
  ~/.claude/skills/linux-computer-use
~/.claude/skills/linux-computer-use/setup.sh
```

For a project-scoped install, clone to `.claude/skills/linux-computer-use`.

### Existing checkout

```bash
./setup.sh
```

`setup.sh` detects Debian/Ubuntu, Fedora/RHEL, Amazon Linux, Arch, and openSUSE
families and prints the appropriate package-manager command when dependencies
are missing. Inspect the command without changing the machine:

```bash
./setup.sh --print-system-packages
```

Use `./setup.sh --strict` when AT-SPI is mandatory. The default mode permits a
clearly reported partial install for hosts, such as minimal server images,
that can use browser, OCR, screenshot, and X11 layers but do not package
`pyatspi`.

The venv uses `--system-site-packages` because Linux distributions ship
`pyatspi`; PyPI does not. Pure-Python dependencies remain in the local venv.
The setup script prefers the distro's Tesseract command and installs
`tesserocr` only as a fallback.

For GNOME, enable the accessibility bridge if needed:

```bash
gsettings set org.gnome.desktop.interface toolkit-accessibility true
```

Chromium and Electron applications may need `--force-renderer-accessibility`.

## Location-independent runner

Use the bundled runner instead of writing an install path into commands:

```bash
scripts/run.sh cu.py windows
scripts/run.sh ax.py apps
scripts/run.sh ax.py --app Calculator tree --depth 8
scripts/run.sh cu.py --app Calculator screenshot calculator
scripts/run.sh ocr.py --app Calculator
```

`scripts/run.sh` resolves its own directory, validates the tool name, and uses
the skill's `.venv`. Agent Skills clients resolve these relative commands from
the skill root, so no install-directory placeholder is required.

## Isolated virtual desktop

When the host has Xvfb but no logged-in desktop, use the bundled launcher. It
runs Xvfb, a small Python window manager, and a Playwright Chromium already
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

## Demonstrated workflow

[`docs/demo.md`](docs/demo.md) records an isolated-Xvfb form-entry workflow and
includes its verification screenshot. It shows window discovery, focused
input, typing, and visual verification without touching the user's desktop.

## Validation

Run the repository checks with:

```bash
.venv/bin/python -m unittest discover -s tests -v
bash tests/test_setup.sh
bash -n setup.sh scripts/run.sh virtual-desktop.sh
```

The Python suite covers window parsing, input parsing, and Wayland/Xwayland
fallback policy. The shell check covers package hints for Debian, Fedora, Arch,
and Amazon Linux plus each runner entry point.

## Architecture

- `scripts/run.sh`: install-location-independent command entry point
- `scripts/x11.py`: window discovery, focus, and X11 session checks
- `scripts/ax.py`: AT-SPI tree traversal, search, state, and actions
- `scripts/cu.py`: screenshots, mouse, keyboard, drag, and scrolling
- `scripts/ocr.py`: Tesseract TSV parsing and clickable text centres

Read [`SKILL.md`](SKILL.md) for the agent workflow, safety rules, and complete
command reference.

The port retains the original project's MIT license and attribution. The Linux
backend is a clean platform replacement; it does not copy code from unrelated
Linux automation projects.
