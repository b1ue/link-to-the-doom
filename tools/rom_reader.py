"""SNES LoROM reader, LC-LZ2 decompressor, and ALttP (USA) data decoder."""

from __future__ import annotations

import hashlib
import os
import zipfile
from functools import lru_cache
from pathlib import Path

ZELDA3_SHA1_US = "6D4F10A8B10E10DBE624CB23CF03B88BB8252973"

HIGH_3BIT_SPRITE_SHEETS = {0x52, 0x53, 0x5A, 0x5B, 0x5C, 0x5E, 0x5F}


def snes_color_to_rgb(c: int) -> tuple[int, int, int]:
    r = c & 0x1F
    g = (c >> 5) & 0x1F
    b = (c >> 10) & 0x1F
    return ((r << 3) | (r >> 2), (g << 3) | (g >> 2), (b << 3) | (b >> 2))


def locate_rom(explicit_path: str | None = None, cache_dir: Path | None = None) -> Path:
    """Locate the ALttP USA ROM, extracting from ~/Downloads zip into build/ if needed."""
    candidates: list[Path] = []
    if explicit_path:
        candidates.append(Path(explicit_path).expanduser())
    root = Path(__file__).resolve().parent.parent
    candidates.extend([
        root / "build" / "zelda3.sfc",
        root / "zelda3.sfc",
        Path.home() / "Downloads" / "Legend of Zelda, The - A Link to the Past (USA).sfc",
        Path.home() / "Downloads" / "Legend of Zelda, The_ A Link to the Past.zip",
    ])

    for p in candidates:
        if not p.is_file():
            continue
        if p.suffix.lower() == ".zip":
            out_dir = cache_dir or (root / "build")
            out_dir.mkdir(parents=True, exist_ok=True)
            out_path = out_dir / "zelda3.sfc"
            with zipfile.ZipFile(p, "r") as zf:
                for name in zf.namelist():
                    if name.lower().endswith((".sfc", ".smc")):
                        out_path.write_bytes(zf.read(name))
                        return out_path
        else:
            return p

    raise FileNotFoundError(
        "Could not find ALttP (USA) ROM. Pass --rom /path/to/zelda3.sfc or place it in ~/Downloads."
    )


