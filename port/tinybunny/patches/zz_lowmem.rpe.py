# Low-memory layer for Tiny Bunny on a 1 GB handheld.
#
# Keep this file pure ASCII, like zz_bridge84.rpe.py: the engine opens .rpe.py
# files with the locale's encoding.
#
# Without this the game can't start: the kernel kills it at about 860 MB. A memory
# timeline (scripts/m3_mem_sampler.rpe.py) shows where that goes:
#
#   - The game's init code builds every sprite combination it might show, as real
#     displayables, plus 8 darkened variants of most: 57,000+ images, of which the
#     scripts name about 1,100. That alone is over 400 MB.
#   - 8.4's cache/bytecode-312.rpyb gets loaded in full, though no key in it can
#     ever match 8.3.4's: about 90 MB for nothing.
#   - The compile caches stay in memory after they have been saved.
#   - Constant ATL analysis, and full-size textures: see below.
#
# None of this is meant to change what the game does: each part only moves work to
# when it's needed, or holds art at the size the screen can show.

import collections
import gc
import os
import random
import sys
import types

import renpy
import renpy.atl
import renpy.display.core
import renpy.display.im as im
import renpy.display.image
import renpy.display.pgrender
import renpy.display.render
import renpy.display.scale
import renpy.pyanalysis
import renpy.python
import renpy.script


# --- bytecode caches ----------------------------------------------------------

init_bytecode_834 = renpy.script.Script.init_bytecode
save_bytecode_834 = renpy.script.Script.save_bytecode


def init_bytecode(self):
    init_bytecode_834(self)

    # 8.4 keys are (hashcode, lineno, filename, mode, magic, flags, column). 8.3.4
    # looks up bytes or 5-tuples, so a cache written by 8.4 can't ever hit. It gets
    # replaced with one in 8.3.4's format the first time the game gets to its menu.
    for key in self.bytecode_oldcache:
        if isinstance(key, tuple) and (key[0] == "warnings"):
            continue

        if isinstance(key, tuple) and (len(key) == 7):
            self.bytecode_oldcache = {}

        break


def save_bytecode(self):
    save_bytecode_834(self)

    # The code objects themselves are already in use. What's left in these is a
    # second, marshalled copy that nothing reads until the next start.
    self.bytecode_oldcache = {}
    self.bytecode_newcache = {}


renpy.script.Script.init_bytecode = init_bytecode
renpy.script.Script.save_bytecode = save_bytecode


# --- ATL analysis, and the analysis cache -------------------------------------

# At startup the engine works out which ATL blocks are constant, using a cache of
# parsed expressions, then compiles every constant block ahead of time, for
# speed. Together they cost about 190 MB and 12 s here, mostly for transforms
# that one playthrough never uses. So each one does this when it's first compiled
# instead: it ends up with the same `constant` and the same compiled block.

compile_834 = renpy.atl.ATLTransformBase.compile


def compile_atl(self):

    if self.atl.constant is None:
        self.atl.analyze(self.parameters)

    return compile_834(self)


def analyze_script(self):
    self.need_analysis = []


def no_analysis_cache():
    return None


renpy.atl.ATLTransformBase.compile = compile_atl
renpy.script.Script.analyze = analyze_script
renpy.pyanalysis.load_cache = no_analysis_cache
renpy.pyanalysis.save_cache = no_analysis_cache


# --- textures -----------------------------------------------------------------

# The game's 1920x1080 art goes on a 640x360 area of the screen. Holding it at full
# size costs 11 MB per screenful (with mipmaps), against about 1 MB at a third of
# the size. So images are scaled down as they load, and the engine's own oversample
# support draws them at their original size in the game's coordinates. At a scale of
# 3 they draw 1:1.
#
# Only the image's memory changes: every size the game can see stays the same.
TEXTURE_SCALE = float(os.environ.get("TB_TEXTURE_SCALE", "3"))

