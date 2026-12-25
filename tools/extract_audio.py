"""Render ALttP's music and sound effects with the game's own SPC700 driver.

The ROM holds a sound driver, instrument samples and song data for the SNES
audio processor. `spc_render.c` emulates that processor, so every track and
effect comes from the ROM's data instead of a transcription.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from tools.rom_reader import AlttpRom

SR = 32000
GAIN = 1.9                      # leaves the loudest song just below full scale
COMMON_BANK, OVERWORLD_BANK, INDOOR_BANK = 0x998000, 0x9A9EF5, 0x9B8000

# lump: (song bank, song number, repeats)
MUSIC = {
    "M_TITLE": (OVERWORLD_BANK, 0x01, False),
    "M_OVERW": (OVERWORLD_BANK, 0x02, True),
    "M_RAIN": (OVERWORLD_BANK, 0x03, True),
    "M_DARKW": (OVERWORLD_BANK, 0x09, True),
    "M_CASTLE": (INDOOR_BANK, 0x10, True),
    "M_DUNG": (INDOOR_BANK, 0x11, True),
    "M_CAVE": (INDOOR_BANK, 0x12, True),
    "M_SANCT": (INDOOR_BANK, 0x14, True),
    "M_BOSS": (INDOOR_BANK, 0x15, True),
}

# lump: (CPU port, effect number)
SFX = {
    "SWDSLSH": (2, 0x01), "SWDSLS2": (2, 0x02), "SWDSLS3": (2, 0x03),
    "STUN": (2, 0x05), "ARWSHOT": (2, 0x07), "ARWHIT": (2, 0x08), "BOOMRNG": (2, 0x09),
    "BOMBDRP": (2, 0x0B), "BOMBEXP": (2, 0x0C), "STAIRS": (2, 0x16), "FALL": (2, 0x20),
    "BUSHCT": (2, 0x1F), "MANTLE": (2, 0x22), "LNKHURT": (2, 0x26), "LNKDIE": (2, 0x27),
    "LANTERN": (2, 0x2A), "LOWLIFE": (2, 0x2B),
    "SWDBEAM": (3, 0x01), "ENMHIT": (3, 0x08), "ENMDIE": (3, 0x09), "RUPEE": (3, 0x0A),
    "HEART": (3, 0x0B), "TEXT": (3, 0x0C), "CHESTOPN": (3, 0x0E), "ITEMGET": (3, 0x0F),
    "DOOROPN": (3, 0x15), "SECRET": (3, 0x1B), "BOSSHIT": (3, 0x21), "SWDSPIN": (3, 0x23),
    "KEYGET": (3, 0x2F), "SWDCHRG": (3, 0x37),
}


def load_bank(rom: AlttpRom, ram: bytearray, ea: int) -> None:
    """Copy one upload list (length, destination, data...) into SPC700 memory."""
    while n := rom.get_word(ea):
        dst, src = rom.get_word(ea + 2), rom.lorom_offset(ea) + 4
        ram[dst:dst + n] = rom.data[src:src + n]
        src += n
        ea = (src >> 15) << 16 | 0x808000 | (src & 0x7FFF)


def write_ogg(pcm: np.ndarray, out_path: Path, loop_start: int | None = None) -> None:
    pcm = np.clip(pcm.astype(np.float32) * GAIN, -32768, 32767).astype("<i2")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(SR),
           "-ac", str(1 if pcm.ndim == 1 else 2), "-i", "-", "-c:a", "libvorbis", "-q:a", "4"]
    if loop_start is not None:      # sample positions read by GZDoom
        cmd += ["-metadata", f"LOOP_START={loop_start}", "-metadata", f"LOOP_END={len(pcm)}"]
    subprocess.run([*cmd, str(out_path)], input=pcm.tobytes(), check=True)


def extract_all_audio(rom: AlttpRom, pk3_dir: Path) -> None:
    compiler = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if not compiler:
        raise RuntimeError("Rendering the ROM's audio needs a C compiler (install gcc or clang).")
    music, sounds = pk3_dir / "music", pk3_dir / "sounds"
    music.mkdir(parents=True, exist_ok=True)
    sounds.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp_name:
        tmp = Path(tmp_name)
        renderer = tmp / "spc_render"
        subprocess.run([compiler, "-O2", "-o", str(renderer),
                        str(Path(__file__).with_name("spc_render.c")), "-lm"], check=True)
        images = {}
        for bank in (OVERWORLD_BANK, INDOOR_BANK):
            ram = bytearray(65536)
            load_bank(rom, ram, COMMON_BANK)
            load_bank(rom, ram, bank)
            images[bank] = tmp / f"{bank:x}.bin"
            images[bank].write_bytes(ram)

        def render(lump: str, bank: int, port: int, number: int, seconds: int, loop: bool = False):
            raw = tmp / f"{lump}.raw"
            args = [str(renderer), str(images[bank]), str(port), str(number), str(seconds), str(raw)]
            done = subprocess.run(args + ["loop"] * loop, check=True, capture_output=True, text=True)
            return np.fromfile(raw, "<i2").reshape(-1, 2), done.stdout.split()

        def song(item) -> str:
            lump, (bank, number, repeats) = item
            pcm, loop = render(lump, bank, 0, number, 240 if repeats else 90, repeats)
            if repeats and not loop:
                raise ValueError(f"{lump}: no loop point found")
            if not repeats:
                audible = np.nonzero(np.abs(pcm).max(axis=1) > 40)[0]
                pcm = pcm[:audible[-1] + SR]
            write_ogg(pcm, music / f"{lump}.ogg", int(loop[1]) if loop else None)
            return f"{lump} {len(pcm) / SR:.0f}s"

        def effect(item) -> None:
            lump, (port, number) = item
            pcm, _ = render(lump, INDOOR_BANK, port, number, 4)
            mono = pcm.astype(np.int32).sum(axis=1) // 2    # GZDoom positions mono sounds
            audible = np.nonzero(np.abs(mono) > 40)[0]
            if not len(audible):
                raise ValueError(f"{lump}: effect is silent")
            write_ogg(mono[audible[0]:audible[-1] + 320], sounds / f"{lump}.ogg")

        with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) // 2)) as pool:
            print("[extract_audio] Music:", ", ".join(pool.map(song, MUSIC.items())))
            list(pool.map(effect, SFX.items()))
        print(f"[extract_audio] {len(SFX)} sound effects")


if __name__ == "__main__":
    extract_all_audio(AlttpRom(), Path(__file__).resolve().parent.parent / "build" / "pk3")
