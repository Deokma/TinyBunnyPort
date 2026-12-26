#!/usr/bin/env bash
# Test the real launcher entry point with a synthetic PortMaster API and no game data.
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
setup_pm(){
  mkdir -p "$1"
  cat > "$1/control.txt" <<'EOF'
get_controls(){ :; }
pm_message(){ printf '%s\n' "$*"; }
pm_finish(){ :; }
sleep(){ :; }
directory=invalid
CFW_NAME=mock
ESUDO=
EOF
}
check_missing(){
  set +e
  out=$(XDG_DATA_HOME="$2" bash "$1" 2>&1)
  rc=$?
  set -e
  [[ "$rc" == 1 && "$out" == *"Game files missing"* ]] || { printf '%s\n' "$out"; exit 1; }
}
card="$tmp/card"
mkdir -p "$card/ROMS/Ports" "$card/ports/tinybunny/patches"
setup_pm "$card/MUOS/PortMaster"
cp "$root/port/Tiny Bunny.sh" "$card/ROMS/Ports/"
check_missing "$card/ROMS/Ports/Tiny Bunny.sh" "$tmp/no-xdg"
[[ -f "$card/ports/tinybunny/log.txt" ]]
mkdir -p "$tmp/knulli/ports/tinybunny/patches"
setup_pm "$tmp/xdg/PortMaster"
cp "$root/port/Tiny Bunny.sh" "$tmp/knulli/ports/"
check_missing "$tmp/knulli/ports/Tiny Bunny.sh" "$tmp/xdg"
[[ -f "$tmp/knulli/ports/tinybunny/log.txt" ]]
mkdir -p "$card/ports/tinybunny/game"
touch "$card/ports/tinybunny/game/archive.rpa"
printf '#!/bin/sh\nexit 1\n' > "$card/MUOS/PortMaster/harbourmaster"
chmod +x "$card/MUOS/PortMaster/harbourmaster"
set +e
out=$(XDG_DATA_HOME="$tmp/no-xdg" bash "$card/ROMS/Ports/Tiny Bunny.sh" 2>&1)
rc=$?
set -e
[[ "$rc" == 1 && "$out" == *"runtime unavailable"* ]] || { printf '%s\n' "$out"; exit 1; }
printf '%s\n' "muOS split and colocated PortMaster paths, missing game and missing runtime: PASS"
