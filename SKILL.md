---
name: linux-computer-use
description: See and operate the Linux X11 desktop where the agent runs. Use AT-SPI and Chrome DevTools before pixels, with local OCR and screenshots as fallback. Use when asked to open, read, click, type into, or verify a desktop app, browser tab, panel item, or dialog on this Linux desktop.
---

# Linux computer use

Use the most semantic available layer first. Screenshots are for understanding
visual state and final verification, not the default way to locate controls.

| Order | Target | Tool | Result |
|---|---|---|---|
| 1 | Chrome tabs | `chrome-devtools` CLI | DOM/accessibility snapshot and stable element uids |
| 2 | GTK, Qt, Firefox and accessible apps | `scripts/ax.py` | AT-SPI roles, labels, state, actions and screen bounds |
| 3 | Canvas, image and inaccessible content | `scripts/ocr.py` | local OCR lines and clickable centres |
| 4 | Any visible X11 content | `scripts/cu.py screenshot` | PNG for visual inspection |
| act | Any X11 window or screen point | `scripts/ax.py click` or `scripts/cu.py` | semantic action or synthetic input |

Run `setup.sh` once. It creates `.venv` with access to system AT-SPI bindings.
Then use:

    PY=<skill-dir>/.venv/bin/python
    $PY <skill-dir>/scripts/ax.py ...

## Workflow

1. **Identify the target.** Use `ax.py apps`, `cu.py windows`,
   `ax.py focused`, or `chrome-devtools list_pages`.
2. **Inspect structure.** Use `ax.py --app X find "label"`,
   `ax.py --app X tree`, OCR, or a Chrome snapshot. Add `--role button` and
   `--exact` for short or ambiguous labels.
3. **Act.** Prefer an AT-SPI action or Chrome uid. Use coordinates only when
   the semantic layers cannot expose the target.
4. **Verify.** Read the new semantic state. Use a screenshot when the result is
   inherently visual or the structured tools disagree.

Never assume an action worked. Reinspect after navigation because trees and
Chrome uids can change. Ask before sending messages, deleting data, making
payments, installing updates that close applications, or taking another
irreversible or disruptive action. Open a new browser tab for new work rather
than replacing or closing the user's tabs unless requested.

## Desktop and permission model

This port supports X11. The agent process must run as the logged-in desktop
user with access to `$DISPLAY`, the session D-Bus, and the AT-SPI bus. It cannot
control a desktop displayed on another machine merely because that machine is
running the Kiro client.

Wayland intentionally restricts global capture and input. This skill rejects a
native Wayland session. Set `CU_ALLOW_XWAYLAND=1` only when deliberately
controlling Xwayland applications; native Wayland windows remain unavailable.
An Xvfb desktop is supported for isolated automation but is not the user's real
desktop. Manage the bundled virtual desktop with:

    <skill-dir>/virtual-desktop.sh start
    <skill-dir>/virtual-desktop.sh browser URL
    <skill-dir>/virtual-desktop.sh tool cu.py windows
    <skill-dir>/virtual-desktop.sh stop

The launcher uses the Playwright Chromium installation and stores its isolated
profile under `~/.cache/kiro-computer-use`. It disables X11 TCP listening.
`python-xlib` provides window and input control when `xdotool` and `wmctrl` are
absent.

For Chromium and Electron, start the application with
`--force-renderer-accessibility` when its AT-SPI tree is empty. GNOME may also
need:

    gsettings set org.gnome.desktop.interface toolkit-accessibility true

## Commands

### Accessibility layer

    ax.py apps | focused | menubar
    ax.py --app X tree [--depth N] [--all]
    ax.py --app X find TEXT [--role ROLE] [--exact]
    ax.py --app X click TEXT [--role ROLE] [--exact] [--nth K]
    ax.py menubar-click TEXT

Frames are absolute screen pixels. `click` invokes an AT-SPI action first and
falls back to the centre of the element's frame.

### Pixel and input layer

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

`--app` accepts an application class or window-title substring and defaults to
the focused window. Window coordinates are relative to its top-left corner.
`--screen` coordinates are absolute. A screenshot longer than 1200 pixels is
downscaled unless `--full` or `--grid` is used; the command reports its scale.

### OCR layer

    ocr.py --app X [--find TEXT] [--fast]
    ocr.py --region X,Y,W,H [--find TEXT] [--fast]

Tesseract runs locally. Window OCR returns window-relative centres. Region OCR
returns absolute screen centres.

### Chrome layer

When the optional `chrome-devtools` CLI is installed, use it for web pages
before AT-SPI or pixels:

    export CHROME_DEVTOOLS_MCP_NO_USAGE_STATISTICS=1
    chrome-devtools start --autoConnect --workspace="$PWD"
    chrome-devtools list_pages
    chrome-devtools take_snapshot PAGE
    chrome-devtools click PAGE UID
    chrome-devtools fill PAGE UID "text"
    chrome-devtools take_screenshot PAGE --filePath "$PWD/.computer-use/screenshots/cu_verify.png"

Use a separate Chrome profile with a remote-debugging port if automatic attach
is unavailable. Do not expose the debugging port beyond localhost.

## Working memory

Screenshots go to `./.computer-use/screenshots` and only the newest 20 are kept
by default. Name each screenshot by its purpose. Store durable app quirks and
verified flows as text under `app-notes/`; do not preserve transient screen
coordinates without noting the window size and why they remain valid.