class AlttpRom:
    def __init__(self, path: str | Path | None = None):
        self.path = locate_rom(str(path) if path else None)
        raw = self.path.read_bytes()
        if (len(raw) & 0xFFFFF) == 0x200:
            raw = raw[0x200:]
        self.data = raw
        self.sha1 = hashlib.sha1(self.data).hexdigest().upper()
        if self.sha1 != ZELDA3_SHA1_US:
            raise ValueError(
                f"Unexpected ROM SHA-1 {self.sha1}. Expected USA ALttP ({ZELDA3_SHA1_US})."
            )
        # Use the verified USA ROM as the only source of graphics lookup tables.
        # The bank, high and low bytes of each pointer live in separate arrays.
        pointers = [
            (self.data[0x4F80 + i] << 16) | (self.data[0x505F + i] << 8) | self.data[0x513E + i]
            for i in range(115 + 108)
        ]
        self.bg_ptrs = pointers[:115]
        self.sprite_ptrs = pointers[115:]
        self.main_tilesets = [self.data[i:i + 8] for i in range(0x6073, 0x6073 + 34 * 8, 8)]
        self.aux_tilesets = [self.data[i:i + 4] for i in range(0x5D97, 0x5D97 + 67 * 4, 4)]
        # Each palette record has three signed selectors and one unused byte.
        self.ow_bg_pal_info = [
            tuple(v if v < 128 else v - 256 for v in self.data[i:i + 3])
            for i in range(0x75504, 0x75504 + 31 * 4, 4)
        ]
        self._map32_table: list[tuple[int, int, int, int]] | None = None
        self._map16_to_map8: list[int] | None = None
        self._map8_tile_attr: bytes | None = None

    def lorom_offset(self, ea: int) -> int:
        assert ea & 0x8000, f"Invalid LoROM address: 0x{ea:06x}"
        return ((ea >> 16) & 0x7F) * 0x8000 + (ea & 0x7FFF)

    def get_byte(self, ea: int) -> int:
        return self.data[self.lorom_offset(ea)]

    def get_word(self, ea: int) -> int:
        return self.get_byte(ea) | (self.get_byte(ea + 1) << 8)

    def get_24(self, ea: int) -> int:
        return self.get_byte(ea) | (self.get_byte(ea + 1) << 8) | (self.get_byte(ea + 2) << 16)

    def get_bytes(self, ea: int, n: int) -> bytes:
        out = bytearray(n)
        for i in range(n):
            out[i] = self.get_byte(ea)
            ea += 1
            if (ea & 0x8000) == 0:
                ea += 0x8000
        return bytes(out)

    def get_words(self, ea: int, n: int) -> list[int]:
        out: list[int] = []
        for _ in range(n):
            out.append(self.get_word(ea))
            ea += 2
            if (ea & 0x8000) == 0:
                ea += 0x8000
        return out

    def decomp(self, ea: int, offset_is_be: bool = True) -> bytes:
        """LC-LZ2 decompressor matching ALttP bank00 / bank02 routines."""
        res = bytearray()

        def nxt() -> int:
            nonlocal ea
            val = self.get_byte(ea)
            ea += 1
            if (ea & 0xFFFF) == 0:
                ea += 0x8000
            return val

        while True:
            b = nxt()
            if b == 0xFF:
                return bytes(res)
            if (b & 0xE0) != 0xE0:
                length = (b & 0x1F) + 1
                cmd = b & 0xE0
            else:
                cmd = (b << 3) & 0xE0
                length = (((b & 3) << 8) | nxt()) + 1

            if cmd == 0x00:
                for _ in range(length):
                    res.append(nxt())
            elif cmd & 0x80:
                b0, b1 = nxt(), nxt()
                offs = ((b0 << 8) | b1) if offset_is_be else (b0 | (b1 << 8))
                for _ in range(length):
                    res.append(res[offs])
                    offs += 1
            elif (cmd & 0x40) == 0:
                v = nxt()
                res.extend([v] * length)
            elif (cmd & 0x20) == 0:
                v0, v1 = nxt(), nxt()
                for i in range(length):
                    res.append(v0 if (i & 1) == 0 else v1)
            else:
                v = nxt()
                for _ in range(length):
                    res.append(v)
                    v = (v + 1) & 0xFF

    # ------------------------------------------------------------------
    # Tile & Sheet Decoders
    # ------------------------------------------------------------------

    @lru_cache(maxsize=256)
    def decode_bg_sheet_3bpp(self, sheet_idx: int, high: bool = False) -> list[list[int]]:
        """Return 64 8x8 tiles (each 64 palette indices 0..15)."""
        raw = self.decomp(self.bg_ptrs[sheet_idx], offset_is_be=False)
        tiles: list[list[int]] = []
        num_tiles = min(64, len(raw) // 24)
        for t in range(num_tiles):
            offs = t * 24
            pix = [0] * 64
            for y in range(8):
                d0 = raw[offs + y * 2]
                d1 = raw[offs + y * 2 + 1]
                d2 = raw[offs + 16 + y]
                for x in range(8):
                    bit = 7 - x
                    v = ((d0 >> bit) & 1) | (((d1 >> bit) & 1) << 1) | (((d2 >> bit) & 1) << 2)
                    if high and v != 0:
                        v |= 8
                    pix[y * 8 + x] = v
            tiles.append(pix)
        while len(tiles) < 64:
            tiles.append([0] * 64)
        return tiles

    @lru_cache(maxsize=256)
    def decode_sprite_sheet_3bpp(self, sheet_idx: int) -> list[list[int]]:
        """Decode one 128x32 sprite sheet into 64 8x8 tiles (0..15)."""
        if sheet_idx < 12:
            raw = self.get_bytes(self.sprite_ptrs[sheet_idx], 0x600)
        else:
            raw = self.decomp(self.sprite_ptrs[sheet_idx], offset_is_be=False)
        high = sheet_idx in HIGH_3BIT_SPRITE_SHEETS
        tiles: list[list[int]] = []
        num_tiles = min(64, len(raw) // 24)
        for t in range(num_tiles):
            offs = t * 24
            pix = [0] * 64
            for y in range(8):
                d0 = raw[offs + y * 2]
                d1 = raw[offs + y * 2 + 1]
                d2 = raw[offs + 16 + y]
                for x in range(8):
                    bit = 7 - x
                    v = ((d0 >> bit) & 1) | (((d1 >> bit) & 1) << 1) | (((d2 >> bit) & 1) << 2)
                    if high and v != 0:
                        v |= 8
                    pix[y * 8 + x] = v
            tiles.append(pix)
        while len(tiles) < 64:
            tiles.append([0] * 64)
        return tiles

    def decode_link_4bpp_sheet(self) -> tuple[int, int, bytes]:
        """Decode Link's 4bpp 128x448 sprite sheet (uncompressed at 0x108000)."""
        height = 448
        raw = self.get_bytes(0x108000, 0x800 * height // 32)
        dst = bytearray(128 * height)
        for i in range(16 * height // 8):
            tx, ty = i % 16, i // 16
            offs = i * 32
            for y in range(8):
                d0 = raw[offs + y * 2]
                d1 = raw[offs + y * 2 + 1]
                d2 = raw[offs + y * 2 + 16]
                d3 = raw[offs + y * 2 + 17]
                for x in range(8):
                    bit = 7 - x
                    v = (
                        ((d0 >> bit) & 1)
                        | (((d1 >> bit) & 1) << 1)
                        | (((d2 >> bit) & 1) << 2)
                        | (((d3 >> bit) & 1) << 3)
                    )
                    dst[(ty * 8 + y) * 128 + (tx * 8 + x)] = v
        return 128, height, bytes(dst)

    def decode_2bpp_sheet(self, sprite_sheet_idx: int, height: int = 64) -> tuple[int, int, bytes]:
        raw = self.decomp(self.sprite_ptrs[sprite_sheet_idx], offset_is_be=False)
        dst = bytearray(128 * height)
        num_tiles = min(16 * height // 8, len(raw) // 16)
        for i in range(num_tiles):
            tx, ty = i % 16, i // 16
            offs = i * 16
            for y in range(8):
                d0 = raw[offs + y * 2]
                d1 = raw[offs + y * 2 + 1]
                for x in range(8):
                    bit = 7 - x
                    v = ((d0 >> bit) & 1) | (((d1 >> bit) & 1) << 1)
                    dst[(ty * 8 + y) * 128 + (tx * 8 + x)] = v
        return 128, height, bytes(dst)

    # ------------------------------------------------------------------
    # Palettes
    # ------------------------------------------------------------------

    def get_overworld_cgram(self, area_idx: int) -> list[tuple[int, int, int]]:
        """Build 128-color BG CGRAM (8 palettes x 16 colors) for an overworld area."""
        cgram = [(0, 0, 0)] * 128
        is_dark = area_idx >= 64
        pal_idx = self.get_byte(0x80FD1C + (area_idx & 0x7F))
        pal_main_table = self.get_words(0x9BE6C8, 210)
        pal_aux12_table = self.get_words(0x9BE86C, 420)
        pal_aux3_table = self.get_words(0x9BE604, 98)

        # Base grass / ground background color (CGRAM 0)
        main_mode = 1 if is_dark else 0
        if area_idx in (3, 5, 7, 67, 69, 71):  # Death Mountain
            main_mode = 3 if is_dark else 2
        elif area_idx in (0, 64):  # Lost Woods / Skull Woods
            main_mode = 1 if is_dark else 0

        # Load main OW palettes (palettes 2..6 low colors 1..7)
        main_src = pal_main_table[main_mode * 35 : (main_mode + 1) * 35]
        for row in range(5):
            base = (2 + row) * 16
            for j in range(7):
                cgram[base + 1 + j] = snes_color_to_rgb(main_src[row * 7 + j])

        # Load aux1, aux2, aux3 from self.ow_bg_pal_info
        info = self.ow_bg_pal_info[pal_idx % len(self.ow_bg_pal_info)]
        aux1, aux2, aux3 = info
        if aux1 >= 0:
            src1 = pal_aux12_table[aux1 * 21 : (aux1 + 1) * 21]
            for row in range(3):
                base = (2 + row) * 16
                for j in range(7):
                    cgram[base + 9 + j] = snes_color_to_rgb(src1[row * 7 + j])
        if aux2 >= 0:
            src2 = pal_aux12_table[aux2 * 21 : (aux2 + 1) * 21]
            for row in range(3):
                base = (5 + row) * 16
                for j in range(7):
                    cgram[base + 9 + j] = snes_color_to_rgb(src2[row * 7 + j])
        if aux3 >= 0:
            src3 = pal_aux3_table[aux3 * 7 : (aux3 + 1) * 7]
            for j in range(7):
                cgram[7 * 16 + 1 + j] = snes_color_to_rgb(src3[j])

        # Base backdrop color (grass green in LW, olive-brown in DW, rock in DM)
        grass_col = snes_color_to_rgb(0x2669 if not is_dark else 0x1D8C)
        if main_mode in (2, 3):
            grass_col = snes_color_to_rgb(0x294A if not is_dark else 0x18C6)
        for p in range(8):
            cgram[p * 16] = grass_col
            cgram[p * 16 + 8] = grass_col
        return cgram

    def get_dungeon_cgram(self, palset_idx: int = 0) -> list[tuple[int, int, int]]:
        """Build 128-color BG CGRAM for a dungeon palette set."""
        cgram = [(16, 16, 24)] * 128
        dung_pal = self.get_words(0x9BD734, 1800)
        pal_main = palset_idx % 20
        src = dung_pal[pal_main * 90 : (pal_main + 1) * 90]
        for row in range(6):
            base = (2 + row) * 16
            for j in range(15):
                cgram[base + 1 + j] = snes_color_to_rgb(src[row * 15 + j])
        return cgram

    def get_sprite_palettes(self) -> dict[str, list[tuple[int, int, int]]]:
        """Extract authentic ALttP sprite palettes (Link, Soldiers, Enemies, Items, HUD)."""
        main_spr = [snes_color_to_rgb(w) for w in self.get_words(0x9BD218, 120)]
        armor = [snes_color_to_rgb(w) for w in self.get_words(0x9BD308, 75)]
        aux1 = [snes_color_to_rgb(w) for w in self.get_words(0x9BD4E0, 168)]
        aux3 = [snes_color_to_rgb(w) for w in self.get_words(0x9BD39E, 84)]
        hud = [snes_color_to_rgb(w) for w in self.get_words(0x9BD660, 64)]
        sword = [snes_color_to_rgb(w) for w in self.get_words(0x9BD630, 12)]
        shield = [snes_color_to_rgb(w) for w in self.get_words(0x9BD648, 12)]

        # Build full 16-color sprite palettes (index 0 = transparent)
        def p16(colors: list[tuple[int, int, int]]) -> list[tuple[int, int, int]]:
            res = [(0, 0, 0)] + list(colors[:15])
            while len(res) < 16:
                res.append((0, 0, 0))
            return res

        return {
            "link_green": p16(armor[0:15]),
            "link_blue": p16(armor[15:30]),
            "link_red": p16(armor[30:45]),
            "spr_main_0": p16(main_spr[0:15]),    # red / fire / hearts / octorok
            "spr_main_1": p16(main_spr[15:30]),   # blue / water / blue soldier
            "spr_main_2": p16(main_spr[30:45]),   # green / rupee / green soldier
            "spr_main_3": p16(main_spr[45:60]),   # gold / yellow / keys / zelda
            "spr_main_4": p16(main_spr[60:75]),   # dark red / shadow
            "spr_main_5": p16(main_spr[75:90]),
            "spr_main_6": p16(main_spr[90:105]),
            "spr_main_7": p16(main_spr[105:120]),
            "aux1_0": p16(aux1[0:15]),
            "aux1_1": p16(aux1[15:30]),
            "aux3_0": p16(aux3[0:15]),
            "hud": hud,
            "sword": sword,
            "shield": shield,
        }

    # ------------------------------------------------------------------
    # Overworld Map & Tile Rendering
    # ------------------------------------------------------------------

    def get_map32_to_map16(self) -> list[tuple[int, int, int, int]]:
        if self._map32_table is not None:
            return self._map32_table
        table: list[tuple[int, int, int, int]] = []
        for i in range(2218):
            quads = []
            for base in (0x838000, 0x83B400, 0x848000, 0x84B400):
                ov = [self.get_byte(base + i * 6 + j) for j in range(6)]
                quads.append([
                    ov[0] | ((ov[4] >> 4) << 8),
                    ov[1] | ((ov[4] & 0xF) << 8),
                    ov[2] | ((ov[5] >> 4) << 8),
                    ov[3] | ((ov[5] & 0xF) << 8),
                ])
            for j in range(4):
                table.append((quads[0][j], quads[1][j], quads[2][j], quads[3][j]))
        self._map32_table = table
        return table

    def get_map16_to_map8(self) -> list[int]:
        if self._map16_to_map8 is None:
            self._map16_to_map8 = self.get_words(0x8F8000, 3752 * 4)
        return self._map16_to_map8

    def get_map8_tile_attr(self) -> bytes:
        if self._map8_tile_attr is None:
            self._map8_tile_attr = self.get_bytes(0x8E9459, 512)
        return self._map8_tile_attr

    def get_overworld_screen_map16(self, screen_idx: int) -> list[list[int]]:
        """Decode one overworld screen (0..127) into a 32x32 grid of Map16 tile IDs."""
        hi_addr = self.get_24(0x82F94D + screen_idx * 3)
        lo_addr = self.get_24(0x82FB2D + screen_idx * 3)
        hi = self.decomp(hi_addr, offset_is_be=True)
        lo = self.decomp(lo_addr, offset_is_be=True)
        m32_table = self.get_map32_to_map16()
        grid = [[0] * 32 for _ in range(32)]
        for y32 in range(16):
            for x32 in range(16):
                idx = y32 * 16 + x32
                m32 = lo[idx] | (hi[idx] << 8)
                if m32 < len(m32_table):
                    tl, tr, bl, br = m32_table[m32]
                else:
                    tl = tr = bl = br = 0
                grid[y32 * 2][x32 * 2] = tl
                grid[y32 * 2][x32 * 2 + 1] = tr
                grid[y32 * 2 + 1][x32 * 2] = bl
                grid[y32 * 2 + 1][x32 * 2 + 1] = br
        return grid

    def get_full_overworld_map16(self, dark_world: bool = False) -> list[list[int]]:
        """Decode all 64 screens of Light World (0..63) or Dark World (64..127) -> 256x256 Map16."""
        base = 64 if dark_world else 0
        full = [[0] * 256 for _ in range(256)]
        for sy in range(8):
            for sx in range(8):
                scr = self.get_overworld_screen_map16(base + sy * 8 + sx)
                for y in range(32):
                    full[sy * 32 + y][sx * 32 : (sx + 1) * 32] = scr[y]
        return full

    @lru_cache(maxsize=64)
    def load_bg_vram_tiles(self, main_idx: int, aux_idx: int) -> list[list[int]]:
        """Load 512 8x8 BG tiles (slots 7..0) exactly as InitializeTilesets does."""
        mt = self.main_tilesets[main_idx]
        at = self.aux_tilesets[aux_idx] if aux_idx < len(self.aux_tilesets) else [0, 0, 0, 0]
        sheets = [
            mt[0],
            mt[1],
            mt[2],
            at[0] if at[0] else mt[3],
            at[1] if at[1] else mt[4],
            at[2] if at[2] else mt[5],
            at[3] if at[3] else mt[6],
            mt[7],
        ]
        slots = [7, 6, 5, 4, 3, 2, 1, 0]
        vram: list[list[int]] = []
        for sheet_id, slot in zip(sheets, slots):
            if main_idx >= 0x20:
                high = slot in (7, 2, 3, 4)
            else:
                high = slot >= 4
            vram.extend(self.decode_bg_sheet_3bpp(sheet_id, high=high))
        return vram  # 512 tiles

    def render_map16_rgb(
        self,
        map16_id: int,
        vram: list[list[int]],
        cgram: list[tuple[int, int, int]],
    ) -> list[tuple[int, int, int]]:
        """Render one 16x16 Map16 tile to 256 RGB pixels."""
        m8 = self.get_map16_to_map8()
        out = [(0, 0, 0)] * 256
        base = map16_id * 4
        for q in range(4):
            desc = m8[base + q] if (base + q) < len(m8) else 0
            tile_id = desc & 0x1FF
            pal = (desc >> 10) & 7
            hflip = bool(desc & 0x4000)
            vflip = bool(desc & 0x8000)
            tile_pix = vram[tile_id]
            qx = (q & 1) * 8
            qy = (q >> 1) * 8
            for y in range(8):
                sy = 7 - y if vflip else y
                for x in range(8):
                    sx = 7 - x if hflip else x
                    cidx = tile_pix[sy * 8 + sx]
                    out[(qy + y) * 16 + (qx + x)] = cgram[pal * 16 + cidx]
        return out

    def get_map16_attr(self, map16_id: int) -> tuple[int, int, int, int]:
        """Return the 4 subtile collision attributes (TL, TR, BL, BR) for a Map16 tile."""
        m8 = self.get_map16_to_map8()
        attrs = self.get_map8_tile_attr()
        base = map16_id * 4
        res = []
        for q in range(4):
            desc = m8[base + q] if (base + q) < len(m8) else 0
            res.append(attrs[desc & 0x1FF])
        return (res[0], res[1], res[2], res[3])

    def get_overworld_entrances(self) -> list[dict]:
        """Return all 129 overworld entrances with world-space Map16 coordinates."""
        area_heads = self.get_bytes(0x82A5EC, 64)
        out = []
        for i in range(129):
            area = self.get_word(0x9BB96F + i * 2)
            pos = self.get_word(0x9BBA71 + i * 2)
            ent_id = self.get_byte(0x9BBB73 + i)
            dark = area >= 64
            a64 = area & 63
            head = area_heads[a64]
            hx, hy = (head & 7) * 32, (head >> 3) * 32
            lx = (pos >> 1) & 0x3F
            ly = (pos >> 7) & 0x3F
            out.append({
                "index": i,
                "area": area,
                "dark": dark,
                "wx": hx + lx,
                "wy": hy + ly,
                "entrance_id": ent_id,
            })
        return out

    def get_overworld_sprites(self, stage: int = 1, dark_world: bool = False) -> list[dict]:
        """Return ROM overworld sprites for Light World (stage 0/1/2) or Dark World."""
        area_heads = self.get_bytes(0x82A5EC, 64)
        base_table = 0x89CA21 if dark_world else (0x89C881, 0x89C901, 0x89CA21)[stage]
        start_area = 64 if dark_world else 0
        out = []
        for a in range(start_area, start_area + 64):
            a64 = a & 63
            if area_heads[a64] != a64:
                continue
            ea = 0x890000 + self.get_word(base_table + a * 2)
            hx, hy = (a64 & 7) * 32, (a64 >> 3) * 32
            while True:
                y = self.get_byte(ea)
                if y == 0xFF:
                    break
                x = self.get_byte(ea + 1)
                spr_id = self.get_byte(ea + 2)
                out.append({
                    "area": a,
                    "wx": hx + x,
                    "wy": hy + y,
                    "sprite_id": spr_id,
                })
                ea += 3
        return out

    def get_dungeon_room_summary(self, room_idx: int) -> dict:
        """Decode basic header, sprites, chests, doors, and objects of a dungeon room."""
        p = 0x1F8000 + room_idx * 3
        room_addr = self.get_byte(p) | (self.get_byte(p + 1) << 8) | (self.get_byte(p + 2) << 16)
        hp = 0x40000 | self.get_word(0x4F502 + room_idx * 2)
        if hp == 0x4FFEF:
            hp = 0x82EDC5
        floor_byte = self.get_byte(room_addr)
        layout_byte = self.get_byte(room_addr + 1)
        flags = self.get_byte(hp)

        # Decode sprites
        spr_ea = 0x890000 + self.get_word(0x89D62E + room_idx * 2) + 1
        sprites = []
        while self.get_byte(spr_ea) != 0xFF:
            sy, sx, st = self.get_byte(spr_ea), self.get_byte(spr_ea + 1), self.get_byte(spr_ea + 2)
            if st == 0xE4 and sy in (0xFE, 0xFD):
                if sprites:
                    sprites[-1]["drop"] = "key" if sy == 0xFE else "big_key"
            else:
                sprites.append({
                    "x": sx & 0x1F,
                    "y": sy & 0x1F,
                    "lower": bool(sy & 0x80),
                    "sprite_id": st + (0x100 if sx >= 0xE0 else 0),
                })
            spr_ea += 3

        # Decode chests
        chests = []
        cea = 0x81E96E
        for i in range(504 // 3):
            rm = self.get_word(cea + i * 3)
            if (rm & 0x7FFF) == room_idx:
                chests.append({"item_id": self.get_byte(cea + i * 3 + 2), "big": bool(rm & 0x8000)})

        return {
            "room": room_idx,
            "floor1": floor_byte & 0xF,
            "floor2": floor_byte >> 4,
            "layout": layout_byte >> 2,
            "lights_out": bool(flags & 1),
            "palette": self.get_byte(hp + 1),
            "blockset": self.get_byte(hp + 2),
            "sprites": sprites,
            "chests": chests,
        }


if __name__ == "__main__":
    rom = AlttpRom()
    print(f"Loaded ALttP USA ROM: {rom.path} (SHA1={rom.sha1})")
    lw = rom.get_full_overworld_map16(dark_world=False)
    dw = rom.get_full_overworld_map16(dark_world=True)
    ents = rom.get_overworld_entrances()
    sprs = rom.get_overworld_sprites(stage=1, dark_world=False)
    print(f"Light World: {len(lw)}x{len(lw[0])} Map16 tiles | Dark World: {len(dw)}x{len(dw[0])}")
    print(f"Entrances: {len(ents)} | LW Stage-1 Sprites: {len(sprs)}")
