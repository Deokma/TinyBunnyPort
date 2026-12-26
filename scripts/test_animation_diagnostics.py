"""Offline regression for fractional image size and opt-in frame summaries."""
from pathlib import Path
from types import SimpleNamespace
from contextlib import nullcontext
from unittest.mock import patch
import collections
import os
import tempfile
import unittest

PATCH = Path(__file__).resolve().parents[1] / "port/tinybunny/patches/zz_lowmem.rpe.py"
SOURCE = PATCH.read_text(encoding="ascii")
TEXTURES = SOURCE.split("# --- textures ", 1)[1].split("# --- opt-in frame timing", 1)[0].split("\n", 1)[1]
PERF = SOURCE.split("# --- opt-in frame timing diagnostics", 1)[1].split("# --- garbage collection", 1)[0].split("\n", 1)[1]

class Surface:
    def __init__(self, size): self.size = size
    def get_size(self): return self.size

def fake_engine():
    class Image:
        def __init__(self, filename, *args, **kwargs):
            self.oversample = kwargs.get("oversample", 2 if "@2" in filename else 1)
            self.is_svg = filename.endswith(".svg")
        def load(self, unscaled=False): return Surface((1200, 600))
        def get_oversample(self): return self.oversample
    class Interface:
        def draw_screen(self, root, movie, draw): return "done"
    class Cache:
        def get(self, image, predict=False, texture=False, render=False):
            if predict: return None
            if render: return SimpleNamespace(cached_texture=Surface((400, 200)), width=1200, height=600)
            return Surface((400, 200))
    class Composite: pass
    class Crop: pass
    class Scale: pass
    im = SimpleNamespace(Image=Image, Cache=Cache, Composite=Composite, Crop=Crop, Scale=Scale)
    display = SimpleNamespace(
        core=SimpleNamespace(Interface=Interface),
        render=SimpleNamespace(blit_lock=nullcontext(), render_screen=lambda root: root, models=False),
        scale=SimpleNamespace(smoothscale=lambda surf, size: Surface(size)),
    )
    return im, SimpleNamespace(display=display)

class Tests(unittest.TestCase):
    def test_texture_size_and_original_oversample(self):
        im, renpy = fake_engine()
        old = im.Image("old.png")
        with patch.dict(os.environ, {"TB_TEXTURE_SCALE":"3"}):
            exec(TEXTURES, dict(os=os, im=im, renpy=renpy))
        for filename, kwargs, expected_virtual in [
            ("normal.png", {}, 1200),
            ("retina@2.png", {}, 600),
            ("explicit.png", {"oversample": 4}, 300),
            ("vector.svg", {}, 1200),
        ]:
            with self.subTest(filename=filename):
                obj = im.Image(filename, **kwargs)
                w, _ = obj.load().get_size()
                self.assertAlmostEqual(w / obj.oversample, expected_virtual)
                self.assertEqual(w, 1200 if filename.endswith(".svg") else 400)
        self.assertEqual(old.load().get_size(), (1200, 600))

    def test_shader_mesh_preserves_raw_gpu_texture(self):
        import sys
        im, renpy = fake_engine()
        class Render:
            def __init__(self, size, children=(), mesh=None, texture=None):
                self.size, self.children, self.mesh, self.cached_texture = size, children, mesh, texture
            def get_size(self): return self.size
        class Mesh2:
            @staticmethod
            def texture_rectangle(*args): return args
        renpy.display.render.Render = Render
        renpy.display.render.models = True
        raw = Surface((640, 360))
        child = Render((1920, 1080), texture=raw)
        effect = Render((1920, 1080), [(child, 0, 0, False, False)], True)
        root = Render((1920, 1080), [(effect, 0, 0, False, False)])
        mods = {"renpy": renpy, "renpy.gl2": SimpleNamespace(),
                "renpy.gl2.gl2mesh2": SimpleNamespace(Mesh2=Mesh2)}
        with patch.dict(os.environ, {"TB_TEXTURE_SCALE":"3"}), patch.dict(sys.modules, mods):
            exec(TEXTURES, dict(os=os, im=im, renpy=renpy))
            self.assertIs(renpy.display.render.render_screen(root), root)
            root.loaded = True
            effect.mesh = True
            self.assertIs(renpy.display.render.render_screen(root), root)
            self.assertIs(effect.mesh, True)
            root.loaded = False
            self.assertIs(renpy.display.render.render_screen(root), root)
        self.assertEqual(effect.mesh, (0.0, 0.0, 1920, 1080, 0.0, 0.0, 1.0, 1.0))
        self.assertIs(child.cached_texture, raw)

    def test_perf_disabled(self):
        im, renpy = fake_engine()
        original = renpy.display.core.Interface.draw_screen
        with patch.dict(os.environ, {"TB_FRAME_STATS":"0"}):
            exec(PERF, dict(os=os, im=im, renpy=renpy, collections=collections))
        self.assertIs(renpy.display.core.Interface.draw_screen, original)

    def test_perf_reports_without_forcing_draw_or_recording_assets(self):
        im, renpy = fake_engine()
        clock = [0.0]
        def draw(self, root, movie, enabled):
            clock[0] += 0.02
            return "done"
        renpy.display.core.Interface.draw_screen = draw
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {"TB_FRAME_STATS":"1","RENPY_LOG_BASE":tmp}), patch("time.monotonic", side_effect=lambda: clock[0]):
            scope = dict(os=os, im=im, renpy=renpy, collections=collections)
            exec(PERF, scope)
            i = renpy.display.core.Interface()
            for n in range(60):
                clock[0] += 0.09
                self.assertEqual(i.draw_screen(None, False, True), "done")
            self.assertEqual(i.draw_screen(None, True, False), "done")
            log = (Path(tmp) / "frame_stats.log").read_text()
            self.assertIn("draw_p95_ms=20.0",log)
            self.assertIn("active_gap_p95_ms=110.0",log)
            self.assertIn("long_gap_or_idle=0",log)
            self.assertIn("image_load_samples=0",log)

if __name__ == "__main__":
    unittest.main()
