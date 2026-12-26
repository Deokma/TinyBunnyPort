# Tiny Bunny for PortMaster

Plays the Steam release of [Tiny Bunny](https://store.steampowered.com/app/1421250/)
(Зайчик) — a non-linear horror visual novel by Saikono and Sokar — on Linux
handhelds through [PortMaster](https://portmaster.games/). Built and tested on
an Anbernic RG40XX H (640x480, 1 GB RAM) with KNULLI. The port also launches on muOS with the official PortMaster runtime and Mali GLES2. Full gameplay and animation testing on muOS remain pending.

The game is not included: you add your own copy from Steam.

## Install

1. Install [PortMaster](https://portmaster.games/) on the handheld and open it once.
2. Put `tinybunny.zip`, still zipped, into PortMaster's `autoinstall` folder
   (KNULLI: `/userdata/system/.local/share/PortMaster/autoinstall/`; muOS: `MUOS/PortMaster/autoinstall/` on the storage card) and open
   PortMaster. It installs the port and adds the cover to the Ports list.
3. On your PC: Steam → right-click Tiny Bunny → Manage → Browse local files.
   Copy the **contents** of its `game` folder into `ports/tinybunny/game/` on
   the handheld. Leave out `saves` if you don't want your PC saves carried over.
   `archive.rpa` must sit directly inside `game/`, not inside another folder.
4. Start "Tiny Bunny" from Ports. The first start downloads the Ren'Py runtime
   through PortMaster (Wi-Fi needed once); later starts are direct. Loading takes
   about 90 s the first time and about a minute after that.

## Settings

At the top of `Tiny Bunny.sh` (any editor that keeps Linux line endings):

| Setting | Default | What it does |
|--|--|--|
| `TB_ASPECT` | `stretch` | GLES2 fullscreen on the 4:3 panel with no bars or cropped text; the 16:9 image is vertically stretched. `fit` preserves proportions with bars, `zoom` crops the sides. |
| `TB_TEXTURE_SCALE` | `3` | Art remains 640x360 internally to fit 1 GB RAM, even in fullscreen. Set `2` explicitly for sharper art at 2.25x the decoded pixel count; this can exceed available RAM. |
| `TB_TEXT_SCALE` | `1.25` | Text size. `1.0` is the PC size. The dialogue box has a fixed size, so larger text can cut sentences off. |
| `TB_CURSOR_SCALE` | `1.5` | Drawn mouse-cursor size. `0` asks the driver for a cursor (most handhelds don't draw one). |
| `TB_RENDERER` | `gles2` | `sw` for the software renderer if a device shows GL problems. |
| `TB_FRAME_STATS` | `0` | Set to `1` to record draw time and image-load latency summaries in `tinybunny/logs/frame_stats.log`; idle periods are not counted as dropped frames. Alternatively create `tinybunny/logs/.enable_frame_stats` and restart the game; remove the marker to turn it off. |
| `TB_LANGUAGES` | *(empty)* | Translations to load besides the game's built-in ones: `japan`, or `all`. Each costs startup time and RAM on a 1 GB handheld; the rest wait in `tinybunny/tl_parked/`. |

## Controls (via gptokeyb)

| Button | Action |
|--|--|
| A | Advance / select |
| B, Start, Select | Menu / back |
| X | Hide text box |
| Y | Toggle skip |
| L1 / R1 | Rollback / roll forward; page up / down in scrolling lists |
| D-pad | Move between choices |
| Left or right stick | Mouse cursor with gptokeyb2; left stick only on older PortMaster |
| L2 / L3 | Mouse click |
| R3 | Right click |

The launcher prefers PortMaster's gptokeyb2, with a radial deadzone and a dedicated two-stick profile (`tinybunny.gptk.ini`). For older releases, or to force the old input mapper, launch with `TB_INPUT_MAPPER=legacy`.

## Saves

In `ports/tinybunny/game/saves` (copied PC saves work) and `ports/tinybunny/conf`
(Ren'Py bookkeeping). Nothing is written outside the port folder.

## Troubleshooting

- The launcher writes `tinybunny/log.txt`; Ren'Py writes
  `tinybunny/logs/log.txt` and `traceback.txt` if it crashes.
- Won't start or quits during loading: probably out of memory — the game uses
  about 750 MB. Close other ports, and avoid `TB_LANGUAGES=all`.
- "Game files missing": `ports/tinybunny/game/` must contain `archive.rpa`
  directly.

## Thanks

Saikono and Sokar for Tiny Bunny, Tom "PyTom" Rothamel for Ren'Py, the
PortMaster team, and the EverPort project (this port reuses its launcher
architecture for the same device). Not affiliated with either.