#!/bin/bash
# PORTMASTER: tinybunny.zip, Tiny Bunny.sh
# Tiny Bunny (Зайчик) — PortMaster launcher for the Anbernic RG40XX H.
#
# Runs the Steam release (Ren'Py 8.4.0 / Python 3.12, 1920x1080) on
# PortMaster's shared renpy_8.3.4 runtime, which links the system SDL2 with
# the working Mali fbdev driver on this device (see tinybunny/patches/
# zz_portmaster.rpy for the compatibility layer).
#
# Settings: edit here, or set them in the environment.

# Screen shape: stretch fills the entire 4:3 LCD (default, no cropping).
# fit preserves the original 16:9 picture with black bars; zoom crops its sides.
export TB_ASPECT="${TB_ASPECT:-stretch}"
# Keep 640x360 decoded textures even when stretching to 640x480 (1 GB RAM).
# Explicit scale 2 enables sharper art at 2.25x the pixel count and higher RAM.
export TB_TEXTURE_SCALE="${TB_TEXTURE_SCALE:-3}"
# Text size multiplier: 1.0 is the PC size. The dialogue box has a fixed size, so
# larger text can run out of room and cut sentences off.
export TB_TEXT_SCALE="${TB_TEXT_SCALE:-1.25}"
# Mouse cursor size (1.5 = about 20px tall); 0 uses the hardware cursor.
export TB_CURSOR_SCALE="${TB_CURSOR_SCALE:-1.5}"
# gles2 renders on the GPU; sw is the runtime's software renderer.
export TB_RENDERER="${TB_RENDERER:-gles2}"
# Optional timing summaries in logs/frame_stats.log (off by default).
export TB_FRAME_STATS="${TB_FRAME_STATS:-0}"
# Translations to load besides the ones built into the game: japan, or "all".
# Each costs startup time and RAM on a 1 GB handheld; the rest are parked in
# tinybunny/tl_parked and moved back automatically.
export TB_LANGUAGES="${TB_LANGUAGES:-}"

XDG_DATA_HOME=${XDG_DATA_HOME:-$HOME/.local/share}
launch_xdg_data_home="$XDG_DATA_HOME"

# PortMaster's control API is shared, but its installation directory is not.
HERE="$(cd -- "$(dirname -- "$0")" && pwd)" || exit 1
controlfolder=""
for candidate in "$HERE/../../MUOS/PortMaster" "$HERE/../MUOS/PortMaster" \
    /mnt/mmc/MUOS/PortMaster /mnt/sdcard/MUOS/PortMaster \
    /opt/system/Tools/PortMaster /opt/tools/PortMaster \
    "$XDG_DATA_HOME/PortMaster" /roms/ports/PortMaster; do
  if [ -r "$candidate/control.txt" ]; then
    controlfolder="$candidate"
    break
  fi
done
if [ -z "$controlfolder" ]; then
  printf '%s\n' "PortMaster control.txt not found." >&2
  exit 1
fi

source "$controlfolder/control.txt" || exit 1
[ -f "${controlfolder}/mod_${CFW_NAME}.txt" ] && source "${controlfolder}/mod_${CFW_NAME}.txt"
get_controls

# Prefer the data folder belonging to the launcher. Preserve the standard
# PortMaster layout and support muOS's split ROMS/Ports and ports folders.
GAMEDIR=""
for candidate in "$HERE/tinybunny" "$HERE/../../ports/tinybunny" \
    "/$directory/ports/tinybunny" /mnt/mmc/ports/tinybunny /mnt/sdcard/ports/tinybunny; do
  if [ -d "$candidate/patches" ]; then
    GAMEDIR="$(cd -- "$candidate" && pwd)" || exit 1
    break
  fi
done
if [ -z "$GAMEDIR" ]; then
  pm_message "Tiny Bunny port data missing."
  pm_finish
  exit 1
