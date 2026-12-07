#!/usr/bin/env python3
"""Shared X11 helpers with command-line and pure-Python backends."""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class Window:
    id: int
    desktop: int
    pid: int
    x: int
    y: int
    w: int
    h: int
    wm_class: str
    host: str
    title: str

    @property
    def hex_id(self) -> str:
        return f"0x{self.id:08x}"

    @property
    def app(self) -> str:
        value = self.wm_class.split(".")[-1] if self.wm_class else ""
        return value or self.title.split(" — ")[-1] or "<unknown>"


def command(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise SystemExit(f"required command {name!r} not found; run setup.sh")
    return path


def has_command(name: str) -> bool:
    return shutil.which(name) is not None


def require_x11() -> str:
    display = os.environ.get("DISPLAY")
    session = os.environ.get("XDG_SESSION_TYPE", "").lower()
    if not display:
        raise SystemExit(
            "no X11 display is available ($DISPLAY is empty). Run this inside the desktop "
            "session, or start the bundled isolated Xvfb desktop"
        )
    if session == "wayland" and not os.environ.get("CU_ALLOW_XWAYLAND"):
        raise SystemExit(
            "this port controls X11 applications only. The current session is Wayland; "
            "log in with an Xorg session, or set CU_ALLOW_XWAYLAND=1 to control only "
            "Xwayland windows"
        )
    return display


def run(args: list[str], *, check: bool = True, text: bool = True, **kwargs):
    try:
        return subprocess.run(args, check=check, text=text, **kwargs)
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip() if text else ""
        raise SystemExit(f"command failed ({' '.join(args[:2])}): {detail or exc.returncode}") from exc


def parse_wmctrl(output: str) -> list[Window]:
    """Parse `wmctrl -lxpG`; titles may contain arbitrary spaces."""
    windows: list[Window] = []
    for line in output.splitlines():
        fields = line.split(None, 9)
        if len(fields) < 9:
            continue
        if len(fields) == 9:
            fields.append("")
        wid, desktop, pid, x, y, width, height, wm_class, host, title = fields
        try:
            windows.append(Window(
                id=int(wid, 16), desktop=int(desktop), pid=int(pid),
                x=int(x), y=int(y), w=int(width), h=int(height),
                wm_class=wm_class, host=host, title=title,
            ))
        except ValueError:
            continue
    return windows


def _display():
    require_x11()
    try:
        from Xlib import display
        return display.Display()
    except ImportError as exc:
        raise SystemExit("python-xlib is missing; run setup.sh") from exc
    except Exception as exc:
        raise SystemExit(f"cannot connect to X11 display {os.environ.get('DISPLAY')!r}: {exc}") from exc


def _property_text(window, display, name: str, property_type: str | None = None) -> str:
    try:
        atom = display.intern_atom(name)
        type_atom = display.intern_atom(property_type) if property_type else 0
        prop = window.get_full_property(atom, type_atom)
        if not prop or prop.value is None:
            return ""
        value = prop.value
        if isinstance(value, bytes):
            return value.decode("utf-8", "replace").rstrip("\0")
        return str(value)
    except Exception:
        return ""


def _list_windows_native() -> list[Window]:
    from Xlib import X, Xatom
    display = _display()
    root = display.screen().root
    result: list[Window] = []
    try:
        children = root.query_tree().children
        for child in children:
            try:
                attrs = child.get_attributes()
                geometry = child.get_geometry()
                if attrs.map_state != X.IsViewable or geometry.width <= 20 or geometry.height <= 20:
                    continue
                translated = child.translate_coords(root, 0, 0)
                title = _property_text(child, display, "_NET_WM_NAME", "UTF8_STRING")
                if not title:
                    title = child.get_wm_name() or ""
                classes = child.get_wm_class() or ()
                wm_class = ".".join(str(value) for value in classes)
                pid_prop = child.get_full_property(display.intern_atom("_NET_WM_PID"), Xatom.CARDINAL)
                pid = int(pid_prop.value[0]) if pid_prop is not None and len(pid_prop.value) else 0
                host = child.get_wm_client_machine() or ""
                result.append(Window(
                    id=child.id, desktop=0, pid=pid,
                    x=int(translated.x), y=int(translated.y),
                    w=int(geometry.width), h=int(geometry.height),
                    wm_class=wm_class, host=str(host), title=str(title),
                ))
            except Exception:
                continue
    finally:
        display.close()
    return result


def list_windows() -> list[Window]:
    require_x11()
    if has_command("wmctrl"):
        result = run([command("wmctrl"), "-lxpG"], capture_output=True)
        return parse_wmctrl(result.stdout)
    return _list_windows_native()


def active_window_id() -> int | None:
    require_x11()
    if has_command("xdotool"):
        result = run([command("xdotool"), "getactivewindow"], check=False, capture_output=True)
        try:
            return int(result.stdout.strip()) if result.returncode == 0 else None
        except ValueError:
            return None
    display = _display()
    try:
        root = display.screen().root
        atom = display.intern_atom("_NET_ACTIVE_WINDOW")
        prop = root.get_full_property(atom, 0)
        if prop is not None and len(prop.value):
            return int(prop.value[0])
        focus = display.get_input_focus().focus
        return int(focus.id) if hasattr(focus, "id") and focus.id != root.id else None
    finally:
        display.close()


def frontmost_window() -> Window | None:
    active = active_window_id()
    windows = list_windows()
    return next((w for w in windows if w.id == active), windows[-1] if windows else None)


def find_window(app: str | None) -> Window:
    windows = [w for w in list_windows() if w.w > 20 and w.h > 20]
    if not windows:
        raise SystemExit("no visible X11 windows found")
    if not app:
        active = active_window_id()
        return next((w for w in windows if w.id == active), windows[-1])
    needle = app.casefold()
    exact = [w for w in windows if needle in {w.app.casefold(), w.wm_class.casefold(), w.title.casefold()}]
    partial = [w for w in windows if any(needle in value.casefold() for value in (w.app, w.wm_class, w.title))]
    matches = exact or partial
    if not matches:
        choices = ", ".join(sorted({w.app for w in windows}))
        raise SystemExit(f"no visible X11 window matches {app!r}; available apps: {choices}")
    active = active_window_id()
    return next((w for w in matches if w.id == active), matches[-1])


def activate_window(window: Window) -> None:
    if has_command("wmctrl"):
        run([command("wmctrl"), "-ia", window.hex_id], check=False, capture_output=True)
    else:
        from Xlib import X, Xatom
        display = _display()
        try:
            root = display.screen().root
            target = display.create_resource_object("window", window.id)
            target.configure(stack_mode=X.Above)
            target.set_input_focus(X.RevertToParent, X.CurrentTime)
            root.change_property(display.intern_atom("_NET_ACTIVE_WINDOW"), Xatom.WINDOW, 32, [window.id])
            display.sync()
        finally:
            display.close()
    time.sleep(0.1)


def screen_size() -> tuple[int, int]:
    require_x11()
    if has_command("xdotool"):
        result = run([command("xdotool"), "getdisplaygeometry"], capture_output=True)
        match = re.fullmatch(r"\s*(\d+)\s+(\d+)\s*", result.stdout)
        if not match:
            raise SystemExit("xdotool returned an invalid display geometry")
        return int(match.group(1)), int(match.group(2))
    display = _display()
    try:
        screen = display.screen()
        return int(screen.width_in_pixels), int(screen.height_in_pixels)
    finally:
        display.close()


def _native_fake(event_type, detail: int = 0, *, x: int = 0, y: int = 0) -> None:
    from Xlib.ext import xtest
    display = _display()
    try:
        kwargs = {"x": x, "y": y} if x or y else {}
        xtest.fake_input(display, event_type, detail, **kwargs)
        display.sync()
    finally:
        display.close()


def pointer_move(x: int, y: int) -> None:
    if has_command("xdotool"):
        run([command("xdotool"), "mousemove", "--sync", str(x), str(y)], capture_output=True)
        return
    from Xlib import X
    _native_fake(X.MotionNotify, x=x, y=y)


def button_event(button: int, pressed: bool) -> None:
    if has_command("xdotool"):
        action = "mousedown" if pressed else "mouseup"
        run([command("xdotool"), action, str(button)], capture_output=True)
        return
    from Xlib import X
    _native_fake(X.ButtonPress if pressed else X.ButtonRelease, button)


def button_click(button: int = 1, count: int = 1, delay: float = 0.08) -> None:
    for _ in range(count):
        button_event(button, True); time.sleep(0.03); button_event(button, False); time.sleep(delay)


def _keycode_and_shift(display, keysym: int) -> tuple[int, bool]:
    keycode = display.keysym_to_keycode(keysym)
    if not keycode:
        return 0, False
    mapping = display.get_keyboard_mapping(keycode, 1)[0]
    shift = len(mapping) > 1 and mapping[1] == keysym and mapping[0] != keysym
    return keycode, shift


def _native_key(keysym_name: str, modifiers: list[str] | None = None) -> None:
    from Xlib import X, XK
    from Xlib.ext import xtest
    display = _display()
    modifier_names = {"ctrl": "Control_L", "alt": "Alt_L", "shift": "Shift_L", "super": "Super_L", "meta": "Meta_L"}
    try:
        codes = []
        for modifier in modifiers or []:
            symbol = XK.string_to_keysym(modifier_names.get(modifier.casefold(), modifier))
            code = display.keysym_to_keycode(symbol)
            if not code:
                raise SystemExit(f"X11 keyboard has no key for modifier {modifier!r}")
            codes.append(code)
        symbol = XK.string_to_keysym(keysym_name)
        if not symbol and len(keysym_name) == 1:
            symbol = ord(keysym_name)
        keycode, needs_shift = _keycode_and_shift(display, symbol)
        if not keycode:
            raise SystemExit(f"X11 keyboard cannot type {keysym_name!r}")
        if needs_shift and "shift" not in [m.casefold() for m in (modifiers or [])]:
            shift_code = display.keysym_to_keycode(XK.string_to_keysym("Shift_L"))
            codes.append(shift_code)
        for code in codes: xtest.fake_input(display, X.KeyPress, code)
        xtest.fake_input(display, X.KeyPress, keycode)
        xtest.fake_input(display, X.KeyRelease, keycode)
        for code in reversed(codes): xtest.fake_input(display, X.KeyRelease, code)
        display.sync()
    finally:
        display.close()


def type_keys(text: str, delay_ms: int = 35) -> None:
    if has_command("xdotool"):
        run([command("xdotool"), "type", "--clearmodifiers", "--delay", str(delay_ms), "--", text], capture_output=True)
        return
    aliases = {"\n": "Return", "\t": "Tab", " ": "space"}
    for character in text:
        _native_key(aliases.get(character, character))
        time.sleep(delay_ms / 1000)


def press_combo(combo: str) -> None:
    if has_command("xdotool"):
        run([command("xdotool"), "key", "--clearmodifiers", combo], capture_output=True)
        return
    parts = combo.split("+")
    _native_key(parts[-1], parts[:-1])


def display_environment_summary() -> str:
    return f"DISPLAY={os.environ.get('DISPLAY', '')!r} XDG_SESSION_TYPE={os.environ.get('XDG_SESSION_TYPE', '')!r}"
