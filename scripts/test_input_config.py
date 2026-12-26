"""Offline contract checks for Tiny Bunny's two PortMaster input profiles."""
from pathlib import Path
import configparser
import unittest

ROOT = Path(__file__).resolve().parents[1]
GAMEDIR = ROOT / "port/tinybunny"

# Keep the original in-game bindings (directional focus, dialogue progression,
# rollback, skip, menus, mouse clicks and Ctrl). Only the analog mappings differ.
EXPECTED = {
    "back": "esc", "start": "esc", "a": "enter", "b": "esc",
    "x": "h", "y": "tab", "l1": "pageup", "r1": "pagedown",
    "l2": "mouse_left", "r2": "lctrl",
    "up": "up", "down": "down", "left": "left", "right": "right",
    "l3": "mouse_left", "r3": "mouse_right",
}

def read_config(name, legacy=False):
    data = (GAMEDIR / name).read_bytes()
    # PortMaster expects Unix line endings in the installed payload.
    # The ZIP builder normalizes CRLF; these source configs use LF already.
    assert b"\r" not in data, f"Unexpected CR in {name}"
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(("[legacy]\n" if legacy else "") + data.decode("ascii"))
    return parser

class TestInput(unittest.TestCase):
    def assert_buttons(self, cfg):
        self.assertEqual({key: cfg[key] for key in EXPECTED}, EXPECTED)

    def test_v1_mouse_and_buttons(self):
        cfg = read_config("tinybunny.gptk", legacy=True)["legacy"]
        self.assert_buttons(cfg)
        # One stick only: v1's parser picks left if both are bound.
        for direction in ("up", "down", "left", "right"):
            self.assertEqual(cfg[f"left_analog_{direction}"], f"mouse_movement_{direction}")
            self.assertNotIn(f"right_analog_{direction}", cfg)
        self.assertEqual(cfg.getint("mouse_scale"), 4096)  # old build fallback
        self.assertEqual(cfg.getint("deadzone_scale"), 8)
        self.assertEqual(cfg.getint("mouse_delay"), 16)

    def test_v2_both_sticks_and_buttons(self):
        cfg = read_config("tinybunny.gptk.ini")
        controls = cfg["controls"]
        self.assert_buttons(controls)
        self.assertEqual(controls["overlay"], "clear")
        self.assertEqual(controls["left_analog"], "mouse_movement")
        self.assertEqual(controls["right_analog"], "mouse_movement")
        opts = cfg["config"]
        self.assertEqual(opts["deadzone_mode"], "scaled_radial")
        self.assertEqual(opts.getint("deadzone"), 2500)
        self.assertEqual(opts.getint("mouse_delay"), 16)
        # gptokeyb2 uses this value as pixels per tick, NOT as the legacy divisor.
        self.assertEqual(opts.getint("deadzone_scale"), 10)
        self.assertNotIn("mouse_scale", opts)
        speed = opts.getint("deadzone_scale") * 1000 / opts.getint("mouse_delay")
        self.assertGreaterEqual(speed, 500)
        self.assertLessEqual(speed, 750)

if __name__ == "__main__":
    unittest.main()
