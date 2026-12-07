#!/usr/bin/env python3
"""Minimal X11 computer-use commands for Linux.

Coordinates are logical X11 pixels relative to the target window. With
``--screen``, coordinates are absolute screen pixels.

Examples:
  cu.py windows
  cu.py --app Firefox screenshot search-results
  cu.py --app Firefox click 420 300
  cu.py --app Firefox type "weather tomorrow"
  cu.py --app Firefox key ctrl+l
  cu.py --screen click 20 20
"""
from __future__ import annotations

import argparse
import math
import os
import re
import tempfile
import time
from pathlib import Path

from PIL import Image, ImageDraw

from x11 import (
    Window, activate_window, active_window_id, button_click, button_event,
    command, find_window, list_windows, pointer_move, press_combo, require_x11,
    run, screen_size, type_keys,
)

SHOTS_DIR = Path(os.environ.get("CU_SHOTS_DIR", Path.cwd() / ".computer-use" / "screenshots"))
KEEP = int(os.environ.get("CU_KEEP", "20"))
MAX_SIDE = 1200


def shot_path(use_case: str) -> Path:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", use_case.strip()).strip("-")
    if not slug:
        raise SystemExit("use-case name must contain letters or digits")
    SHOTS_DIR.mkdir(parents=True, exist_ok=True)
    return SHOTS_DIR / f"cu_{slug}.png"


