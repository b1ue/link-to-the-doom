#!/usr/bin/env python3
"""Build dist/link-to-the-doom.pk3 directly from the user's ALttP (USA) ROM."""

from __future__ import annotations

import argparse
import shutil
import zipfile
from pathlib import Path

from tools.build_maps import build_all_maps
from tools.extract_assets import extract_all_assets
from tools.extract_audio import extract_all_audio
from tools.rom_reader import AlttpRom


def copy_pk3_src(src_dir: Path, dst_dir: Path) -> None:
    for item in src_dir.rglob("*"):
        rel = item.relative_to(src_dir)
        target = dst_dir / rel
        if item.is_dir():
            target.mkdir(parents=True, exist_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)


def pack_pk3(stage_dir: Path, out_pk3: Path) -> None:
    out_pk3.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(out_pk3, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for path in sorted(stage_dir.rglob("*")):
            if path.is_file():
                arc = path.relative_to(stage_dir).as_posix()
                zf.write(path, arc)
                count += 1
    size_mb = out_pk3.stat().st_size / (1024 * 1024)
    print(f"[build] Packed {count} files -> {out_pk3} ({size_mb:.2f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build A Link to the Doom (.pk3) from an ALttP USA ROM.")
    parser.add_argument("--rom", type=str, default=None, help="Path to ALttP (USA) .sfc/.smc/.zip")
    parser.add_argument("--skip-audio", action="store_true", help="Reuse already generated sounds/ & music/")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent
    stage = root / "build" / "pk3"
    stage.mkdir(parents=True, exist_ok=True)

    rom = AlttpRom(args.rom)
    print(f"[build] Using verified ALttP USA ROM: {rom.path}")

    extract_all_assets(rom, stage)
    if not args.skip_audio or not (stage / "music").exists():
        extract_all_audio(rom, stage)
    build_all_maps(rom, stage)
    copy_pk3_src(root / "pk3_src", stage)

    out_pk3 = root / "dist" / "link-to-the-doom.pk3"
    pack_pk3(stage, out_pk3)


if __name__ == "__main__":
    main()
