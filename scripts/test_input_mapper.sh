#!/usr/bin/env bash
# Exercise the exact mapper selection function used by the launcher.
# No controller access, SSH, actual Ren'Py or user data.
set -euo pipefail
root="$(cd -- "$(dirname -- "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
controlfolder="$tmp/PortMaster"
GAMEDIR="$tmp/game files"
renpydir="$GAMEDIR/renpy"
mkdir -p "$controlfolder" "$GAMEDIR" "$renpydir"
# shellcheck disable=SC1090
source <(sed -n '/^start_input_mapper() {$/,/^}$/p' "$root/port/Tiny Bunny.sh")
cp "$root/port/tinybunny/tinybunny.gptk" "$GAMEDIR/tinybunny.gptk"
cp "$root/port/tinybunny/tinybunny.gptk.ini" "$GAMEDIR/tinybunny.gptk.ini"
printf '#!/bin/sh\nexit 0\n' > "$controlfolder/gptokeyb2"
chmod +x "$controlfolder/gptokeyb2"
capture() { printf '%s\n' "$@" > "$tmp/mapped"; }
v1() { capture legacy "$@"; }
v2() { capture dual "$@"; }
GPTOKEYB=v1
GPTOKEYB2=v2
check() {
  local expected="$1" profile="$2"
  start_input_mapper
  wait
  mapfile -t args < "$tmp/mapped"
  [[ "${args[0]}" == "$expected" &&
     "${args[1]}" == "$renpydir/lib/py3-linux-aarch64/startRENPY" &&
     "${args[2]}" == -c &&
     "${args[3]}" == "$GAMEDIR/$profile" &&
     "${#args[@]}" == 4 ]]
}
check dual tinybunny.gptk.ini
TB_INPUT_MAPPER=legacy check legacy tinybunny.gptk
GPTOKEYB2= check legacy tinybunny.gptk
chmod -x "$controlfolder/gptokeyb2"
check legacy tinybunny.gptk
chmod +x "$controlfolder/gptokeyb2"
mv "$GAMEDIR/tinybunny.gptk.ini" "$GAMEDIR/tinybunny.gptk.ini.test-disabled"
check legacy tinybunny.gptk
printf '%s\n' "gptokeyb2 preference and all four legacy fallbacks: PASS"
