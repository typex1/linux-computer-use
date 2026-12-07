---
name: linux-computer-use
description: See and operate the Linux desktop where the agent runs. Use AT-SPI and Chrome DevTools before pixels, with local OCR and screenshots as fallback. Use when asked to open, read, click, type into, or verify a desktop app, browser tab, panel item, or dialog on this Linux desktop.
compatibility: Linux. AT-SPI supports X11 and Wayland; screenshots and coordinate input require X11 or an explicitly selected Xwayland target.
---

# Linux computer use

This is a cross-client Agent Skill. It works in Kiro, Claude Code, and other
clients that implement the `SKILL.md` format and relative skill-root paths.

Use the most semantic available layer first. Screenshots are for understanding
visual state and final verification, not the default way to locate controls.

| Order | Target | Tool | Result |
|---|---|---|---|
| 1 | Chrome tabs | `chrome-devtools` CLI | DOM/accessibility snapshot and stable element uids |
| 2 | GTK, Qt, Firefox and accessible apps | `scripts/run.sh ax.py` | AT-SPI roles, labels, state, actions and screen bounds |
| 3 | Canvas, image and inaccessible content | `scripts/run.sh ocr.py` | local OCR lines and clickable centres |
| 4 | Visible X11/Xwayland content | `scripts/run.sh cu.py screenshot` | PNG for visual inspection |
| act | Accessible control or X11 point | `ax.py click` or `cu.py` through the runner | semantic action or synthetic input |

Run `./setup.sh` once. Then invoke bundled Python tools through the
location-independent runner:

```bash
scripts/run.sh ax.py apps
scripts/run.sh cu.py windows
```

Do not invent or substitute a `<skill-dir>` path. Agent Skills clients resolve
bundled relative paths from the skill root, and `scripts/run.sh` resolves the
venv from its own installed location.

## Workflow

1. **Identify the target.** Use `ax.py apps`, `cu.py windows`,
   `ax.py focused`, or `chrome-devtools list_pages`.
2. **Inspect structure.** Use `ax.py --app X find "label"`,
   `ax.py --app X tree`, OCR, or a Chrome snapshot. Add `--role button` and
   `--exact` for short or ambiguous labels.
3. **Act.** Prefer an AT-SPI action or Chrome uid. Use coordinates only when
   semantic layers cannot expose the target and the target is on X11.
4. **Verify.** Read the new semantic state. Use a screenshot when the result is
   inherently visual or the structured tools disagree.

Never assume an action worked. Reinspect after navigation because trees and
Chrome uids can change. Ask before sending messages, deleting data, making
payments, installing updates that close applications, or taking another
irreversible or disruptive action. Open a new browser tab for new work rather
than replacing or closing the user's tabs unless requested.

## Desktop and permission model

The agent process must run as the logged-in desktop user with access to the
session D-Bus and AT-SPI bus. X11 pixel tools additionally require `$DISPLAY`.
The skill cannot control a desktop displayed on another machine merely because
that machine runs the agent client.

AT-SPI inspection and exposed semantic actions can work in native Wayland
sessions. Native Wayland desktop-wide capture and coordinate input are not
implemented. `ax.py click` stops instead of silently falling back to
coordinates when an element has no semantic action.

Set `CU_ALLOW_XWAYLAND=1` only when the target is known to be an Xwayland
application. This enables X11 screenshots and coordinate input for that target;
it does not expose native Wayland windows.

An Xvfb desktop is supported for isolated automation but is not the user's real
desktop. Manage it with relative skill-root commands:

```bash
./virtual-desktop.sh start
./virtual-desktop.sh browser URL
./virtual-desktop.sh tool cu.py windows
./virtual-desktop.sh stop
```

The launcher uses Playwright Chromium and stores its isolated profile under
`~/.cache/kiro-computer-use`. It disables X11 TCP listening. `python-xlib`
provides window and input control when `xdotool` and `wmctrl` are absent.

For Chromium and Electron, start the application with
`--force-renderer-accessibility` when its AT-SPI tree is empty. GNOME may also
need:

```bash
gsettings set org.gnome.desktop.interface toolkit-accessibility true
```

## Commands

All Python examples below omit the common `scripts/run.sh` prefix for
readability. Run `ax.py ...` as `scripts/run.sh ax.py ...`, and likewise for
`cu.py` and `ocr.py`.

### Accessibility layer

```text
ax.py apps | focused | menubar
ax.py --app X tree [--depth N] [--all]
ax.py --app X find TEXT [--role ROLE] [--exact]
ax.py --app X click TEXT [--role ROLE] [--exact] [--nth K]
ax.py menubar-click TEXT
```

Frames are absolute screen pixels. `click` invokes an AT-SPI action first. On
X11 it can fall back to the centre of the element's frame. Under Wayland that
fallback requires an explicit Xwayland opt-in.

### Pixel and input layer

```text
cu.py windows
cu.py --app X activate
cu.py --app X screenshot USE-CASE [--grid N] [--full]
cu.py --screen screenshot USE-CASE [--region X,Y,W,H]
cu.py --app X click X Y [--double] [--right]
cu.py --app X move X Y
cu.py --app X drag X1 Y1 X2 Y2
cu.py --app X type TEXT
cu.py --app X key ctrl+c
cu.py --app X scroll X Y DX DY
cu.py --screen click X Y
```

`--app` accepts an application class or window-title substring and defaults to
the focused window. Window coordinates are relative to its top-left corner.
`--screen` coordinates are absolute. A screenshot longer than 1200 pixels is
downscaled unless `--full` or `--grid` is used; the command reports its scale.

### OCR layer

```text
ocr.py --app X [--find TEXT] [--fast]
ocr.py --region X,Y,W,H [--find TEXT] [--fast]
```

Tesseract runs locally. Window OCR returns window-relative centres. Region OCR
returns absolute screen centres.

### Chrome layer

When the optional `chrome-devtools` CLI is installed, use it for web pages
before AT-SPI or pixels:

```bash
export CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1
chrome-devtools start --autoConnect --workspace="$PWD"
chrome-devtools list_pages
chrome-devtools take_snapshot PAGE
chrome-devtools click PAGE UID
chrome-devtools fill PAGE UID "text"
chrome-devtools take_screenshot PAGE --filePath "$PWD/.computer-use/screenshots/cu_verify.png"
```

Use a separate Chrome profile with a remote-debugging port if automatic attach
is unavailable. Do not expose the debugging port beyond localhost.

## Working memory

Screenshots go to `./.computer-use/screenshots` in the calling workspace and
only the newest 20 are kept by default. Name each screenshot by its purpose.
Store durable app quirks and verified flows as text under `app-notes/`; do not
preserve transient screen coordinates without noting the window size and why
they remain valid.
