# Tiny Bunny short-animation prewarm for low-memory PortMaster runtime.
# Original objects, art, timing, tags and save/rollback state are not replaced.
# This runs before the timed interaction, never on a background worker.
import os as _tb_anim_os
import time as _tb_anim_time
import renpy
import renpy.ast
import renpy.display.anim
import renpy.display.image
import renpy.display.im

_tb_anim_name = ("dancing2", "animal_wolf2")
_tb_anim_prefix = "locate/forest/pole/volk/"
_tb_anim_stats_enabled = bool(_tb_anim_os.environ.get("RENPY_LOG_BASE"))
_tb_anim_log = None
_tb_anim_rendered = {}
_tb_anim_show_834 = renpy.ast.show_imspec
_tb_anim_render_834 = renpy.display.anim.TransitionAnimation.render


def _tb_anim_mem_available():
    try:
        with open("/proc/meminfo", "r") as fp:
            for line in fp:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    return None


def _tb_anim_write(text):
    global _tb_anim_log
    if not _tb_anim_stats_enabled:
        return
    try:
        if _tb_anim_log is None:
            _tb_anim_log = _tb_anim_os.path.join(
                _tb_anim_os.environ["RENPY_LOG_BASE"], "short_animation.log")
        # At most a few lines per clip, no image data, no per-render logging.
        if _tb_anim_os.path.exists(_tb_anim_log) and _tb_anim_os.path.getsize(_tb_anim_log) >= 65536:
            return
        with open(_tb_anim_log, "a") as out:
            out.write(text + "\n")
    except OSError:
        pass


def _tb_anim_find_clip(root):
    # The registered LiveComposite contains Position -> TransitionAnimation.
    # Limit traversal and demand exactly the owned clip's structure so a
    # future game release with different assets is not accidentally prefetched.
    if root is None:
        return None, []
    waiting = [root]
    seen = set()
    for _ in range(32):
        if not waiting:
            break
        node = waiting.pop()
        if node is None or id(node) in seen:
            continue
        seen.add(id(node))
        if isinstance(node, renpy.display.anim.TransitionAnimation):
            files = [im for im in node.images if isinstance(im, renpy.display.im.Image)]
            if len(files) != 10 or len(node.images) != 11:
                continue
            paths = [getattr(im, "filename", "").lower() for im in files]
            expected = [_tb_anim_prefix.lower() + "beast_%d.png" % n for n in range(1, 11)]
            if paths == expected:
                return node, files
        elif hasattr(node, "visit"):
            waiting.extend(node.visit())
    return None, []


def _tb_anim_prewarm(files):
    # At 1/2 or 1/3 texture scale, ten 1920x1080 source RGBA files fit
    # within the existing image cache (<=20 MiB surfaces, plus cropped GPU
    # textures). Do not preload full-size images or bypass available-memory
    # checks, and stop if a slow SD card would cause a long stall.
    cache = renpy.display.im.cache
    start = _tb_anim_time.monotonic()
    warmed = hits = 0
    try:
        factor = float(_tb_anim_os.environ.get("TB_TEXTURE_SCALE", "3"))
    except ValueError:
        factor = 1.0
    if factor < 2 or not (2 <= factor <= 16):
        return 0, 0, "texture-scale"
    draw = getattr(renpy.display, "draw", None)
    if draw is None or not files:
        return 0, 0, "display-not-ready"
    for image in files:
        age = _tb_anim_time.monotonic() - start
        if age >= 5.0:
            return warmed, hits, "time-budget"
        available = _tb_anim_mem_available()
        if available is None or available < 128 * 1024 * 1024:
            return warmed, hits, "memory-budget"
        try:
            entry = cache.cache.get(image)
            if entry is not None and entry.texture is not None:
                hits += 1
            elif not cache.cleanout():
                return warmed, hits, "image-cache-budget"
            # Same API the engine uses to synchronously final-predict scenes.
            # No extra persistent image buffers or reencoded game assets.
            cache.get(image, texture=True)
            warmed += 1
        except Exception as exc:
            return warmed, hits, "load-error-" + type(exc).__name__
    return warmed, hits, "ready"


def _tb_anim_show(imspec, atl=None):
    name = imspec[0] if imspec else None
    if isinstance(name, (tuple, list)) and tuple(name) == _tb_anim_name:
        start = _tb_anim_time.monotonic()
        try:
            root = renpy.display.image.images.get(_tb_anim_name)
            clip, files = _tb_anim_find_clip(root)
            if clip is not None:
                if _tb_anim_stats_enabled:
                    _tb_anim_rendered.clear()
                    _tb_anim_rendered[id(clip)] = set()
                warmed, hits, reason = _tb_anim_prewarm(files)
                _tb_anim_write("wolf prewarm=%d/%d cache_hits=%d reason=%s elapsed_ms=%d" %
                    (warmed, len(files), hits, reason, int((_tb_anim_time.monotonic() - start) * 1000)))
            else:
                _tb_anim_write("wolf clip signature not found; no prewarm")
        except Exception as exc:
            _tb_anim_write("wolf prewarm unavailable: " + type(exc).__name__)
    return _tb_anim_show_834(imspec, atl)


def _tb_anim_render(self, width, height, st, at):
    # The exact observed clip is short, so record the rendered frame indices
    # to distinguish a skipped timeline from a texture/alpha/geometry issue.
    # Do NOT modify the engine's animation clock or delays.
    # Logging is enabled only when the launcher supplies a log directory.
    seen = _tb_anim_rendered.get(id(self))
    rv = _tb_anim_render_834(self, width, height, st, at)
    if seen is not None:
        t = (at if self.anim_timebase else st) % sum(self.delays)
        phase = 0
        for delay in self.delays:
            if t < delay:
                break
            t -= delay
            phase += 1
        if phase not in seen:
            seen.add(phase)
            _tb_anim_write("wolf rendered phase=%d st_ms=%d at_ms=%d" %
                (phase, int(st * 1000), int(at * 1000)))
    return rv


renpy.ast.show_imspec = _tb_anim_show
renpy.display.anim.TransitionAnimation.render = _tb_anim_render
