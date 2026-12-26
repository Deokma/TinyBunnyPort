#!/usr/bin/env python3
"""Build a PortMaster ZIP containing only the reviewed port scaffold."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    "Tiny Bunny.sh",
    "tinybunny/cover.png",
    "tinybunny/gameinfo.xml",
    "tinybunny/port.json",
    "tinybunny/README.md",
    "tinybunny/screenshot.png",
    "tinybunny/tinybunny.gptk",
    "tinybunny/tinybunny.gptk.ini",
    "tinybunny/game/README.txt",
    "tinybunny/patches/zz_bridge84.rpe.py",
    "tinybunny/patches/zz_lowmem.rpe.py",
    "tinybunny/patches/zz_animation.rpe.py",
    "tinybunny/patches/zz_portmaster.rpy",
)

def build(output: Path) -> str:
    port = ROOT / "port"
    metadata = json.loads((port / "tinybunny/port.json").read_text(encoding="utf-8"))
    if metadata["name"] != "tinybunny.zip" or metadata["items"] != ["Tiny Bunny.sh", "tinybunny/"]:
        raise ValueError("Unexpected PortMaster metadata")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".zip", delete=False) as f:
        temp = Path(f.name)
    try:
        with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for name in FILES:
                source = port / name
                if not source.is_file() or source.is_symlink() or not source.resolve().is_relative_to(port.resolve()):
                    raise ValueError(f"Missing or unsafe port file: {name}")
                data = source.read_bytes()
                if source.suffix.lower() not in {".png"}:
                    data = data.replace(b"\r\n", b"\n")
                info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = (0o100755 if name.endswith(".sh") else 0o100644) << 16
                z.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
        with zipfile.ZipFile(temp) as z:
            if z.namelist() != list(FILES) or z.testzip() is not None:
                raise ValueError("ZIP verification failed")
            if b"\r\n" in z.read("Tiny Bunny.sh"):
                raise ValueError("Launcher must use LF")
        digest = hashlib.sha256(temp.read_bytes()).hexdigest()
        temp.replace(output)
        return digest
    finally:
        if temp.exists():
            temp.unlink()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist/muos-knulli-preview/tinybunny.zip")
    args = parser.parse_args()
    digest = build(args.out)
    print(f"{args.out}: {digest} ({len(FILES)} reviewed files)")