fi
runtime="renpy_8.3.4"
renpydir="$GAMEDIR/renpy"
gamefiles="$GAMEDIR/game"
renpy_runtime="$controlfolder/libs/${runtime}.squashfs"
tlparked="$GAMEDIR/tl_parked"

cd "$GAMEDIR" || exit 1
> "$GAMEDIR/log.txt" && exec > >(tee "$GAMEDIR/log.txt") 2>&1

if [ ! -f "$gamefiles/archive.rpa" ]; then
  pm_message "Game files missing: copy the contents of Tiny Bunny's game folder into ports/tinybunny/game. See tinybunny/game/README.txt."
  sleep 5
  exit 1
fi

if [ ! -f "$renpy_runtime" ]; then
  # Check for runtime if not downloaded via PM
  if [ ! -f "$controlfolder/harbourmaster" ]; then
    pm_message "This port requires the latest PortMaster to run, please go to https://portmaster.games/ for more info."
    sleep 5
    exit 1
  fi

  $ESUDO "$controlfolder/harbourmaster" --quiet --no-check runtime_check "${runtime}.squashfs"
  if [ ! -f "$renpy_runtime" ]; then
    pm_message "Ren'Py runtime unavailable. Install it from PortMaster."
    pm_finish
    exit 1
  fi
fi

# Mali fbdev ignores desktop window positions during Ren'Py's pre-splash.
# Use the owner's original art unscaled, centered on a framebuffer-sized
# black canvas. Leave unsupported formats/devices alone; keep the original.
center_presplash() {
  local mode dims w h old="$GAMEDIR/presplash.original.png"
  local splash="$gamefiles/presplash.png" tmp="$gamefiles/presplash.centered.tmp.png"
  command -v convert >/dev/null 2>&1 || return 0
  [ -f "$splash" ] && [ -r /sys/class/graphics/fb0/mode ] || return 0
  mode=$(cat /sys/class/graphics/fb0/mode)
  [[ "$mode" =~ ^[A-Za-z]:([0-9]+)x([0-9]+)[pi] ]] || return 0
  w=${BASH_REMATCH[1]}; h=${BASH_REMATCH[2]}
  (( w >= 250 && w <= 4096 && h >= 250 && h <= 2160 )) || return 0
  dims=$(convert "$splash" -format '%wx%h' info: 2>/dev/null) || return 0
  [ "$dims" = "250x250" ] || return 0
  [ ! -e "$tmp" ] || return 0
  if [ ! -e "$old" ]; then
    cp "$splash" "$old" || return 0
  fi
  cmp -s "$splash" "$old" || return 0
  if convert "$old" -background black -gravity center -extent "${w}x${h}" "PNG24:$tmp" &&
    [ "$(convert "$tmp" -format '%wx%h' info: 2>/dev/null)" = "${w}x${h}" ]; then
    mv -f "$tmp" "$splash" || true
  else
    rm -f -- "$tmp"
  fi
}
center_presplash

# The compatibility / handheld layer: copied into game/ on every start, so a
# game folder copied straight from Steam is patched without rebuilding it.
# zz_bridge84 lets the 8.3.4 runtime read the game's 8.4 compiled scripts;
# zz_lowmem makes it fit in 1 GB; zz_portmaster adapts it to the handheld.
for patch in zz_bridge84.rpe.py zz_lowmem.rpe.py zz_animation.rpe.py zz_portmaster.rpy; do
  cmp -s "$GAMEDIR/patches/$patch" "$gamefiles/$patch" || \
    cp -f "$GAMEDIR/patches/$patch" "$gamefiles/$patch"
done

