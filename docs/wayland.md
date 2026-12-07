# Wayland support and roadmap

## What works now

AT-SPI is independent of X11. In a native Wayland session, `ax.py` can:

- list accessible applications;
- inspect accessibility trees, labels, roles, values, and state;
- find controls; and
- invoke actions that the application exposes through AT-SPI.

This path uses the desktop user's accessibility bus. It does not need global
screen capture or synthetic pointer access.

## Current boundary

The pixel backend uses ImageMagick's X11 capture plus `xdotool` or XTEST input.
Those mechanisms cannot see or control native Wayland windows. The skill
therefore blocks pixel tools by default when `XDG_SESSION_TYPE=wayland`.

`CU_ALLOW_XWAYLAND=1` is a narrow opt-in for applications that are known to run
through Xwayland. It must not be treated as general Wayland support. When an
AT-SPI element has no semantic action, `ax.py` also refuses a coordinate
fallback unless this opt-in is present.

## Planned native path

Native Wayland support needs separate capture and input adapters rather than a
flag on the X11 backend:

1. **Capture:** evaluate the XDG Desktop Portal screenshot and screencast APIs.
   Portals provide compositor-mediated access and preserve the user's consent
   boundary, but interaction and unattended-session behavior vary by desktop.
2. **Text and pointer input:** evaluate compositor protocols through `wtype`
   where supported, and Linux `uinput` through `ydotool` where explicit daemon
   setup is acceptable. `wtype` is not universal, while `ydotool` adds a
   privileged system component and therefore cannot be enabled silently.
3. **Window targeting:** map portal streams and AT-SPI applications to a stable
   target without assuming that global coordinates are available.
4. **Safety:** require explicit setup and report which compositor, portal, and
   input backend will receive each action. Never downgrade from a denied portal
   request to a broader input mechanism.
5. **Tests:** add GNOME and KDE integration runs covering semantic-only actions,
   user-approved capture, denied capture, native input, and mixed
   Wayland/Xwayland desktops.

No native input backend will become the default until it can preserve the
current target selection and verification rules across supported desktops.
