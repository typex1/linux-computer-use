#!/usr/bin/env python3
"""A tiny focus-follows-pointer X11 window manager for isolated Xvfb sessions."""
from __future__ import annotations

import signal
import sys

from Xlib import X, Xatom, display, error


class TinyWM:
    def __init__(self):
        self.display = display.Display()
        self.root = self.display.screen().root
        self.active_atom = self.display.intern_atom("_NET_ACTIVE_WINDOW")
        self.running = True

    def make_active(self, window):
        try:
            window.configure(stack_mode=X.Above)
            window.set_input_focus(X.RevertToPointerRoot, X.CurrentTime)
            self.root.change_property(self.active_atom, Xatom.WINDOW, 32, [window.id])
            self.display.flush()
        except error.XError:
            pass

    def manage(self, window):
        try:
            window.change_attributes(event_mask=X.EnterWindowMask | X.FocusChangeMask)
            window.map()
            self.make_active(window)
        except error.XError:
            pass

    def start(self):
        self.display.set_error_handler(lambda *_: None)
        self.root.change_attributes(
            event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask | X.PropertyChangeMask
        )
        self.root.change_property(self.display.intern_atom("_NET_SUPPORTED"), Xatom.ATOM, 32, [self.active_atom])
        for window in self.root.query_tree().children:
            if window.get_attributes().map_state == X.IsViewable:
                self.manage(window)
        self.display.sync()
        while self.running:
            event = self.display.next_event()
            if event.type == X.MapRequest:
                self.manage(event.window)
            elif event.type == X.ConfigureRequest:
                values = {}
                fields = (
                    (X.CWX, "x"), (X.CWY, "y"), (X.CWWidth, "width"),
                    (X.CWHeight, "height"), (X.CWBorderWidth, "border_width"),
                    (X.CWSibling, "sibling"), (X.CWStackMode, "stack_mode"),
                )
                for mask, name in fields:
                    if event.value_mask & mask:
                        values[name] = getattr(event, name)
                try:
                    event.window.configure(**values)
                    self.display.flush()
                except error.XError:
                    pass
            elif event.type == X.EnterNotify:
                self.make_active(event.window)
            elif event.type == X.ClientMessage and event.client_type == self.active_atom:
                self.make_active(event.window)

    def stop(self, *_):
        self.running = False
        # Wake next_event by sending a harmless client message to the root.
        try:
            from Xlib.protocol import event
            wake = event.ClientMessage(window=self.root, client_type=self.active_atom, data=(32, [0, 0, 0, 0, 0]))
            self.root.send_event(wake)
            self.display.flush()
        except Exception:
            pass


if __name__ == "__main__":
    wm = TinyWM()
    signal.signal(signal.SIGTERM, wm.stop)
    signal.signal(signal.SIGINT, wm.stop)
    try:
        wm.start()
    except error.BadAccess:
        sys.exit("another window manager already owns this display")