def prune_shots() -> None:
    if KEEP <= 0 or not SHOTS_DIR.exists():
        return
    files = sorted(SHOTS_DIR.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files[KEEP:]:
        try:
            path.unlink()
        except OSError:
            pass


def _capture_command(path: Path, window: Window | None, region: tuple[int, int, int, int] | None) -> None:
    import_cmd = command("import")
    if region:
        x, y, w, h = region
        if w <= 0 or h <= 0:
            raise SystemExit("capture region width and height must be positive")
        geometry = f"{w}x{h}{x:+d}{y:+d}"
        args = [import_cmd, "-silent", "-window", "root", "-crop", geometry, "+repage", str(path)]
    elif window:
        args = [import_cmd, "-silent", "-window", window.hex_id, str(path)]
    else:
        args = [import_cmd, "-silent", "-window", "root", str(path)]
    run(args, capture_output=True)


def capture_image(app: str | None, region: tuple[int, int, int, int] | None = None,
                  screen: bool = False) -> tuple[Image.Image, dict]:
    """Capture and normalize pixels so image coordinates equal click coordinates."""
    require_x11()
    window = None if (region or screen) else find_window(app)
    if window:
        activate_window(window)
        logical_w, logical_h = window.w, window.h
        origin_x, origin_y = window.x, window.y
        label = window.app
    elif region:
        origin_x, origin_y, logical_w, logical_h = region
        label = "<screen-region>"
    else:
        logical_w, logical_h = screen_size()
        origin_x = origin_y = 0
        label = "<screen>"

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
        temp_path = Path(tmp.name)
    try:
        _capture_command(temp_path, window, region)
        with Image.open(temp_path) as source:
            image = source.convert("RGB")
        if image.size != (logical_w, logical_h):
            image = image.resize((logical_w, logical_h), Image.Resampling.LANCZOS)
    finally:
        temp_path.unlink(missing_ok=True)
    return image, {
        "x": origin_x, "y": origin_y, "w": logical_w, "h": logical_h,
        "app": label, "window": window,
    }


def screenshot(app: str | None, use_case: str, grid: int = 0,
               region: tuple[int, int, int, int] | None = None,
               full: bool = False, screen: bool = False) -> None:
    image, target = capture_image(app, region, screen)
    scale = 1.0
    if not full and not grid and max(image.size) > MAX_SIDE:
        scale = MAX_SIDE / max(image.size)
        image = image.resize(
            (round(image.width * scale), round(image.height * scale)),
            Image.Resampling.LANCZOS,
        )
    if grid:
        if grid <= 0:
            raise SystemExit("grid spacing must be positive")
        draw = ImageDraw.Draw(image)
        for gx in range(0, image.width, grid):
            draw.line([(gx, 0), (gx, image.height)], fill=(255, 0, 255), width=1)
            draw.text((gx + 2, 2), str(gx), fill=(255, 0, 255))
        for gy in range(0, image.height, grid):
            draw.line([(0, gy), (image.width, gy)], fill=(255, 0, 255), width=1)
            draw.text((2, gy + 2), str(gy), fill=(255, 0, 255))
    output = shot_path(use_case)
    image.save(output)
    prune_shots()
    note = "" if scale == 1 else f" scaled={scale:.3f}; divide image coordinates by {scale:.3f} before clicking"
    print(
        f"{output} {target['w']}x{target['h']} origin=({target['x']},{target['y']}) "
        f"app={target['app']!r}{note}"
    )


def _target(app: str | None, screen: bool) -> Window | None:
    require_x11()
    window = None if screen else find_window(app)
    if window:
        activate_window(window)
    return window


def _absolute(window: Window | None, x: float, y: float) -> tuple[int, int]:
    if window:
        return round(window.x + x), round(window.y + y)
    return round(x), round(y)


def move(app: str | None, screen: bool, x: float, y: float) -> tuple[int, int]:
    window = _target(app, screen)
    point = _absolute(window, x, y)
    pointer_move(*point)
    return point


def click(app: str | None, screen: bool, x: float, y: float,
          double: bool = False, right: bool = False) -> None:
    point = move(app, screen, x, y)
    button = 3 if right else 1
    button_click(button, 2 if double else 1)
    print(f"clicked ({x:g},{y:g}) -> screen {point}")


def drag(app: str | None, screen: bool, x1: float, y1: float,
         x2: float, y2: float, steps: int = 15) -> None:
    window = _target(app, screen)
    start = _absolute(window, x1, y1)
    end = _absolute(window, x2, y2)
    pointer_move(*start)
    button_event(1, True)
    try:
        for index in range(1, steps + 1):
            ratio = index / steps
            x = round(start[0] + (end[0] - start[0]) * ratio)
            y = round(start[1] + (end[1] - start[1]) * ratio)
            pointer_move(x, y)
            time.sleep(0.02)
    finally:
        button_event(1, False)
    print(f"dragged ({x1:g},{y1:g}) -> ({x2:g},{y2:g})")


def type_text(app: str | None, text: str, delay_ms: int = 35) -> None:
    window = _target(app, False)
    assert window is not None
    type_keys(text, delay_ms)
    print(f"typed {text!r}")


_KEY_ALIASES = {
    "return": "Return", "enter": "Return", "escape": "Escape", "esc": "Escape",
    "backspace": "BackSpace", "delete": "Delete", "forwarddelete": "Delete",
    "left": "Left", "right": "Right", "up": "Up", "down": "Down",
    "pageup": "Page_Up", "pagedown": "Page_Down", "space": "space",
    "cmd": "ctrl", "command": "ctrl", "option": "alt",
}


def normalize_key_combo(combo: str) -> str:
    parts = [part.strip() for part in combo.split("+")]
    if not parts or any(not part for part in parts):
        raise SystemExit(f"invalid key combination {combo!r}")
    return "+".join(_KEY_ALIASES.get(part.casefold(), part) for part in parts)


def key(app: str | None, combo: str) -> None:
    window = _target(app, False)
    assert window is not None
    normalized = normalize_key_combo(combo)
    press_combo(normalized)
    print(f"key {normalized}")


def scroll(app: str | None, screen: bool, x: float, y: float,
           dx: float, dy: float) -> None:
    move(app, screen, x, y)
    actions: list[tuple[int, int]] = []
    if dy:
        actions.append((4 if dy > 0 else 5, max(1, math.ceil(abs(dy)))))
    if dx:
        actions.append((6 if dx < 0 else 7, max(1, math.ceil(abs(dx)))))
    for button, count in actions:
        button_click(button, count, 0.035)
    print(f"scrolled dx={dx:g} dy={dy:g}")


def parse_region(value: str) -> tuple[int, int, int, int]:
    try:
        values = tuple(int(part.strip()) for part in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("region must contain four integers: X,Y,W,H") from exc
    if len(values) != 4:
        raise argparse.ArgumentTypeError("region must contain four integers: X,Y,W,H")
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--app", default=os.environ.get("CU_APP"), help="app/class/title (default: $CU_APP or focused window)")
    parser.add_argument("--screen", action="store_true", help="use absolute screen coordinates")
    subs = parser.add_subparsers(dest="cmd", required=True)
    subs.add_parser("windows")
    subs.add_parser("activate")
    shot = subs.add_parser("screenshot")
    shot.add_argument("use_case")
    shot.add_argument("--grid", type=int, default=0)
    shot.add_argument("--region", type=parse_region)
    shot.add_argument("--full", action="store_true")
    tap = subs.add_parser("click")
    tap.add_argument("x", type=float); tap.add_argument("y", type=float)
    tap.add_argument("--double", action="store_true"); tap.add_argument("--right", action="store_true")
    motion = subs.add_parser("move"); motion.add_argument("x", type=float); motion.add_argument("y", type=float)
    pull = subs.add_parser("drag")
    for name in ("x1", "y1", "x2", "y2"): pull.add_argument(name, type=float)
    typed = subs.add_parser("type"); typed.add_argument("text")
    pressed = subs.add_parser("key"); pressed.add_argument("combo")
    wheel = subs.add_parser("scroll")
    for name in ("x", "y", "dx", "dy"): wheel.add_argument(name, type=float)
    args = parser.parse_args()

    if args.cmd == "windows":
        active = active_window_id()
        for window in list_windows():
            mark = "*" if window.id == active else " "
            print(
                f"{mark} {window.hex_id} {window.app:<20.20} {window.x:>5},{window.y:<5} "
                f"{window.w}x{window.h} pid={window.pid:<7} {window.title}"
            )
    elif args.cmd == "activate":
        window = find_window(args.app); activate_window(window); print(f"activated {window.app!r} {window.hex_id}")
    elif args.cmd == "screenshot":
        screenshot(args.app, args.use_case, args.grid, args.region, args.full, args.screen)
    elif args.cmd == "click": click(args.app, args.screen, args.x, args.y, args.double, args.right)
    elif args.cmd == "move": print("moved to screen", move(args.app, args.screen, args.x, args.y))
    elif args.cmd == "drag": drag(args.app, args.screen, args.x1, args.y1, args.x2, args.y2)
    elif args.cmd == "type":
        if args.screen: raise SystemExit("type requires a target window; omit --screen")
        type_text(args.app, args.text)
    elif args.cmd == "key":
        if args.screen: raise SystemExit("key requires a target window; omit --screen")
        key(args.app, args.combo)
    elif args.cmd == "scroll": scroll(args.app, args.screen, args.x, args.y, args.dx, args.dy)


if __name__ == "__main__":
    main()
