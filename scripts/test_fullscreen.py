"""Offline regression for full-screen viewport + GL2 pointer coordinates."""
import os
from pathlib import Path
import re
from textwrap import dedent
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "port/tinybunny/patches/zz_portmaster.rpy"
LAUNCHER = ROOT / "port/Tiny Bunny.sh"


def view_size(mode):
    # Compile the actual portmaster function, not a copied implementation.
    source = RUNTIME.read_text(encoding="utf-8")
    start = source.index("    def portmaster_view_size(")
    end = source.index("    config.adjust_view_size = portmaster_view_size", start)
    code = dedent(source[start:end])
    scope = dict(os=os, config=SimpleNamespace(screen_width=1920, screen_height=1080))
    with patch.dict(os.environ, {}, clear=True):
        if mode is not None:
            os.environ["TB_ASPECT"] = mode
        exec(code, scope)
    return scope["portmaster_view_size"]


def gl2_virtual_box(virtual, physical, view):
    # Formula from the bundled Ren'Py GL2Draw set_mode in upstream
    # 8.3.4.24120703: adjust_view_size -> physical/virtual padding.
    vw, vh = virtual
    pw, ph = physical
    w, h = view
    xpad = (pw - w) * vw / w
    ypad = (ph - h) * vh / h
    return -xpad / 2, -ypad / 2, vw + xpad, vh + ypad


def physical_to_virtual(point, physical, box):
    # GL2Draw.translate_point.
    return tuple(origin + extent * p / screen for p, screen, origin, extent in
                 zip(point, physical, box[:2], box[2:]))


def virtual_to_physical(point, physical, box):
    # GL2Draw.untranslate_point.
    return tuple((p - origin) / extent * screen for p, screen, origin, extent in
                 zip(point, physical, box[:2], box[2:]))


class FullscreenTests(unittest.TestCase):
    def test_default_and_explicit_modes(self):
        for mode, expected in ((None, (640, 480)), ("stretch", (640, 480)),
                               ("fit", (640, 360)), ("zoom", (853, 480))):
            with self.subTest(mode=mode):
                self.assertEqual(view_size(mode)(640, 480), expected)

    def test_no_bars_and_mouse_mapping(self):
        physical, virtual = (640, 480), (1920, 1080)
        box = gl2_virtual_box(virtual, physical, view_size(None)(*physical))
        self.assertEqual(box, (0, 0, *virtual))
        for pixel, virtual_point in (((0, 0), (0, 0)),
                                     ((320, 240), (960, 540)),
                                     ((640, 480), (1920, 1080)),
                                     ((100, 400), (300, 900))):
            actual = physical_to_virtual(pixel, physical, box)
            for x, y in zip(actual, virtual_point):
                self.assertAlmostEqual(x, y)
            for x, y in zip(virtual_to_physical(actual, physical, box), pixel):
                self.assertAlmostEqual(x, y)

    def test_fit_retains_letterbox_and_mouse_transform(self):
        physical, virtual = (640, 480), (1920, 1080)
        box = gl2_virtual_box(virtual, physical, view_size("fit")(*physical))
        self.assertEqual(physical_to_virtual((0, 60), physical, box), (0, 0))
        self.assertEqual(physical_to_virtual((640, 420), physical, box), virtual)
        self.assertEqual(virtual_to_physical((960, 540), physical, box), (320, 240))

    def test_launcher_defaults_preserve_memory(self):
        script = LAUNCHER.read_text(encoding="utf-8")
        self.assertEqual(re.findall(r'^export TB_ASPECT="\$\{TB_ASPECT:-(.*?)\}"$', script, re.M),
                         ["stretch"])
        self.assertEqual(re.findall(r'^export TB_TEXTURE_SCALE="\$\{TB_TEXTURE_SCALE:-(.*?)\}"$', script, re.M),
                         ["3"])
        self.assertIn("_preferences.fullscreen = True", RUNTIME.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
