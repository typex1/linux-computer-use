import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))

import x11
from cu import normalize_key_combo, parse_region


class WindowParsingTests(unittest.TestCase):
    def test_wmctrl_parser_preserves_spaced_title(self):
        output = "0x03a00007  0 4242 10 20 800 600 code.Code host Project Name — Visual Studio Code\n"
        windows = x11.parse_wmctrl(output)
        self.assertEqual(len(windows), 1)
        self.assertEqual(windows[0].id, 0x03A00007)
        self.assertEqual(windows[0].wm_class, "code.Code")
        self.assertEqual(windows[0].app, "Code")
        self.assertEqual(windows[0].title, "Project Name — Visual Studio Code")
        self.assertEqual((windows[0].x, windows[0].y, windows[0].w, windows[0].h), (10, 20, 800, 600))

    def test_wmctrl_parser_allows_empty_title(self):
        output = "0x01e00001  1 99 0 0 640 480 app.App host\n"
        windows = x11.parse_wmctrl(output)
        self.assertEqual(windows[0].title, "")


class InputParsingTests(unittest.TestCase):
    def test_key_aliases(self):
        self.assertEqual(normalize_key_combo("cmd+return"), "ctrl+Return")
        self.assertEqual(normalize_key_combo("CTRL+shift+left"), "CTRL+shift+Left")

    def test_region(self):
        self.assertEqual(parse_region("10,20,300,400"), (10, 20, 300, 400))

    def test_bad_region(self):
        with self.assertRaises(Exception):
            parse_region("10,20,300")


if __name__ == "__main__":
    unittest.main()