# Ren'Py loads every translation at startup. Dialogue for languages not in
# TB_LANGUAGES is parked in tinybunny/tl_parked/, and moved back when listed.
for dir in "$gamefiles"/tl/* "$tlparked"/*; do
  [ -d "$dir" ] || continue
  lang="$(basename "$dir")"
  case " $TB_LANGUAGES " in
    *" all "*|*" $lang "*) keep=1 ;;
    *) keep=0 ;;
  esac
  if [ $keep = 1 ] && [ -d "$tlparked/$lang" ]; then
    mkdir -p "$gamefiles/tl" && mv "$tlparked/$lang" "$gamefiles/tl/$lang"
  elif [ $keep = 0 ] && [ -d "$gamefiles/tl/$lang" ]; then
    mkdir -p "$tlparked" && mv "$gamefiles/tl/$lang" "$tlparked/$lang"
  fi
done

# Mounting Ren'Py and gamefiles
$ESUDO mkdir -p "$renpydir"
$ESUDO umount "$renpydir/game" 2>/dev/null || true
$ESUDO umount "$renpydir" 2>/dev/null || true
# mount is synchronous: only bind after a successful runtime mount.
if ! $ESUDO mount "$renpy_runtime" "$renpydir"; then
  pm_message "Could not mount the Tiny Bunny Ren'Py runtime. See tinybunny/log.txt."
  pm_finish
  exit 1
fi
if ! $ESUDO mount --bind "$gamefiles" "$renpydir/game"; then
  pm_message "Could not mount the Tiny Bunny game files. See tinybunny/log.txt."
  $ESUDO umount "$renpydir" || true
  pm_finish
  exit 1
fi

# Savedata setup: Ren'Py keeps save tokens in ~/.renpy, the game keeps saves
# in game/saves; both stay inside the port folder.
mkdir -p "$GAMEDIR/conf"
export XDG_DATA_HOME="$GAMEDIR/conf"
bind_directories ~/.renpy/ "$GAMEDIR/conf/"

# Exports
export RENPY_RENDERER="$TB_RENDERER"
export SDL_GAMECONTROLLERCONFIG="$sdl_controllerconfig"
# Ren'Py's base folder is the read-only runtime, so send its log.txt / traceback.txt here.
mkdir -p "$GAMEDIR/logs"
export RENPY_LOG_BASE="$GAMEDIR/logs"
export PYTHONHOME="$renpydir"
export PYTHONPATH="$renpydir/lib/python3.12"

# If using gl4es
if [ -f "${controlfolder}/libgl_${CFW_NAME}.txt" ]; then
  source "${controlfolder}/libgl_${CFW_NAME}.txt"
else
  source "${controlfolder}/libgl_default.txt"
fi

pm_platform_helper "$renpydir/lib/py3-linux-aarch64/startRENPY"
# Prefer PortMaster's newer mapper (either stick can move the cursor).
# Older PortMaster installations retain the compatible left-stick profile.
start_input_mapper() {
  local target="$renpydir/lib/py3-linux-aarch64/startRENPY"
  if [ "${TB_INPUT_MAPPER:-auto}" != legacy ] &&
    [ -n "${GPTOKEYB2:-}" ] && [ -x "$controlfolder/gptokeyb2" ] &&
    [ -r "$GAMEDIR/tinybunny.gptk.ini" ]; then
    printf '%s\n' "[Tiny Bunny] Using gptokeyb2 (both analog sticks)"
    $GPTOKEYB2 "$target" -c "$GAMEDIR/tinybunny.gptk.ini" &
  else
    printf '%s\n' "[Tiny Bunny] Using legacy gptokeyb (left analog stick)"
    $GPTOKEYB "$target" -c "$GAMEDIR/tinybunny.gptk" &
  fi
}
start_input_mapper
"$renpydir/startRENPY"

if [[ "$PM_CAN_MOUNT" != "N" ]]; then
  $ESUDO umount "$renpydir/game"
  # The runtime can stay busy for a moment after the game exits.
  for attempt in 1 2 3 4 5 6 7 8; do
    $ESUDO umount "$renpydir" 2>/dev/null && break
    sleep 1
  done
fi

pm_finish