if TEXTURE_SCALE > 1:

    oversample = 1.0 / TEXTURE_SCALE

    image_init_834 = im.Image.__init__
    image_load_834 = im.Image.load

    def image_init(self, filename, *args, **properties):
        # Let Ren'Py interpret explicit oversample and numeric @2
        # modifiers before applying our reduction. Otherwise a 2x asset
        # is displayed at twice its intended virtual size.
        image_init_834(self, filename, *args, **properties)
        # SVGs are rasterized by the engine for the current display size.
        # Images created before this patch also retain their original size.
        self._tb_reduction = 1.0 if self.is_svg else oversample
        self.oversample *= self._tb_reduction

    def image_load(self, unscaled=False):
        surf = image_load_834(self, unscaled)
        reduction = getattr(self, "_tb_reduction", 1.0)
        if reduction == 1.0:
            return surf
        width, height = surf.get_size()
        size = (max(1, int(round(width * reduction))), max(1, int(round(height * reduction))))

        with renpy.display.render.blit_lock:
            return renpy.display.scale.smoothscale(surf, size)

    im.Image.__init__ = image_init
    im.Image.load = image_load

    # Shader mesh=True normally takes the first texture's mesh. Our raw cached
    # images carry physical dimensions even though their Render is virtual.
    # Supply the correct logical rectangle BEFORE GL2 creates its model,
    # retaining the original cached GPU texture and its unchanged UV range.
    # Clearing cached_texture instead causes expensive rasterization.
    render_screen_834 = renpy.display.render.render_screen

    def fix_shader_meshes(root):
        from renpy.gl2.gl2mesh2 import Mesh2
        seen = set()
        pending = [root]
        Render = renpy.display.render.Render
        while pending:
            node = pending.pop()
            if not isinstance(node, Render) or id(node) in seen:
                continue
            seen.add(id(node))
            # GL2 deliberately skips already loaded renders and their subtrees.
            # Do the same; animated cursors must not repeatedly walk the whole
            # static scene or build another mesh for the same cached node.
            if getattr(node, "loaded", False):
                continue
            children = node.children
            if node.mesh is True and children:
                child = children[0][0]
                if isinstance(child, Render):
                    raw = child.cached_texture
                    if raw is not None:
                        tw, th = raw.get_size()
                        w, h = child.get_size()
                        if (tw, th) != (w, h) and min(tw, th, w, h) > 0:
                            node.mesh = Mesh2.texture_rectangle(
                                0.0, 0.0, w, h, 0.0, 0.0, 1.0, 1.0)
            pending.extend(c[0] for c in children)

    def render_screen(*args, **kwargs):
        root = render_screen_834(*args, **kwargs)
        if renpy.display.render.models:
            fix_shader_meshes(root)
        return root

    renpy.display.render.render_screen = render_screen

    # The engine multiplies by the oversample without rounding, which only works
    # for whole numbers. These are the stock load() methods with rounding added
    # (from the EverPort project, which uses the same fractional oversample).

    def rounded(v):
        return int(round(v))

    def composite_load(self):
        os_ = self.oversample

        if self.size:
            size = [rounded(s * os_) for s in self.size]
        else:
            size = im.cache.get(self.images[0]).get_size()

        rv = renpy.display.pgrender.surface(size, True)

        for pos, image in zip(self.positions, self.images):
            rv.blit(im.cache.get(image), [rounded(p * os_) for p in pos])

        return rv

    def crop_load(self):
        os_ = self.oversample
        surf = im.cache.get(self.image)
        sw, sh = surf.get_size()

        x = min(rounded(self.x * os_), sw)
        y = min(rounded(self.y * os_), sh)
        w = min(rounded(self.w * os_), sw - x)
        h = min(rounded(self.h * os_), sh - y)

        return surf.subsurface((x, y, w, h))

    def scale_load(self):
        child = im.cache.get(self.image)
        size = (max(1, rounded(self.width * self.oversample)), max(1, rounded(self.height * self.oversample)))

        with renpy.display.render.blit_lock:
            if self.bilinear:
                return renpy.display.scale.smoothscale(child, size)
            else:
                return renpy.display.pgrender.transform_scale(child, size)

    im.Composite.load = composite_load
    im.Crop.load = crop_load
    im.Scale.load = scale_load


