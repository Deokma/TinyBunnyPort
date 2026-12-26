"""Offline regression for the short-animation prewarm; no proprietary assets."""
import importlib.util
import os
import pathlib
import sys
import types
import unittest
from unittest.mock import patch

PATCH = pathlib.Path(__file__).resolve().parents[1] / "port/tinybunny/patches/zz_animation.rpe.py"


class Image:
    def __init__(self, filename):
        self.filename = filename


class Clip:
    def __init__(self, files):
        self.images = files + [object()]
        self.delays = [0.1] * 10 + [5.1]
        self.anim_timebase = True

    def render(self, width, height, st, at):
        return (width, height, st, at)


class Box:
    def __init__(self, *children):
        self.children = children

    def visit(self):
        return self.children


class Cache:
    def __init__(self):
        self.cache = {}
        self.calls = []
        self.ready = True

    def get(self, image, texture=False):
        assert texture
        self.calls.append(image)
        self.cache[image] = types.SimpleNamespace(texture=object())

    def cleanout(self):
        return self.ready


class AnimationTests(unittest.TestCase):
    def setUp(self):
        self.cache = Cache()
        self.show_calls = []
        self.files = [Image("locate/forest/pole/volk/Beast_%d.png" % n) for n in range(1, 11)]
        self.clip = Clip(self.files)
        self.root = Box(Box(self.clip))
        self.renpy = types.ModuleType("renpy")
        self.renpy.ast = types.ModuleType("renpy.ast")
        self.renpy.ast.show_imspec = lambda spec, atl: self.show_calls.append((spec, atl))
        self.renpy.display = types.ModuleType("renpy.display")
        self.renpy.display.anim = types.ModuleType("renpy.display.anim")
        # Each test has a fresh class so hooks never accumulate.
        self.renpy.display.anim.TransitionAnimation = type("RuntimeClip", (Clip,), {})
        runtime_clip = self.renpy.display.anim.TransitionAnimation(self.files)
        self.clip = runtime_clip
        self.root = Box(Box(runtime_clip))
        self.renpy.display.image = types.ModuleType("renpy.display.image")
        self.renpy.display.image.images = {("dancing2", "animal_wolf2"): self.root}
        self.renpy.display.im = types.ModuleType("renpy.display.im")
        self.renpy.display.im.Image = Image
        self.renpy.display.im.cache = self.cache
        self.renpy.display.draw = object()
        modules = {"renpy": self.renpy, "renpy.ast": self.renpy.ast,
                  "renpy.display": self.renpy.display,
                  "renpy.display.anim": self.renpy.display.anim,
                  "renpy.display.image": self.renpy.display.image,
                  "renpy.display.im": self.renpy.display.im}
        spec = importlib.util.spec_from_file_location("tinybunny_ani", PATCH)
        # spec_from_file_location might reject the .rpe.py suffix on some
        # versions; SourceFileLoader handles any normal Python text file.
        from importlib.machinery import SourceFileLoader
        spec = importlib.util.spec_from_loader("tinybunny_ani", SourceFileLoader("tinybunny_ani", str(PATCH)))
        self.module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(self.module)
        self.module._tb_anim_mem_available = lambda: 256 * 1024 * 1024
        self.module._tb_anim_write = lambda msg: None

    def test_exact_clip_prewarms_before_show(self):
        # Warm exactly the 10 existing frame objects; no replacements.
        expected = (("dancing2", "animal_wolf2"), None, None, [])
        with patch.dict(os.environ, {"TB_TEXTURE_SCALE":"3"}):
            self.renpy.ast.show_imspec(expected)
        self.assertEqual(self.cache.calls, self.files)
        self.assertEqual(self.show_calls, [(expected, None)])
        self.assertEqual(self.clip.images[:10], self.files)
        self.assertEqual(self.clip.delays, [0.1] * 10 + [5.1])

    def test_other_scene_not_touched(self):
        self.renpy.ast.show_imspec((("random",), None, None, []))
        self.assertEqual(self.cache.calls, [])
        self.assertEqual(len(self.show_calls), 1)
        self.renpy.ast.show_imspec((None, 'some_expression', None, []))
        self.assertEqual(len(self.show_calls), 2)
        self.assertEqual(self.cache.calls, [])

    def test_low_memory_skips_warm(self):
        self.module._tb_anim_mem_available = lambda: 80 * 1024 * 1024
        with patch.dict(os.environ, {"TB_TEXTURE_SCALE":"3"}):
            self.renpy.ast.show_imspec((("dancing2", "animal_wolf2"),))
        self.assertEqual(self.cache.calls, [])
        self.assertEqual(len(self.show_calls), 1)

    def test_full_size_never_prewarm(self):
        with patch.dict(os.environ, {"TB_TEXTURE_SCALE":"1"}):
            self.renpy.ast.show_imspec((("dancing2", "animal_wolf2"),))
        self.assertEqual(self.cache.calls, [])

    def test_changed_game_assets_do_not_warm(self):
        self.files[5].filename = "unrelated.png"
        with patch.dict(os.environ, {"TB_TEXTURE_SCALE":"3"}):
            self.renpy.ast.show_imspec((("dancing2", "animal_wolf2"),))
        self.assertEqual(self.cache.calls, [])

    def test_render_passthrough_and_diagnostics(self):
        logs = []
        self.module._tb_anim_write = logs.append
        self.module._tb_anim_stats_enabled = True
        self.module._tb_anim_rendered[id(self.clip)] = set()
        self.assertEqual(self.clip.render(640, 480, 0.05, 0.05), (640, 480, 0.05, 0.05))
        self.clip.render(640, 480, 0.07, 0.07)
        self.clip.render(640, 480, 0.15, 0.15)
        self.assertEqual(len(logs), 2)
        self.assertIn("phase=0", logs[0])
        self.assertIn("phase=1", logs[1])


if __name__ == "__main__":
    unittest.main()
