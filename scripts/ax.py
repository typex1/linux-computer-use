#!/usr/bin/env python3
"""AT-SPI accessibility inspection and semantic actions on Linux.

AT-SPI works in X11 and Wayland sessions. Coordinate-click fallback is X11
only, including an explicit Xwayland opt-in under Wayland.

Examples:
  ax.py apps
  ax.py --app Firefox tree --depth 12
  ax.py --app Calculator find "7" --role button --exact
  ax.py --app Calculator click "7" --role button --exact
  ax.py focused
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import time
from dataclasses import dataclass
from typing import Any, Callable, Iterable

try:
    import pyatspi
except ImportError:
    pyatspi = None

from x11 import activate_window, button_click, find_window, pointer_move

MAX_NODES = 5000
FOLD_ROLES = {"application", "panel", "section", "filler", "scroll pane", "layered pane", "unknown"}
TEXT_ROLES = {"entry", "text", "label", "paragraph", "static", "document text", "password text"}
ROLE_ALIASES = {
    "button": {"button", "push button", "toggle button"},
    "checkbox": {"check box", "checkbox"},
    "radio": {"radio button", "radio"},
    "textfield": {"entry", "text", "password text"},
    "window": {"frame", "window", "dialog"},
}


def require_atspi():
    if pyatspi is None:
        raise SystemExit(
            "Python AT-SPI bindings are missing. Install python3-gi and the distro's "
            "AT-SPI Python package, then create the venv with --system-site-packages"
        )
    try:
        desktop = pyatspi.Registry.getDesktop(0)
        _ = desktop.childCount
        return desktop
    except Exception as exc:
        raise SystemExit(
            "cannot connect to the AT-SPI accessibility bus. Run this as the logged-in "
            "desktop user and enable toolkit accessibility"
        ) from exc


def safe(getter: Callable[[], Any], default=None):
    try:
        return getter()
    except Exception:
        return default


def role_of(element) -> str:
    return str(safe(element.getRoleName, "unknown") or "unknown").casefold()


def attrs_of(element) -> dict[str, str]:
    values = safe(element.getAttributes, []) or []
    result: dict[str, str] = {}
    for item in values:
        if ":" in item:
            key, value = item.split(":", 1)
            result[key] = value
    return result


def text_of(element) -> str:
    parts: list[str] = []
    for value in (safe(lambda: element.name, ""), safe(lambda: element.description, "")):
        value = str(value or "").strip()
        if value and value not in parts:
            parts.append(value)

    role = role_of(element)
    if role in TEXT_ROLES:
        text = safe(lambda: element.queryText().getText(0, min(element.queryText().characterCount, 500)), "")
        text = str(text or "").strip().replace("\n", " ")
        if text and text not in parts:
            parts.append(text)
    value = safe(lambda: element.queryValue().currentValue)
    if value is not None and str(value) not in parts:
        parts.append(str(value))
    attributes = attrs_of(element)
    for key in ("placeholder-text", "placeholder", "accessible-placeholder"):
        value = attributes.get(key, "").strip()
        if value and value not in parts:
            parts.append(value)
    return " | ".join(parts)


def children(element) -> list:
    count = safe(lambda: element.childCount, 0) or 0
    result = []
    for index in range(min(int(count), MAX_NODES)):
        child = safe(lambda index=index: element.getChildAtIndex(index))
        if child is not None:
            result.append(child)
    return result


def frame(element) -> tuple[int, int, int, int] | None:
    extents = safe(lambda: element.queryComponent().getExtents(pyatspi.DESKTOP_COORDS))
    if extents is None:
        return None
    values = (int(extents.x), int(extents.y), int(extents.width), int(extents.height))
    if values[2] <= 0 or values[3] <= 0:
        return None
    return values


def has_state(element, state) -> bool:
    return bool(safe(lambda: element.getState().contains(state), False))


def state_of(element) -> str:
    bits: list[str] = []
    checks = (
        ("disabled", pyatspi.STATE_ENABLED, True),
        ("focused", pyatspi.STATE_FOCUSED, False),
        ("selected", pyatspi.STATE_SELECTED, False),
        ("checked", pyatspi.STATE_CHECKED, False),
        ("expanded", pyatspi.STATE_EXPANDED, False),
    )
    for label, state, invert in checks:
        present = has_state(element, state)
        if (not present) if invert else present:
            bits.append(label)
    return " ".join(bits)


def app_pid(app) -> int:
    for method in ("get_process_id", "getProcessId"):
        fn = getattr(app, method, None)
        if fn:
            value = safe(fn, 0)
            if value:
                return int(value)
    return 0


def applications(desktop=None) -> list:
    desktop = desktop or require_atspi()
    return children(desktop)


def application(name: str):
    apps = applications()
    needle = name.casefold()
    exact = [app for app in apps if str(safe(lambda app=app: app.name, "")).casefold() == needle]
    partial = [app for app in apps if needle in str(safe(lambda app=app: app.name, "")).casefold()]
    matches = exact or partial
    if not matches:
        names = ", ".join(str(safe(lambda app=app: app.name, "?")) for app in apps)
        raise SystemExit(f"no accessible app matches {name!r}; available apps: {names}")
    return matches[0]


def walk(root, max_depth: int, visit: Callable, *, max_nodes: int = MAX_NODES) -> None:
    count = 0
    stack = [(root, 0, "")]
    while stack and count < max_nodes:
        element, depth, path = stack.pop()
        count += 1
        descend = visit(element, depth, path)
        if descend is False or depth >= max_depth:
            continue
        kids = children(element)
        for index in range(len(kids) - 1, -1, -1):
            stack.append((kids[index], depth + 1, f"{path}/{index}"))


def normalized_role(value: str) -> str:
    return re.sub(r"[\s_-]+", "", value.casefold().removeprefix("ax"))


def role_matches(actual: str, requested: str | None) -> bool:
    if not requested:
        return True
    actual_cf = actual.casefold()
    request_cf = requested.casefold().removeprefix("ax")
    accepted = ROLE_ALIASES.get(request_cf, {request_cf})
    return normalized_role(actual_cf) in {normalized_role(item) for item in accepted}


@dataclass
class Hit:
    element: Any
    role: str
    text: str
    frame: tuple[int, int, int, int] | None
    state: str


def find(app_name: str, text: str, role: str | None = None,
         max_depth: int = 80, exact: bool = False) -> list[Hit]:
    root = application(app_name)
    expression = r"^(?:" + re.escape(text) + r")(?:\s*\|.*)?$" if exact else re.escape(text)
    pattern = re.compile(expression, re.IGNORECASE)
    hits: list[Hit] = []

    def visit(element, depth, path):
        actual_role = role_of(element)
        if not role_matches(actual_role, role):
            return True
        value = text_of(element)
        if value and pattern.search(value):
            hits.append(Hit(element, actual_role, value, frame(element), state_of(element)))
        return True

    walk(root, max_depth, visit)
    return hits


def fmt_hit(hit: Hit, index: int | None = None) -> str:
    prefix = f"[{index}] " if index is not None else ""
    bounds = f"@({hit.frame[0]},{hit.frame[1]} {hit.frame[2]}x{hit.frame[3]})" if hit.frame else ""
    return f"{prefix}{hit.role} {hit.text!r} {hit.state} {bounds}".rstrip()


def action_names(element) -> list[str]:
    interface = safe(element.queryAction)
    if interface is None:
        return []
    count = safe(lambda: interface.nActions, 0) or 0
    return [str(safe(lambda i=i: interface.getName(i), "")) for i in range(int(count))]


def coordinate_fallback_available() -> bool:
    """Return whether a semantic miss may fall back to X11 coordinates."""
    session = os.environ.get("XDG_SESSION_TYPE", "").casefold()
    return session != "wayland" or bool(os.environ.get("CU_ALLOW_XWAYLAND"))


def press(element) -> str:
    interface = safe(element.queryAction)
    if interface is not None:
        names = action_names(element)
        preferred = ("click", "press", "activate", "toggle", "open")
        for wanted in preferred:
            for index, name in enumerate(names):
                if name.casefold() == wanted:
                    if safe(lambda: interface.doAction(index), False) is not False:
                        return f"AT-SPI:{name}"
        if names and safe(lambda: interface.doAction(0), False) is not False:
            return f"AT-SPI:{names[0]}"
    if not coordinate_fallback_available():
        raise SystemExit(
            "element exposes no usable AT-SPI action. Coordinate fallback is unavailable "
            "for native Wayland windows; do not set CU_ALLOW_XWAYLAND unless the target "
            "is known to be an Xwayland application"
        )
    bounds = frame(element)
    if not bounds:
        raise SystemExit("element has no AT-SPI action and no clickable frame")
    x = bounds[0] + bounds[2] // 2
    y = bounds[1] + bounds[3] // 2
    pointer_move(x, y)
    button_click(1)
    return f"click@({x},{y})"


def show_tree(app_name: str, max_depth: int, show_all: bool) -> None:
    root = application(app_name)
    printed_depth: dict[str, int] = {"": 0}

    def visit(element, depth, path):
        role = role_of(element)
        text = text_of(element)
        if not show_all and role in FOLD_ROLES and not text:
            shown = printed_depth.get(path.rsplit("/", 1)[0], 0)
            printed_depth[path] = shown
            return True
        parent = path.rsplit("/", 1)[0] if path else ""
        shown = printed_depth.get(parent, 0)
        bounds = frame(element)
        bound_text = f"@({bounds[0]},{bounds[1]} {bounds[2]}x{bounds[3]})" if bounds else ""
        actions = action_names(element)
        action_text = f" actions={','.join(actions)}" if actions else ""
        print(f"{'  ' * shown}{role} {text!r} {state_of(element)} {bound_text}{action_text}".rstrip())
        printed_depth[path] = shown + 1
        return True

    walk(root, max_depth, visit)


def focused() -> None:
    desktop = require_atspi()
    active_app = None
    focused_element = None
    for app in applications(desktop):
        if has_state(app, pyatspi.STATE_ACTIVE):
            active_app = app
        def visit(element, depth, path):
            nonlocal focused_element
            if has_state(element, pyatspi.STATE_FOCUSED):
                focused_element = element
                return False
            return focused_element is None
        walk(app, 80, visit)
        if focused_element:
            active_app = app
            break
    if not active_app:
        print("app: none")
        return
    print(f"app: {safe(lambda: active_app.name, '?')} pid={app_pid(active_app)}")
    if focused_element:
        hit = Hit(focused_element, role_of(focused_element), text_of(focused_element), frame(focused_element), state_of(focused_element))
        print("element:", fmt_hit(hit))
    else:
        print("element: none exposed as focused")


def menu_hits(text: str | None = None) -> list[Hit]:
    pattern = re.compile(re.escape(text), re.IGNORECASE) if text else None
    hits: list[Hit] = []
    menu_roles = {"menu bar", "menu", "menu item", "check menu item", "radio menu item"}
    for app in applications():
        def visit(element, depth, path):
            role = role_of(element)
            value = text_of(element)
            if role in menu_roles and (pattern is None or pattern.search(value)):
                hits.append(Hit(element, role, value, frame(element), state_of(element)))
            return True
        walk(app, 30, visit)
    return hits


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--app")
    subs = parser.add_subparsers(dest="cmd", required=True)
    subs.add_parser("apps")
    tree = subs.add_parser("tree"); tree.add_argument("--depth", type=int, default=12); tree.add_argument("--all", action="store_true")
    locate = subs.add_parser("find"); locate.add_argument("text"); locate.add_argument("--role"); locate.add_argument("--exact", action="store_true")
    tap = subs.add_parser("click"); tap.add_argument("text"); tap.add_argument("--role"); tap.add_argument("--exact", action="store_true"); tap.add_argument("--nth", type=int, default=0)
    subs.add_parser("menubar")
    menu = subs.add_parser("menubar-click"); menu.add_argument("text")
    subs.add_parser("focused")
    args = parser.parse_args()

    if args.cmd == "apps":
        for app in applications():
            print(f"{app_pid(app):>7}  {safe(lambda app=app: app.name, '?')}")
    elif args.cmd == "focused":
        focused()
    elif args.cmd == "menubar":
        for index, hit in enumerate(menu_hits()): print(fmt_hit(hit, index))
    elif args.cmd == "menubar-click":
        hits = menu_hits(args.text)
        if not hits: raise SystemExit(f"no menu item matches {args.text!r}")
        print(f"{fmt_hit(hits[0])} -> {press(hits[0].element)}")
    else:
        if not args.app: raise SystemExit("--app NAME is required")
        if args.cmd == "tree":
            show_tree(args.app, args.depth, args.all)
        else:
            hits = find(args.app, args.text, args.role, exact=args.exact)
            if args.cmd == "find":
                for index, hit in enumerate(hits): print(fmt_hit(hit, index))
            elif args.cmd == "click":
                if not hits: raise SystemExit(f"no element matches {args.text!r}")
                if args.nth < 0 or args.nth >= len(hits):
                    for index, hit in enumerate(hits): print(fmt_hit(hit, index))
                    raise SystemExit(f"--nth {args.nth} is out of range")
                try:
                    activate_window(find_window(args.app))
                except SystemExit:
                    pass
                time.sleep(0.1)
                hit = hits[args.nth]
                print(f"{fmt_hit(hit)} -> {press(hit.element)}")


if __name__ == "__main__":
    main()
