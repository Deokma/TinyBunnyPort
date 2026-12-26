# Tiny Bunny — ARM64 PortMaster preview

Unofficial compatibility port of the Steam release of Tiny Bunny for Anbernic RG40XX H and compatible ARM64 handhelds running muOS or KNULLI.

**Preview 0.3.1 — not a finished release.** The game has launched on RG40XX H. Full gameplay, all animations, input responsiveness and long-session stability have not been independently verified. Recent fixes add full-screen stretch, low-memory texture handling, dual-stick mouse mapping with gptokeyb2, and experimental short-animation prewarming.

## Install

1. Install PortMaster and open it once.
2. Install the port ZIP from AnberHub or use PortMaster's autoinstall folder. The ZIP is source code and metadata only, with original title-card placeholders.
3. Copy the contents of the game folder from your own legally obtained Steam installation into the installed tinybunny/game directory. Leave saves out to preserve existing saves.
4. Launch Tiny Bunny. The launcher obtains the Ren'Py 8.3.4 ARM64 runtime via PortMaster if not installed.

See [installation and settings](port/tinybunny/README.md) for precise paths, controls and notes.

## Build and tests

Run `python scripts/package_port.py` (Python 3.9+).
The deterministic archive contains 13 explicitly reviewed files and excludes all game data, saves, and downloaded runtimes.
Run `python -m unittest discover -s scripts -p "test_*.py"`; launcher tests are `bash scripts/check-portmaster-paths.sh` and `bash scripts/test_input_mapper.sh`.

Tiny Bunny and its assets belong to their respective owners; this project is not affiliated with the game developers or PortMaster. No commercial game assets or original runtime binaries are shipped. Port code is MIT; Ren'Py is MIT.