# --- opt-in frame timing diagnostics ------------------------------------------
# Do not force redraws: a visual novel normally sits idle between interactions.
# Report draw cost separately from inter-frame gaps, and count long gaps without
# pretending they are all dropped frames. No per-frame writes or audio capture.
# A local marker allows enabling the probe on a handheld without editing the
# launcher, and is only effective if the log directory was explicitly set.
perf_log_dir = os.environ.get("RENPY_LOG_BASE")
if os.environ.get("TB_FRAME_STATS", "0") == "1" or (
    perf_log_dir and os.path.isfile(os.path.join(perf_log_dir, ".enable_frame_stats"))
):
    import time

    frame_draw_834 = renpy.display.core.Interface.draw_screen
    frame_load_834 = im.Image.load
    frame_costs = collections.deque(maxlen=400)
    frame_gaps = collections.deque(maxlen=400)
    image_costs = collections.deque(maxlen=400)
    frame_previous = None
    frame_window = None
    frame_intervals = 0
    frame_long_gaps = 0
    frame_reports = 0
    frame_log_path = os.path.join(os.environ.get("RENPY_LOG_BASE", "."), "frame_stats.log")

    def frame_p95(samples):
        if not samples:
            return 0.0
        values = sorted(samples)
        return values[(95 * len(values) + 99) // 100 - 1]

    def frame_profile_load(self, *args, **kwargs):
        start = time.monotonic()
        result = frame_load_834(self, *args, **kwargs)
        image_costs.append((time.monotonic() - start) * 1000)
        return result

    def frame_profile_draw(self, root_widget, fullscreen_video, draw):
        global frame_previous, frame_window, frame_intervals, frame_long_gaps, frame_reports
        start = time.monotonic()
        result = frame_draw_834(self, root_widget, fullscreen_video, draw)
        now = time.monotonic()
        if not draw or frame_reports >= 720:
            return result
        if frame_window is None:
            frame_window = start
        if frame_previous is not None:
            gap = (start - frame_previous) * 1000
            if gap <= 250:
                frame_gaps.append(gap)
            else:
                frame_long_gaps += 1
        frame_previous = start
        frame_costs.append((now - start) * 1000)
        frame_intervals += 1
        elapsed = now - frame_window
        if elapsed >= 5.0:
            # Image loads can run in a prediction thread. Drain safely without
            # iterating a deque as the other thread appends to it.
            loads = []
            for _ in range(len(image_costs)):
                try:
                    loads.append(image_costs.popleft())
                except IndexError:
                    break
            fps = frame_intervals / elapsed
            try:
                with open(frame_log_path, "w" if frame_reports == 0 else "a") as out:
                    out.write("window=%.2fs draws=%d draw_rate=%.1f "
                              "draw_p95_ms=%.1f draw_max_ms=%.1f "
                              "active_gap_p95_ms=%.1f long_gap_or_idle=%d "
                              "image_load_samples=%d image_load_p95_ms=%.1f image_load_max_ms=%.1f\n" %
                              (elapsed, frame_intervals, fps,
                               frame_p95(frame_costs), max(frame_costs, default=0.0),
                               frame_p95(frame_gaps), frame_long_gaps,
                               len(loads), frame_p95(loads), max(loads, default=0.0)))
            except OSError:
                # A diagnostic must never terminate gameplay.
                pass
            frame_reports += 1
            frame_costs.clear()
            frame_gaps.clear()
            frame_window = now
            frame_intervals = 0
            frame_long_gaps = 0
        return result

    im.Image.load = frame_profile_load
    renpy.display.core.Interface.draw_screen = frame_profile_draw


# --- garbage collection --------------------------------------------------------

# A full collection walks about a million script objects that can never become
# garbage: "Initial gc" alone takes 6 s here, which would be a 6 s freeze in play.
# gc.freeze() leaves them out of every later collection. This is the first thing
# the engine does after that initial one.
interface_init_834 = renpy.display.core.Interface.__init__


def interface_init(self, *args, **kwargs):
    gc.freeze()
    interface_init_834(self, *args, **kwargs)


renpy.display.core.Interface.__init__ = interface_init


# --- lazy sprites -------------------------------------------------------------

# How many built sprites to keep. A scene shows a few and the prediction looks 16
# statements ahead; a sprite dropped from here just gets rebuilt in a few ms.
BUILT_SIZE = int(os.environ.get("TB_SPRITE_CACHE", "96"))

built = collections.OrderedDict()
stats = {"built": 0, "registered": 0}


def store():
    return renpy.python.store_dicts["store"]


def get_built(lazy):
    rv = built.get(lazy)

    if rv is not None:
        built.move_to_end(lazy)
        return rv

    stats["built"] += 1

    # generate_eyes() picks random blink delays. On PC that happens during init,
    # where it can't affect anything; here it can happen during play, where
    # renpy.random is logged for rollback. So it draws from plain random instead,
    # and the game's own random sequence stays what it would have been.
    game_renpy = store()["renpy"]
    rollback_random = game_renpy.random
    game_renpy.random = random

    try:
        rv = lazy.create()
    finally:
        game_renpy.random = rollback_random

    built[lazy] = rv

    if len(built) > BUILT_SIZE:
        built.popitem(last=False)

    return rv


class LazyDisplayable(object):
    """
    Stands in for a displayable in the engine's image tables, and creates it when
    an ImageReference first asks for it. Must not derive from Displayable: creating
    one of those (and its Style) is the very cost this avoids.
    """

    __slots__ = ()

    # The attribute matching code probes every image of a tag for these. As class
    # attributes they answer "no" without running __getattr__ or building anything.
    _choose_attributes = None
    _list_attributes = None

    def _duplicate(self, args):
        return get_built(self)._duplicate(args)

    def __getattr__(self, name):
        # Anything else that reaches for the real displayable gets it.
        if name.startswith("__"):
            raise AttributeError(name)

        return getattr(get_built(self), name)


class LazySprite(LazyDisplayable):
    """What generate_img() builds for an image."""

    __slots__ = ("args",)

    def __init__(self, args):
        self.args = args

    def create(self):
        return store()["generate_char"](*self.args)


class LazyDarkSprite(LazyDisplayable):
    """What generate_img() builds for a darkened variant of an image."""

    __slots__ = ("sprite", "dark", "size")

    def __init__(self, sprite, dark, size):
        self.sprite = sprite
        self.dark = dark
        self.size = size

    def create(self):
        s = store()
        char = get_built(self.sprite)
        dark_char = s["AlphaMask"](self.dark, char)
        return s["Composite"](self.size, (0, 0), char, (0, 0), dark_char)


intern = sys.intern


def register(name, d):
    """
    renpy.image() for a lazy sprite. Keeps both tables the engine's attribute
    matching uses, so a partial "show" picks the same image it does on PC. Leaves
    out image_names, a second copy of every name that only renpy.list_images reads,
    which the game never calls.
    """

    name = tuple([intern(i) for i in name.split()])

    renpy.display.image.images[name] = d
    renpy.display.image.image_attributes[name[0]][name[1:]] = d

    stats["registered"] += 1


def generate_img(npc_dir, emotion_dir, view_dir, body_type, view_dir2=None, eyes_type=None, mouth_type=None, drop_type=None, blur=None, size=(1920, 1080), eyes_size=(1920, 1080), blink_delay=0.0):
    """
    The game's generate_img (scripts/sys/sys_scripts.rpy), with the same names, the
    same arguments to its generate_char, and the same darkened variants. It only
    waits to build each one until the game shows it.
    """

    temp_string = npc_dir + " " + emotion_dir + " " + view_dir + " " + body_type

    if eyes_type:
        temp_string += " " + view_dir2 + " " + eyes_type

    if mouth_type:
        temp_string += " " + mouth_type

    if blur:
        temp_string += " " + blur

    sprite = LazySprite((npc_dir, emotion_dir, view_dir, body_type, view_dir2, eyes_type, mouth_type, drop_type, blur, size, eyes_size, blink_delay))
    register(temp_string, sprite)

    s = store()

    if s["generate_dark_version"]:
        for value, disp in s["dark_list"]:
            register(temp_string + " dark " + value, LazyDarkSprite(sprite, disp, size))


def install_lazy_sprites():
    """
    Called from zz_portmaster.rpy at init -1: after the game has defined its
    generators (init -2 and -1), before its sprite files use them (init 0).
    """

    s = store()

    if "generate_img" in s:
        s["generate_img"] = generate_img


lowmem = types.ModuleType("renpy.tb_lowmem")
lowmem.install_lazy_sprites = install_lazy_sprites
lowmem.stats = stats
lowmem.built = built
renpy.tb_lowmem = lowmem
