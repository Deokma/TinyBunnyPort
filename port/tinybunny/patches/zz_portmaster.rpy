## PortMaster layer for Tiny Bunny (Зайчик) on the Anbernic RG40XX H (Knulli).
##
## The Steam release is built for Ren'Py 8.4.0 / Python 3.12. PortMaster runs
## it on the shared renpy_8.3.4 runtime: the same embedded CPython 3.12.8, the
## same rpyc format constant (script_version 5003000), and a dynamically
## linked SDL2 that reaches this device's Mali fbdev driver. This file adapts
## that runtime and the 1920x1080 game to the 640x480 handheld. The launcher
## copies it into game/ on every start; the game archive itself is never
## touched.
##
## Each block imports the builtins its functions use: those functions run
## with the store as their globals, and game code overwrites store names.


python early hide:
    from builtins import getattr, int, isinstance, max, min, round, setattr, str, zip

    import os
    import renpy

    # The renpy_8.3.4 runtime's compiled gl2 code reads renpy.config.mipmap,
    # which its own Python side never defines - every texture load dies in
    # GLTexture.has_mipmaps on the Mali-G31. Define it on the renpy.config
    # MODULE (the store's config proxy raises on unknown attributes).
    # At a texture scale of 3 art draws 1:1 (zz_lowmem.rpe.py), so nothing is
    # gained from mipmaps, which would add a third to every texture.
    if not hasattr(renpy.config, "mipmap"):
        renpy.config.mipmap = os.environ.get("TB_TEXTURE_SCALE", "3") not in ("3", "3.0")

    # Wheel-scrolled viewports (settings, history, saves) can't take D-pad
    # focus once scrolled out of view: let PageUp / PageDown (L1 / R1 through
    # gptokeyb) page every wheel-scrolled viewport.
    import renpy.display.viewport as viewport_

    viewport_init = viewport_.Viewport.__init__

    def portmaster_viewport_init(self, *args, **properties):
        viewport_init(self, *args, **properties)

        if self.mousewheel:
            self.pagekeys = True

    viewport_.Viewport.__init__ = portmaster_viewport_init


init -999 python hide:
    from builtins import int, max, min

    import os

    # The renpy_8.3.4 runtime ships with GL disabled and falls back to its
    # software renderer. TB_RENDERER=sw in the launcher restores that.
    config.gl_enable = os.environ.get("TB_RENDERER", "gles2") != "sw"

    # TB_ASPECT: the 16:9 game on the RG40XX H's 4:3 panel. "fit" letterboxes
    # it, "stretch" fills the whole screen by deforming the picture (default),
    # and "zoom" preserves proportions but cuts off the sides. GL2 computes its
    # physical and virtual coordinate boxes using this function, so mouse
    # positions and click targets receive the same per-axis transformation.
    def portmaster_view_size(width, height, mode=os.environ.get("TB_ASPECT", "stretch")):
        game_w, game_h = config.screen_width, config.screen_height
        fit = min(1.0 * width / game_w, 1.0 * height / game_h)
        fill = max(1.0 * width / game_w, 1.0 * height / game_h)

        if mode == "stretch":
            return width, height
        elif mode == "zoom":
            return int(game_w * fill), int(game_h * fill)
        else:
            return int(game_w * fit), int(game_h * fit)

    config.adjust_view_size = portmaster_view_size


init -1 python hide:
    import renpy

    # Sort after the game's own init -1 blocks and before its sprite files, so
    # generate_img builds sprites when they're shown (see zz_lowmem.rpe.py).
    renpy.tb_lowmem.install_lazy_sprites()


init 1 python:
    # 107,520 lists that sprites_polina.rpy builds in a loop and no code reads.
    if "Polina_list" in globals():
        del Polina_list


init 1500 python hide:
    from builtins import dict, float

    import os

    # gptokeyb turns the controls into keys and a mouse, so Ren'Py's own
    # gamepad handling stays off to avoid double input.
    _preferences.pad_enabled = False

    # Ignore a windowed-mode preference carried over from a desktop save.
    # The handheld LCD always displays the game in fullscreen.
    _preferences.fullscreen = True

    # The game must never drop into the runtime's missing developer tools.
    config.developer = False

    # Text laid out for 1080p comes out about 7px tall on a 640x480 screen.
    # Ren'Py multiplies every font size by this preference.
    _preferences.font_size = float(os.environ.get("TB_TEXT_SCALE", "1.0"))

    # Handheld display drivers have no hardware cursor, so the gptokeyb mouse
    # would be invisible. Ren'Py draws the game's cursor into the frame
    # instead, scaled by TB_CURSOR_SCALE (0 keeps the hardware cursor).
    cursor_scale = float(os.environ.get("TB_CURSOR_SCALE", "1.5"))

    if cursor_scale and config.mouse:

        def scaled(frames):
            cursor, x, y = frames[0]
            return Transform(cursor, zoom=cursor_scale), x * cursor_scale, y * cursor_scale

        mouse = MouseDisplayable(*scaled(config.mouse["default"]))

        # The goose hunt picks its crosshair by name, through default_mouse.
        for name, frames in config.mouse.items():
            if name != "default":
                mouse.add(name, *scaled(frames))

        config.mouse_displayable = mouse

        # The engine only builds hardware cursors if config.mouse is true, and the
        # game reads config.mouse["default"] when it starts. So it stays readable.
        class SoftwareCursors(dict):
            def __bool__(self):
                return False

        config.mouse = SoftwareCursors(config.mouse)

    # The game asks for desktop cache sizes; these fit the 1 GB handheld.
    # (Measured in Milestone 5 before changing anything further.)
    config.image_cache_size_mb = 64
    config.predict_statements = 16
    config.rollback_length = 128
    config.hard_rollback_limit = 100

    # The bundled ffmpeg in the runtime decodes the game's WebM cutscenes in
    # software; hardware paths are unavailable on this fbdev device.
    config.hw_video = False