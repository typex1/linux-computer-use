# Demonstrated workflow: isolated browser form entry

This run used the bundled Xvfb desktop at 1440×900. It did not attach to the
user's desktop or browser profile.

## Goal

Open a local weather form, identify its Chromium window, enter `Los Angeles`,
and verify the field visually before submitting anything.

## Command transcript

```bash
$ ./virtual-desktop.sh start
started isolated desktop :100 (1440x900x24)

$ ./virtual-desktop.sh browser file:///awslabs/index.html
started Chromium on :100 at file:///awslabs/index.html

$ ./virtual-desktop.sh tool cu.py windows
* 0x00400003 Chromium-browser         0,0     1400x860 pid=122160  Weather App - Google Chrome for Testing

$ ./virtual-desktop.sh tool cu.py --app Chromium click 500 315
clicked (500,315) -> screen (500, 315)

$ ./virtual-desktop.sh tool cu.py --app Chromium type "Los Angeles"
typed 'Los Angeles'

$ ./virtual-desktop.sh tool cu.py --screen screenshot typed-city --full
.../.computer-use/screenshots/cu_typed-city.png 1440x900 origin=(0,0) app='<screen>'
```

The run stopped before pressing **GET WEATHER**, because form submission was
not needed to verify input behavior.

![Chromium in Xvfb with Los Angeles entered in the weather form](images/virtual-browser-typed.png)

## What this demonstrates

- `virtual-desktop.sh` isolates the test from the logged-in desktop.
- Window lookup accepts an application-class substring.
- Window-relative click and typing reach the intended field.
- A post-action screenshot verifies visible state instead of assuming success.

This run exercises the X11 fallback layer. It does not demonstrate native
Wayland capture or AT-SPI availability inside Xvfb.
