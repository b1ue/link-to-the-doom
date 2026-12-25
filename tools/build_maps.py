"""True-to-ROM ALttP -> UDMF 3D Map Converter for GZDoom 4.7.1.

- MAP01: Real ROM Light World Overworld (228x132 Map16 tiles at 64-unit 1:1 flat alignment, exact ROM Map16 art!)
- MAP02: Real ROM Hyrule Castle & Dungeon Cells (13 ROM rooms with explicit stair links)
- MAP03: Real ROM Eastern Palace (13 stitched ROM rooms decoded directly via dungeon_decoder.py!)
- MAP04: Real ROM Dark World Overworld / Pyramid of Power (128x128 Map16 tiles at 64-unit 1:1 flat alignment!)
- MAP05 / MAP06: House and secret passage.
- MAP07: Escape tunnels and Sanctuary.
"""

from __future__ import annotations

import json
import struct
from collections import deque
from dataclasses import dataclass, replace
from pathlib import Path

from tools.dungeon_decoder import (
    CELL_CARPET,
    CELL_FLOOR,
    CELL_FLOOR2,
    CELL_PILLAR,
    CELL_PIT,
    CELL_STAIR,
    CELL_VOID,
    CELL_WALL_LOW,
    CELL_WATER,
    DecodedRoom,
    decode_dungeon_room,
)
from tools.rom_reader import AlttpRom

# DoomEdNums (must match ZMAPINFO!)
ED_PLAYER1 = 1
ED_GREEN_SOLDIER = 15001
ED_BLUE_SOLDIER = 15002
ED_RED_SOLDIER = 15003
ED_OCTOROK = 15004
ED_MOBLIN = 15005
ED_TEKTITE = 15006
ED_KEESE = 15007
ED_ROPE = 15008
ED_STALFOS = 15009
ED_BALLCHAIN_BOSS = 15010
ED_ARMOS_BOSS = 15011
ED_RAT = 15012
ED_POPO = 15013
ED_EYEGORE = 15014
ED_RED_EYEGORE = 15015
ED_ANTIFAIRY = 15016
ED_ROAD_GUARD = 15017

ED_BUSH = 16001
ED_POT = 16002
ED_TORCH_LIT = 16003
ED_TORCH_UNLIT = 16004
ED_CHEST_KEY = 16010
ED_CHEST_BOMBS = 16011
ED_CHEST_BOW = 16012
ED_CHEST_BOOMERANG = 16013
ED_CHEST_HEARTCONT = 16014
ED_CHEST_MASTERSWORD = 16015
ED_CHEST_PENDANT = 16016
ED_CHEST_RUPEE = 16017
ED_CHEST_LAMP = 16018
ED_CHEST_ROM = 16019
ED_LOCKED_DOOR = 16020
ED_CRACKED_WALL = 16021
ED_CELL_DOOR = 16022
ED_TREE = 16030
ED_DARK_TREE = 16031
ED_STATUE = 16032
ED_SIGN = 16033
ED_STAIR_WARP = 16040
ED_STAIR_DEST = 16041

ED_NPC_UNCLE = 17001
ED_NPC_ZELDA = 17002

ED_PORTAL_CASTLE = 18001
ED_PORTAL_EASTERN = 18002
ED_PORTAL_DARKWORLD = 18003
ED_PORTAL_OVERWORLD = 18004
ED_PORTAL_PASSAGE = 18005
ED_PORTAL_COURTYARD = 18006
ED_MANTLE = 18007
ED_SANCTUARY_EXIT = 18008

ED_HEART = 19001
ED_HEART_CONT = 19002
ED_RUPEE_G = 19003
ED_RUPEE_B = 19004
ED_RUPEE_R = 19005
ED_MAGIC = 19006
ED_KEY = 19007
ED_BOMBS = 19008
ED_ARROWS = 19009

WALKABLE_ATTRS = {
    0x00, 0x05, 0x06, 0x07, 0x09, 0x0A, 0x0E, 0x0F,
    0x14, 0x15, 0x16, 0x17, 0x1D, 0x1E, 0x1F,
    0x21, 0x22, 0x23, 0x24, 0x25, 0x38, 0x39, 0x3A, 0x3B, 0x3C,
    0x40, 0x41, 0x45, 0x47, 0x48, 0x49, 0x4A, 0x4B,
    0x50, 0x51, 0x52, 0x53, 0x54, 0x55, 0x56,
    0x5E, 0x5F, 0x60, 0x61, 0x62, 0x64, 0x65, 0x66,
    0xA6, 0xA7, 0xBE, 0xBF,
}
BUSH_ATTRS = {0x50, 0x51, 0x52, 0x53, 0x54, 0x55, 0x56}
LEDGE_ATTRS = {0x28, 0x29, 0x2A, 0x2B, 0x2C, 0x2D, 0x2E, 0x2F}


@dataclass(frozen=True)
class CellStyle:
    floor_z: int
    ceil_z: int
    floor_tex: str
    ceil_tex: str
    wall_tex: str
    light: int
    solid: bool = False


@dataclass
class ThingDef:
    x: float
    y: float
    angle: int
    ednum: int
    z: float = 0.0
    tid: int = 0
    args: tuple[int, int, int, int, int] = (0, 0, 0, 0, 0)


class UdmfGridBuilder:
    """Greedy-meshed, T-junction-free, 64-unit flat-aligned UDMF map generator."""

    def __init__(self, width: int, height: int, tile_size: int = 64):
        self.w = width
        self.h = height
        self.tile = tile_size
        self.grid: list[list[CellStyle | None]] = [[None] * width for _ in range(height)]
        self.things: list[ThingDef] = []
        # Guarantee origin is an exact multiple of 64 so Doom 64x64 flats align 1:1 with zero UV drift!
        self.ox = -((width // 2) * tile_size)
        self.oy = -((height // 2) * tile_size)

    def set_cell(self, tx: int, ty: int, style: CellStyle | None) -> None:
        if 0 <= tx < self.w and 0 <= ty < self.h:
            self.grid[ty][tx] = style

    def fill_rect(self, x0: int, y0: int, x1: int, y1: int, style: CellStyle | None) -> None:
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                self.grid[y][x] = style

    def tile_center_doom(self, tx: float, ty: float) -> tuple[float, float]:
        dx = self.ox + (tx + 0.5) * self.tile
        dy = self.oy + (self.h - 1 - ty + 0.5) * self.tile
        return dx, dy

    def add_thing_tile(
        self,
        tx: float,
        ty: float,
        ednum: int,
        angle: int = 90,
        z: float = 0.0,
        tid: int = 0,
        args: tuple[int, int, int, int, int] = (0, 0, 0, 0, 0),
    ) -> None:
        dx, dy = self.tile_center_doom(tx, ty)
        self.things.append(ThingDef(dx, dy, angle, ednum, z, tid, args))

    def _greedy_merge_sectors(self) -> tuple[list[list[int]], list[CellStyle]]:
        sec_grid = [[-1] * self.w for _ in range(self.h)]
        sectors: list[CellStyle] = []
        for y in range(self.h):
            for x in range(self.w):
                if sec_grid[y][x] != -1:
                    continue
                st = self.grid[y][x]
                if st is None or st.solid:
                    continue
                rw = 1
                while x + rw < self.w and sec_grid[y][x + rw] == -1 and self.grid[y][x + rw] == st:
                    rw += 1
                rh = 1
                while y + rh < self.h:
                    ok = True
                    for xx in range(x, x + rw):
                        if sec_grid[y + rh][xx] != -1 or self.grid[y + rh][xx] != st:
                            ok = False
                            break
                    if not ok:
                        break
                    rh += 1
                sid = len(sectors)
                sectors.append(st)
                for yy in range(y, y + rh):
                    row = sec_grid[yy]
                    for xx in range(x, x + rw):
                        row[xx] = sid
        return sec_grid, sectors

    def build_textmap(self) -> tuple[str, dict[str, int]]:
        sec_grid, sectors = self._greedy_merge_sectors()

        def get_sec(tx: int, ty: int) -> int:
            if 0 <= tx < self.w and 0 <= ty < self.h:
                return sec_grid[ty][tx]
            return -1

        def get_wall_tex(tx: int, ty: int, fallback: str) -> str:
            if 0 <= tx < self.w and 0 <= ty < self.h:
                st = self.grid[ty][tx]
                if st is not None:
                    return st.wall_tex
            return fallback

        def gx_to_doom(gx: int) -> int:
            return self.ox + gx * self.tile

        def gy_to_doom(gy: int) -> int:
            return self.oy + (self.h - gy) * self.tile

        edges: list[tuple[int, int, int, int, int, int, str]] = []

        for gy in range(self.h + 1):
            x = 0
            while x < self.w:
                s_n = get_sec(x, gy - 1)
                s_s = get_sec(x, gy)
                if s_n == s_s:
                    x += 1
                    continue
                wtex = get_wall_tex(x, gy - 1, sectors[s_s].wall_tex) if s_s >= 0 else get_wall_tex(x, gy, sectors[s_n].wall_tex)
                x2 = x + 1
                while x2 < self.w:
                    ns_n = get_sec(x2, gy - 1)
                    ns_s = get_sec(x2, gy)
                    if ns_n != s_n or ns_s != s_s:
                        break
                    nwtex = get_wall_tex(x2, gy - 1, sectors[s_s].wall_tex) if s_s >= 0 else get_wall_tex(x2, gy, sectors[s_n].wall_tex)
                    if nwtex != wtex:
                        break
                    x2 += 1
                if s_s >= 0:
                    edges.append((gx_to_doom(x), gy_to_doom(gy), gx_to_doom(x2), gy_to_doom(gy), s_s, s_n, wtex))
                else:
                    edges.append((gx_to_doom(x2), gy_to_doom(gy), gx_to_doom(x), gy_to_doom(gy), s_n, -1, wtex))
                x = x2

        for gx in range(self.w + 1):
            y = 0
            while y < self.h:
                s_w = get_sec(gx - 1, y)
                s_e = get_sec(gx, y)
                if s_w == s_e:
                    y += 1
                    continue
                wtex = get_wall_tex(gx, y, sectors[s_w].wall_tex) if s_w >= 0 else get_wall_tex(gx - 1, y, sectors[s_e].wall_tex)
                y2 = y + 1
                while y2 < self.h:
                    ns_w = get_sec(gx - 1, y2)
                    ns_e = get_sec(gx, y2)
                    if ns_w != s_w or ns_e != s_e:
                        break
                    nwtex = get_wall_tex(gx, y2, sectors[s_w].wall_tex) if s_w >= 0 else get_wall_tex(gx - 1, y2, sectors[s_e].wall_tex)
                    if nwtex != wtex:
                        break
                    y2 += 1
                if s_w >= 0:
                    edges.append((gx_to_doom(gx), gy_to_doom(y), gx_to_doom(gx), gy_to_doom(y2), s_w, s_e, wtex))
                else:
                    edges.append((gx_to_doom(gx), gy_to_doom(y2), gx_to_doom(gx), gy_to_doom(y), s_e, -1, wtex))
                y = y2

        vert_map: dict[tuple[int, int], int] = {}
        verts: list[tuple[int, int]] = []

        def get_vert(vx: int, vy: int) -> int:
            vid = vert_map.get((vx, vy))
            if vid is None:
                vid = len(verts)
                vert_map[(vx, vy)] = vid
                verts.append((vx, vy))
            return vid

        lines: list[str] = ['namespace = "zdoom";\n']

        for th in self.things:
            extras = ""
            if th.tid:
                extras += f"id={th.tid};"
            for idx, val in enumerate(th.args):
                if val:
                    extras += f"arg{idx}={val};"
            lines.append(
                f"thing{{x={th.x:.1f};y={th.y:.1f};height={th.z:.1f};angle={th.angle};type={th.ednum};"
                f"skill1=true;skill2=true;skill3=true;skill4=true;skill5=true;single=true;coop=true;dm=true;{extras}}}\n"
            )

        sidedef_lines: list[str] = []
        linedef_lines: list[str] = []
        for x1, y1, x2, y2, sf, sb, wtex in edges:
            v1 = get_vert(x1, y1)
            v2 = get_vert(x2, y2)
            sd_front = len(sidedef_lines)
            if sb == -1:
                sidedef_lines.append(f'sidedef{{sector={sf};texturemiddle="{wtex}";}}\n')
                linedef_lines.append(f"linedef{{v1={v1};v2={v2};sidefront={sd_front};blocking=true;}}\n")
            else:
                st_f = sectors[sf]
                st_b = sectors[sb]
                step_tex = st_b.wall_tex if st_b.floor_z > st_f.floor_z else st_f.wall_tex
                ceil_tex = st_b.wall_tex if st_b.ceil_z < st_f.ceil_z else st_f.wall_tex
                sd_back = sd_front + 1
                sidedef_lines.append(f'sidedef{{sector={sf};texturetop="{ceil_tex}";texturebottom="{step_tex}";}}\n')
                sidedef_lines.append(f'sidedef{{sector={sb};texturetop="{ceil_tex}";texturebottom="{step_tex}";}}\n')
                extra = ""
                if (st_f.floor_z <= -20) != (st_b.floor_z <= -20):
                    extra = "blockmonsters=true;"
                linedef_lines.append(
                    f"linedef{{v1={v1};v2={v2};sidefront={sd_front};sideback={sd_back};twosided=true;{extra}}}\n"
                )

        for vx, vy in verts:
            lines.append(f"vertex{{x={vx}.0;y={vy}.0;}}\n")
        lines.extend(linedef_lines)
        lines.extend(sidedef_lines)
        for st in sectors:
            lines.append(
                f'sector{{heightfloor={st.floor_z};heightceiling={st.ceil_z};'
                f'texturefloor="{st.floor_tex}";textureceiling="{st.ceil_tex}";lightlevel={st.light};}}\n'
            )

        return "".join(lines), {
            "vertices": len(verts),
            "linedefs": len(linedef_lines),
            "sidedefs": len(sidedef_lines),
            "sectors": len(sectors),
            "things": len(self.things),
        }


def write_udmf_wad(map_name: str, textmap: str, out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tm_bytes = textmap.encode("ascii")
    lumps = [
        (map_name.upper().encode("ascii")[:8], b""),
        (b"TEXTMAP", tm_bytes),
        (b"ENDMAP", b""),
    ]
    header_size = 12
    data_chunks = bytearray()
    directory = bytearray()
    offset = header_size
    for name, payload in lumps:
        directory.extend(struct.pack("<II8s", offset, len(payload), name.ljust(8, b"\x00")))
        data_chunks.extend(payload)
        offset += len(payload)
    header = struct.pack("<4sII", b"PWAD", len(lumps), header_size + len(data_chunks))
    out_path.write_bytes(header + data_chunks + directory)


# ----------------------------------------------------------------------
# MAP01 & MAP04: 1:1 ROM-Textured ALttP Light World & Dark World
# ----------------------------------------------------------------------


def classify_overworld_tile_1to1(
    rom: AlttpRom,
    m16: int,
    m16_tex: str,
    rgb_avg: tuple[int, int, int],
    wx: int,
    wy: int,
    dark_world: bool,
) -> tuple[CellStyle, str | None]:
    """Classify one ROM Map16 tile using its EXACT 64x64 ROM flat texture + authentic ALttP 3D height!
    Returns (CellStyle, optional_prop_type) where prop_type in (None, 'bush', 'statue').
    """
    attrs = rom.get_map16_attr(m16)
    a0 = attrs[0]
    r, g, b = rgb_avg

    has_bush = any(a in BUSH_ATTRS for a in attrs)
    is_deep_water = all(a == 0x08 for a in attrs) or (a0 == 0x08 and attrs[1] == 0x08)
    is_shallow_water = a0 == 0x09
    is_ledge = any(a in LEDGE_ATTRS for a in attrs)
    walk_count = sum(1 for a in attrs if a in WALKABLE_ATTRS)
    is_walkable = (not is_deep_water) and (walk_count >= 2 or has_bush)

    sky = "F_SKY1"
    light = 172 if dark_world else 220
    ceil_h = 448

    if is_deep_water:
        return (
            CellStyle(-24, ceil_h, "DWWATR1" if dark_world else "LWWATR1", sky, "DWCLIFF" if dark_world else "LWCLIFF", light - 16),
            None,
        )

    if is_shallow_water:
        return (
            CellStyle(-8, ceil_h, "DWWATR1" if dark_world else "LWWATR1", sky, "DWCLIFF" if dark_world else "LWCLIFF", light - 8),
            None,
        )

    if is_walkable:
        # Use the EXACT ROM Map16 flat on the ground!
        # For bushes, use clean grass floor under the 3D cuttable bush actor so no flat bush remains after cutting!
        ftex = ("DWGRASS" if dark_world else "LWGRASS") if has_bush else m16_tex
        return (CellStyle(0, ceil_h, ftex, sky, "DWCLIFF" if dark_world else "LWCLIFF", light), "bush" if has_bush else None)

    if not dark_world:
        # Hyrule Castle Pink Flower Hedges (reddish-pink tiles inside courtyard!) -> LOW waist-high hedges!
        if 108 <= wx <= 146 and 106 <= wy <= 136 and r > 145 and g < 115 and b > 75:
            return (CellStyle(32, ceil_h, m16_tex, sky, m16_tex, light), None)

        # Hyrule Castle Courtyard Golden Lantern Statues (bright orange-gold dots in courtyard!)
        if 110 <= wx <= 144 and 112 <= wy <= 134 and r > 175 and g > 120 and b < 75:
            return (CellStyle(0, ceil_h, "LWGRASS", sky, "LWCLIFF", light), "statue")

        # Wooden Fences (narrow brown fence borders around castle lawn & village) -> LOW 32u waist-high!
        # Detect fence tiles by attribute 0x27 / 0x01 with green grass mixed with warm brown wood!
        if a0 in (0x01, 0x02, 0x27) and not (102 <= wx <= 153 and 96 <= wy <= 141) and 95 <= r <= 155 and 95 <= g <= 150 and b < 85:
            return (CellStyle(32, ceil_h, m16_tex, sky, "LWFENCE", light), None)

        # Hyrule Castle Marble Walls & Towers -> Tall 136u marble walls topped with exact ROM battlements!
        if 102 <= wx <= 153 and 94 <= wy <= 142 and r > 145 and g > 140 and b > 110:
            return (CellStyle(136, ceil_h, m16_tex, sky, "LWCASTW", light), None)

        # Houses (Kakariko Village, Link's House, Sanctuary) -> 88u walls topped with exact ROM roofs!
        in_house_zone = (
            (24 <= wx <= 76 and 96 <= wy <= 170)      # Kakariko Village
            or (134 <= wx <= 145 and 168 <= wy <= 176)  # Link's House
            or (112 <= wx <= 124 and 64 <= wy <= 72)    # Sanctuary
        )
        if in_house_zone and (r > 110 or b > 105):
            return (CellStyle(88, ceil_h, m16_tex, sky, "LWHWALL", light), None)

        # Trees & Dense Forest Canopy (dark/rich green solid tiles!) -> 96u lush canopy topped with ROM canopy!
        if g > r + 12 and g > b + 12:
            return (CellStyle(96, ceil_h, m16_tex, sky, "LWTREE", light - 10), None)

        # Eastern Palace Sandstone Temple Walls (wx >= 192, wy 64..148)
        if wx >= 192 and 64 <= wy <= 148:
            return (CellStyle(96, ceil_h, m16_tex, sky, "EPWALL", light), None)

        # Ledges & Natural Cliffs -> 56u stepped earthen cliffs topped with exact ROM cliff edges!
        if is_ledge:
            return (CellStyle(48, ceil_h, m16_tex, sky, "LWCLIFF", light), None)
        return (CellStyle(64, ceil_h, m16_tex, sky, "LWCLIFF", light), None)
    else:
        # Dark World Pyramid of Power (terraced golden sandstone ziggurat!)
        if 102 <= wx <= 153 and 96 <= wy <= 146 and r > 115:
            # Stepped pyramid height: higher toward the north-center summit!
            dist = max(abs(wx - 127), abs(wy - 114))
            if dist <= 8:
                hz = 96
            elif dist <= 16:
                hz = 64
            else:
                hz = 40
            return (CellStyle(hz, ceil_h, m16_tex, sky, "DWPYRW", light), None)
        if g > r + 6 and g > b + 6:
            return (CellStyle(96, ceil_h, m16_tex, sky, "DWTREE", light - 10), None)
        return (CellStyle(64, ceil_h, m16_tex, sky, "DWCLIFF", light), None)


def build_overworld_map(
    rom: AlttpRom,
    m16_tex_map: dict[str, str],
    dark_world: bool,
    x_start: int,
    y_start: int,
    width: int,
    height: int,
) -> tuple[str, dict[str, int]]:
    grid_m16 = rom.get_full_overworld_map16(dark_world)
    builder = UdmfGridBuilder(width, height, tile_size=64)

    vram_cache: dict[int, list[list[int]]] = {}
    cgram_cache: dict[int, list[tuple[int, int, int]]] = {}
    rgb_cache: dict[tuple[int, int], tuple[int, int, int]] = {}

    bush_positions: list[tuple[int, int]] = []
    statue_positions: list[tuple[int, int]] = []

    for ly in range(height):
        wy = y_start + ly
        for lx in range(width):
            wx = x_start + lx
            area = (64 if dark_world else 0) + (wy // 32) * 8 + (wx // 32)
            pal_id = rom.get_byte(0x80FD1C + area)
            gfx_id = rom.get_byte(0x80FC9C + area)
            m16 = grid_m16[wy][wx]
            if area not in vram_cache:
                vram_cache[area] = rom.load_bg_vram_tiles(0x21 if dark_world else 0x20, gfx_id)
                cgram_cache[area] = rom.get_overworld_cgram(area)
            key = (area, m16)
            avg = rgb_cache.get(key)
            if avg is None:
                rgb = rom.render_map16_rgb(m16, vram_cache[area], cgram_cache[area])
                avg = (
                    sum(c[0] for c in rgb) // 256,
                    sum(c[1] for c in rgb) // 256,
                    sum(c[2] for c in rgb) // 256,
                )
                rgb_cache[key] = avg

            tex_key = f"{1 if dark_world else 0}:{pal_id}:{gfx_id}:{m16}"
            m16_tex = m16_tex_map.get(tex_key, "DWGRASS" if dark_world else "LWGRASS")
            style, prop = classify_overworld_tile_1to1(rom, m16, m16_tex, avg, wx, wy, dark_world)
            builder.set_cell(lx, ly, style)
            if prop == "bush":
                bush_positions.append((lx, ly))
            elif prop == "statue":
                statue_positions.append((lx, ly))

    def get_m16_tex(wx: int, wy: int) -> str:
        area = (64 if dark_world else 0) + (wy // 32) * 8 + (wx // 32)
        pal_id = rom.get_byte(0x80FD1C + area)
        gfx_id = rom.get_byte(0x80FC9C + area)
        m16 = grid_m16[wy][wx]
        if any(a in BUSH_ATTRS for a in rom.get_map16_attr(m16)):
            return "DWGRASS" if dark_world else "LWGRASS"   # bushes are actors, not floor paint
        return m16_tex_map.get(f"{1 if dark_world else 0}:{pal_id}:{gfx_id}:{m16}", "DWGRASS" if dark_world else "LWGRASS")

    def ensure_walkable(wx: int, wy: int, rad: int = 1, keep_rom_tex: bool = True) -> None:
        lx0, ly0 = wx - x_start, wy - y_start
        for dy in range(-rad, rad + 1):
            for dx in range(-rad, rad + 1):
                tx, ty = wx + dx, wy + dy
                lx, ly = lx0 + dx, ly0 + dy
                if 0 <= lx < width and 0 <= ly < height:
                    ftex = get_m16_tex(tx, ty) if keep_rom_tex else ("DWPATH" if dark_world else "LWPATH")
                    builder.set_cell(
                        lx, ly,
                        CellStyle(0, 448, ftex, "F_SKY1", "DWCLIFF" if dark_world else "LWCLIFF", 172 if dark_world else 220),
                    )

    def clear_oak_tree_footprint(wx: int, wy: int) -> None:
        """Replace a standalone 4x4 ROM oak tree's flat wall footprint with grass + our 3D AlttpTree actor!"""
        for dy in range(-1, 3):
            for dx in range(-1, 3):
                lx, ly = (wx + dx) - x_start, (wy + dy) - y_start
                if 0 <= lx < width and 0 <= ly < height:
                    builder.set_cell(lx, ly, CellStyle(0, 448, "LWGRASS", "F_SKY1", "LWCLIFF", 220))
        builder.add_thing_tile(wx + 0.5 - x_start, wy + 0.5 - y_start, ED_TREE)

    if not dark_world:
        # 1. Replace standalone iconic Hyrule Castle Courtyard Oak Trees with 3D ROM Oak Tree sprites!
        for tx, ty in [(118, 117), (136, 117), (105, 102), (149, 102), (148, 152)]:
            clear_oak_tree_footprint(tx, ty)

        # 2. Ensure REAL ALttP roads, bridges, and Hyrule Castle Front Gatehouse are 100% open & walkable!
        # Hyrule Castle Front Gatehouse portcullis (wx=126..129, wy=133..137) + bridge approaches
        for wy in range(132, 154):
            for wx in range(126, 129):
                builder.set_cell(
                    wx - x_start, wy - y_start,
                    CellStyle(0, 448, get_m16_tex(wx, wy), "F_SKY1", "LWCASTW", 220),
                )
        # Ensure Hyrule Castle South Bridge railings stay waist-high (32u) so you see the blue moat on both sides!
        for wy in range(138, 154):
            for wx in (124, 125, 129, 130):
                st = builder.grid[wy - y_start][wx - x_start]
                if st and st.floor_z > 32:
                    builder.set_cell(wx - x_start, wy - y_start, CellStyle(32, 448, st.floor_tex, "F_SKY1", "LWCASTW", 220))

        # Ensure Link's House Front Yard & Road West to Castle Bridge (wy=154..178) is clear!
        ensure_walkable(139, 177, rad=2, keep_rom_tex=True)
        # Road connecting Link's House (139,177) -> north-west to Hyrule Castle South Road (127,154)
        for wy in range(154, 177):
            lx = 139 - x_start
            # Follow the real ALttP curved dirt road from Link's House north to (140,157) then west to (127,154)
            if wy >= 157:
                for wx in (139, 140, 141):
                    st = builder.grid[wy - y_start][wx - x_start]
                    if st and st.floor_z > 0 and st.floor_z <= 64:
                        builder.set_cell(wx - x_start, wy - y_start, CellStyle(0, 448, st.floor_tex, "F_SKY1", "LWCLIFF", 220))
        for wx in range(127, 142):
            for wy in (154, 155, 156):
                st = builder.grid[wy - y_start][wx - x_start]
                if st and st.floor_z > 0 and st.floor_z <= 64:
                    builder.set_cell(wx - x_start, wy - y_start, CellStyle(0, 448, st.floor_tex, "F_SKY1", "LWCLIFF", 220))

        # East river wooden bridge toward Eastern Palace (wx=167..175, wy=118..122)
        for wx in range(165, 178):
            for wy in (119, 120, 121):
                builder.set_cell(
                    wx - x_start, wy - y_start,
                    CellStyle(0, 448, get_m16_tex(wx, wy), "F_SKY1", "LWFENCE", 220),
                )

        # 3. Spawn Link RIGHT OUTSIDE LINK'S HOUSE (wx=139, wy=178) facing South-West into his yard & road!
        builder.add_thing_tile(139 - x_start, 178 - y_start, ED_PLAYER1, angle=225)
        builder.add_thing_tile(136.5 - x_start, 178.5 - y_start, ED_CHEST_BOMBS, angle=45)
        builder.add_thing_tile(141.5 - x_start, 178 - y_start, ED_SIGN, angle=270)
        builder.add_thing_tile(139 - x_start, 155 - y_start, ED_SIGN, angle=270)

        # 4. Real ROM Warp Portals at the exact SNES Doorways!
        # Hyrule Castle Main Front Entrance (wx=127, wy=112) -> MAP02 (Real ROM Hyrule Castle!)
        ensure_walkable(127, 112, rad=1, keep_rom_tex=True)
        builder.add_thing_tile(127 - x_start, 112 - y_start, ED_PORTAL_CASTLE, angle=270)
        builder.add_thing_tile(125 - x_start, 113 - y_start, ED_TORCH_LIT)
        builder.add_thing_tile(129 - x_start, 113 - y_start, ED_TORCH_LIT)

        # Keep foliage on the interactive actor only. The raised tiles behind
        # the entrance depict masonry, not another hedge that can be lifted.
        ensure_walkable(140, 113, rad=1, keep_rom_tex=True)
        for x in (140, 141):
            builder.set_cell(x - x_start, 113 - y_start,
                             CellStyle(0, 448, "LWGRASS", "F_SKY1", "LWCASTW", 220))
            for y in (108, 109):
                builder.set_cell(x - x_start, y - y_start,
                                 CellStyle(96, 448, get_m16_tex(x, y), "F_SKY1", "LWCASTW", 220))
        builder.add_thing_tile(140 - x_start, 113 - y_start, ED_PORTAL_PASSAGE, angle=270)

        # Hub starts are selected by ChangeLevel's position argument. Return
        # from the passage on the east lawn, from the lobby on the front walk.
        for x, y, position, angle in [(134, 119, 1, 135), (127, 115, 2, 270), (118, 75, 3, 270)]:
            ensure_walkable(x, y)
            builder.add_thing_tile(x - x_start, y - y_start, ED_PLAYER1, angle, args=(position, 0, 0, 0, 0))
        for x in range(127, 135):
            ensure_walkable(x, 119, 0)
        for y in range(113, 120):
            ensure_walkable(127, y, 0)
        for y in range(114, 120):
            ensure_walkable(140, y, 0)
        for x in range(134, 141):
            ensure_walkable(x, 119, 0)

        # Eastern Palace Grand Entrance (wx=245, wy=99) -> MAP03 (Real ROM Eastern Palace!)
        ensure_walkable(245, 99, rad=2, keep_rom_tex=True)
        builder.add_thing_tile(245 - x_start, 99 - y_start, ED_PORTAL_EASTERN, angle=270)
        builder.add_thing_tile(243 - x_start, 100 - y_start, ED_TORCH_LIT)
        builder.add_thing_tile(247 - x_start, 100 - y_start, ED_TORCH_LIT)

        # Also place an Eastern Palace shortcut warp stone by the East River Bridge (wx=176, wy=120) so players can explore or jump right in!
        ensure_walkable(176, 120, rad=1, keep_rom_tex=True)
        builder.add_thing_tile(176 - x_start, 120 - y_start, ED_PORTAL_EASTERN, angle=180)

        # Dark World Portal at Hyrule Castle West Courtyard (wx=114, wy=125) -> MAP04!
        ensure_walkable(114, 125, rad=1, keep_rom_tex=True)
        builder.add_thing_tile(114 - x_start, 125 - y_start, ED_PORTAL_DARKWORLD, angle=0)

        # Courtyard golden statues
        for lx, ly in statue_positions:
            builder.add_thing_tile(lx, ly, ED_STATUE)

        # Spawn REAL ROM Overworld Enemies!
        sprite_map = {
            0x41: ED_BLUE_SOLDIER,
            0x42: ED_GREEN_SOLDIER,
            0x43: ED_RED_SOLDIER,
            0x44: ED_BLUE_SOLDIER,
            0x45: ED_RED_SOLDIER,
            0x46: ED_BLUE_SOLDIER,
            0x47: ED_GREEN_SOLDIER,
            0x48: ED_RED_SOLDIER,
            0x49: ED_RED_SOLDIER,
            0x08: ED_OCTOROK,
            0x0A: ED_OCTOROK,
            0x12: ED_MOBLIN,
            0xC9: ED_TEKTITE,
            0x6E: ED_ROPE,
            0x6F: ED_KEESE,
        }
        for sp in rom.get_overworld_sprites(stage=1, dark_world=False):
            ed = sprite_map.get(sp["sprite_id"])
            if not ed:
                continue
            lx, ly = sp["wx"] - x_start, sp["wy"] - y_start
            if 2 <= lx < width - 2 and 2 <= ly < height - 2:
                st = builder.grid[ly][lx]
                if st and st.floor_z == 0 and abs(sp["wx"] - 139) + abs(sp["wy"] - 177) > 8:
                    builder.add_thing_tile(lx, ly, ed, angle=270, tid=400)

        # The rainy opening has its own sprite list: guards closing the roads.
        for sp in rom.get_overworld_sprites(stage=0, dark_world=False):
            lx, ly = sp["wx"] - x_start, sp["wy"] - y_start
            if sp["sprite_id"] in (0x3F, 0x42, 0x4B) and 2 <= lx < width - 2 and 2 <= ly < height - 2:
                st = builder.grid[ly][lx]
                if st and st.floor_z == 0:
                    builder.add_thing_tile(lx, ly, ED_ROAD_GUARD, angle=270, tid=401)

        # Every bush in the ROM map can be cut.
        for idx, (lx, ly) in enumerate(bush_positions):
            if lx + x_start in (140, 141) and 113 <= ly + y_start <= 119:
                continue  # The entrance itself is the liftable bush.
            if len(builder.things) < 2400:
                if abs(lx - (139 - x_start)) + abs(ly - (177 - y_start)) > 3:
                    builder.add_thing_tile(lx, ly, ED_BUSH)

        # Keep hub starts and the walk to the main entrance clear.
        starts = [t for t in builder.things if t.ednum == ED_PLAYER1]
        builder.things = [
            t for t in builder.things
            if t.ednum == ED_PLAYER1 or all(max(abs(t.x-u.x), abs(t.y-u.y)) >= 64 for u in starts)
        ]
        # Run BFS connectivity audit from Link's House to Hyrule Castle Courtyard!
        start_cell = (139 - x_start, 178 - y_start)
        obstacles = {(round((t.x - builder.ox) / builder.tile - .5), round(height - (t.y - builder.oy) / builder.tile - .5))
                     for t in builder.things if t.ednum in (ED_BUSH, ED_TREE, ED_TORCH_LIT, ED_STATUE, ED_SIGN, ED_ROAD_GUARD)}
        q = deque([start_cell])
        vis = {start_cell}
        while q:
            cx, cy = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < width and 0 <= ny < height and (nx, ny) not in vis:
                    st = builder.grid[ny][nx]
                    if (nx, ny) not in obstacles and st and -16 <= st.floor_z <= 16:
                        vis.add((nx, ny))
                        q.append((nx, ny))
        for x, y in [(140, 113), (127, 112), (134, 119), (127, 115), (118, 75)]:
            if (x - x_start, y - y_start) not in vis:
                raise ValueError(f"Light World route blocked at {x},{y}")
    else:
        # MAP04: Dark World Pyramid of Power!
        # Build climbable stone stair ramp up the South face of the Pyramid of Power (wx=126..129, wy=116..134)!
        for wy in range(118, 134):
            hz = max(0, min(96, (133 - wy) * 8))
            for wx in (126, 127, 128):
                builder.set_cell(
                    wx - x_start, wy - y_start,
                    CellStyle(hz, 448, get_m16_tex(wx, wy), "F_SKY1", "DWPYRW", 176),
                )
        # Top Pyramid altar platform (wx=124..131, wy=114..119 at z=96)
        for wy in range(114, 119):
            for wx in range(124, 131):
                builder.set_cell(
                    wx - x_start, wy - y_start,
                    CellStyle(96, 448, get_m16_tex(wx, wy), "F_SKY1", "DWPYRW", 184),
                )
        # Spawn Link at the base of the Pyramid of Power looking North up the Pyramid steps!
        ensure_walkable(127, 136, rad=2, keep_rom_tex=True)
        builder.add_thing_tile(127 - x_start, 136 - y_start, ED_PLAYER1, angle=90)
        builder.add_thing_tile(127 - x_start, 138.5 - y_start, ED_PORTAL_OVERWORLD, angle=90)
        builder.add_thing_tile(125 - x_start, 134 - y_start, ED_TORCH_LIT)
        builder.add_thing_tile(129 - x_start, 134 - y_start, ED_TORCH_LIT)
        # Master Sword Chest waiting atop the Pyramid of Power!
        builder.add_thing_tile(127 - x_start, 115.5 - y_start, ED_CHEST_MASTERSWORD, angle=270, z=96.0)
        builder.add_thing_tile(125 - x_start, 115.5 - y_start, ED_TORCH_LIT, z=96.0)
        builder.add_thing_tile(129 - x_start, 115.5 - y_start, ED_TORCH_LIT, z=96.0)

        for lx, ly in bush_positions:
            if max(abs(lx + x_start - 127), abs(ly + y_start - 136)) > 3:
                builder.add_thing_tile(lx, ly, ED_BUSH)

        # Dark World 3D twisted trees around Pyramid base
        for tx, ty in [(116, 144), (138, 144), (112, 130), (142, 130)]:
            lx, ly = tx - x_start, ty - y_start
            if 0 <= lx < width and 0 <= ly < height:
                builder.add_thing_tile(lx, ly, ED_DARK_TREE)

        dw_sprite_map = {
            0x12: ED_MOBLIN,
            0x45: ED_MOBLIN,
            0x11: ED_BALLCHAIN_BOSS,
            0x08: ED_OCTOROK,
            0xC9: ED_TEKTITE,
            0x43: ED_RED_SOLDIER,
        }
        for sp in rom.get_overworld_sprites(stage=2, dark_world=True):
            ed = dw_sprite_map.get(sp["sprite_id"])
            if not ed:
                continue
            lx, ly = sp["wx"] - x_start, sp["wy"] - y_start
            if 2 <= lx < width - 2 and 2 <= ly < height - 2:
                st = builder.grid[ly][lx]
                if st and st.floor_z == 0 and abs(sp["wx"] - 127) + abs(sp["wy"] - 136) > 6:
                    builder.add_thing_tile(lx, ly, ed, angle=270)

    # Close the map edge just above the ground. Both sides have a sky ceiling, so
    # the engine draws open sky there instead of a full-height boundary wall.
    for ly in range(height):
        for lx in range(width):
            st = builder.grid[ly][lx]
            if st and (lx in (0, width - 1) or ly in (0, height - 1)):
                builder.set_cell(lx, ly, replace(st, ceil_z=st.floor_z + 1))

    return builder.build_textmap()


# ----------------------------------------------------------------------
# MAP02 & MAP03: Real ROM Multi-Room Dungeons via dungeon_decoder.py!
# ----------------------------------------------------------------------


DUNGEON_SPRITE_MAP = {
    0x15: ED_ANTIFAIRY,
    0x41: ED_BLUE_SOLDIER,
    0x42: ED_GREEN_SOLDIER,
    0x43: ED_RED_SOLDIER,
    0x44: ED_BLUE_SOLDIER,
    0x4B: ED_GREEN_SOLDIER,
    0x4E: ED_POPO,
    0x4F: ED_POPO,
    0x53: ED_ARMOS_BOSS,
    0x6A: ED_BALLCHAIN_BOSS,
    0x6D: ED_RAT,
    0x6E: ED_ROPE,
    0x6F: ED_KEESE,
    0x73: ED_NPC_UNCLE,         # Uncle or priest, depending on the room
    0x76: ED_NPC_ZELDA,
    0x83: ED_EYEGORE,
    0x84: ED_RED_EYEGORE,
    0xA7: ED_STALFOS,
    0x105: ED_STALFOS,          # overlord that drops Stalfos into the room
    0x118: ED_STALFOS,
}


def audit_story_route(b: UdmfGridBuilder, theme: str) -> None:
    """Check the directed stair landings and each locked stage before packaging."""
    def tiles(t):
        x = (t.x - b.ox) / b.tile - .5
        y = b.h - (t.y - b.oy) / b.tile - .5
        return {(int(x), int(y)), (int(x + .5), int(y))}

    def single(ed):
        matches = [t for t in b.things if t.ednum == ed]
        if len(matches) != 1:
            raise ValueError(f"{theme}: expected one actor {ed}, found {len(matches)}")
        return matches[0]

    starts = tiles(single(ED_PLAYER1))
    landings = {t.tid: tiles(t) for t in b.things if t.ednum == ED_STAIR_DEST}
    warps = {point: landings[t.args[0]] for t in b.things if t.ednum == ED_STAIR_WARP for point in tiles(t)}
    solid = {point for t in b.things if t.ednum in (ED_TORCH_LIT, ED_TORCH_UNLIT) for point in tiles(t)}
    locks = [t for t in b.things if t.ednum in (ED_LOCKED_DOOR, ED_CELL_DOOR)]
    if theme == "passage":
        stages = [single(ED_NPC_UNCLE), single(ED_PORTAL_COURTYARD)]
    else:
        guard, = [t for t in b.things if t.tid == 301]
        stages = [single(ED_CHEST_KEY), guard]
        if theme == "castle":
            stages.append(single(ED_BALLCHAIN_BOSS))
        stages.append(single(ED_NPC_ZELDA))
        if len(locks) != len(stages) - 1:
            raise ValueError(f"{theme}: key and door counts disagree")

    def reachable(origin, closed, avoid=()):
        blocked = solid.union(avoid, *(tiles(t) for t in closed))
        seen = set(origin)
        queue = deque(seen)
        while queue:
            x, y = queue.popleft()
            here = b.grid[y][x]
            if here is None or here.solid:
                raise ValueError(f"{theme}: invalid landing at {x},{y}")
            neighbors = warps.get((x, y), [(x-1,y), (x+1,y), (x,y-1), (x,y+1)])
            for u, v in neighbors:
                if not (0 <= u < b.w and 0 <= v < b.h) or (u, v) in seen or (u, v) in blocked:
                    continue
                step = b.grid[v][u]
                if step and not step.solid and abs(step.floor_z - here.floor_z) <= 24:
                    seen.add((u, v))
                    queue.append((u, v))
        return seen

    for i, goal in enumerate(stages):
        seen = reachable(starts, locks[i:])
        if not seen.intersection(tiles(goal)):
            raise ValueError(f"{theme}: unreachable stage {i} at {tiles(goal)}")
        if locks and any(seen.intersection(tiles(t)) for t in stages[i+1:]):
            raise ValueError(f"{theme}: a lock can be bypassed at stage {i}")
    if theme == "castle":
        # Block each wing in turn to require two independent approaches.
        for x in (31, 64):
            route = reachable(starts, locks, {(x, y) for y in range(32, 64)})
            if not route & tiles(stages[0]):
                raise ValueError("Both wings must lead to the north hall")
        back = reachable(tiles(stages[-1]), [])
        if not tiles(single(ED_MANTLE)) & back or not tiles(single(ED_CHEST_BOOMERANG)) & back:
            raise ValueError("Missing return route from Zelda to the throne or boomerang")
    if theme == "escape" and not tiles(single(ED_SANCTUARY_EXIT)) & seen:
        raise ValueError("Sanctuary exit is unreachable")


def prepare_story_rooms(rooms: dict[int, DecodedRoom]) -> None:
    """Repair gaps where the two SNES layers meet on a single Doom floor.
    Coordinates are local Map16 cells. Keep locks in two-tile throats.
    """
    def rect(rid, x, y, w, h, tile=CELL_FLOOR):
        for row in rooms[rid].grid[y:y+h]:
            row[x:x+w] = [tile] * w

    if 0x55 in rooms:
        rect(0x55, 7, 7, 17, 3)
        rect(0x55, 7, 12, 2, 7)
        rect(0x55, 7, 22, 2, 7)
        rect(0x55, 8, 21, 18, 2)
        rooms[0x55].torches = [(22, 6, True), (6, 20, True), (10, 27, True)]
    if 0x61 in rooms:
        # A single-height Doom pit has no fall recovery. Fence its edge.
        for room in rooms.values():
            for row in room.grid:
                for i, cell in enumerate(row):
                    if cell == CELL_PIT:
                        row[i] = CELL_WALL_LOW
        # Entrance, side aisles and the carpet to the throne staircase.
        rect(0x61, 14, 6, 4, 24, CELL_CARPET)
        rect(0x61, 2, 15, 28, 2, CELL_CARPET)
        rect(0x61, 12, 17, 8, 2)
        rect(0x61, 12, 24, 1, 1)
        rect(0x61, 19, 24, 1, 1)
        rect(0x61, 14, 17, 4, 2, CELL_CARPET)
        rooms[0x61].torches = [(12, 24, True), (19, 24, True), (10, 13, True), (21, 13, True)]
        rect(0x60, 22, 3, 4, 15)
        rect(0x62, 7, 2, 2, 16)
        rect(0x52, 7, 6, 2, 24)
        rect(0x01, 14, 7, 4, 4, CELL_CARPET)
        rect(0x51, 15, 2, 2, 17, CELL_CARPET)
        rect(0x51, 13, 18, 6, 4, CELL_CARPET)
        rooms[0x51].torches = [(12, 6, True), (19, 6, True), (13, 16, True), (18, 16, True)]
        # B1 runs south across the guard hall, west and back north.
        rect(0x72, 15, 12, 2, 9)
        rect(0x72, 12, 20, 5, 3, CELL_STAIR)
        rect(0x72, 5, 22, 2, 10)
        rect(0x82, 5, 0, 2, 25)
        rect(0x82, 0, 23, 6, 2)
        rect(0x81, 26, 23, 6, 2)
        rect(0x81, 7, 10, 20, 2)
        rect(0x71, 12, 23, 7, 2)
        rect(0x71, 7, 9, 2, 13)
        # B3 bars around the princess. Only the Big Key opens the center.
        rect(0x80, 18, 7, 9, 2, CELL_VOID)
        rect(0x80, 21, 7, 2, 2)
        rooms[0x80].torches = [(10, 12, True), (19, 10, True), (25, 12, True)]
    if 0x41 in rooms:
        rect(0x21, 15, 12, 2, 7)
        rect(0x02, 15, 10, 2, 10)
        rect(0x12, 15, 2, 2, 27, CELL_CARPET)
        rooms[0x12].torches = [(11, 7, True), (20, 7, True), (12, 19, True), (19, 19, True)]


def build_rom_dungeon_map(
    rom: AlttpRom,
    room_ids: list[int],
    theme: str,
    spawn_room: int,
    spawn_local: tuple[float, float],
    spawn_angle: int,
    stair_links: list[tuple[int, tuple[float, float], int, tuple[float, float]]],
    portals: list[tuple[int, tuple[float, float], int]],
    extra_things: list[tuple[int, tuple[float, float], int]] | None = None,
    layout: dict[int, tuple[int, int]] | None = None,
) -> tuple[str, dict[str, int]]:
    """Decode & stitch REAL ALttP ROM dungeon rooms onto a single seamless UDMF supergrid!"""
    decoded: dict[int, DecodedRoom] = {rid: decode_dungeon_room(rom, rid) for rid in room_ids}

    if layout is None:
        layout = {r: (r & 15, r >> 4) for r in room_ids}
    min_x = min(x for x, y in layout.values())
    min_y = min(y for x, y in layout.values())
    grid_w = (max(x for x, y in layout.values()) - min_x + 1) * 32
    grid_h = (max(y for x, y in layout.values()) - min_y + 1) * 32
    story = theme in ("castle", "passage", "escape")
    if story:
        prepare_story_rooms(decoded)

    b = UdmfGridBuilder(grid_w, grid_h, tile_size=64)

    if story:
        t_carpet, t_ceil = f"RF{spawn_room:03X}" if theme == "passage" else "HCCARPT", "DNGCEIL"
    else:
        t_carpet, t_ceil = f"RF{spawn_room:03X}", "DNGCEIL"

    t_wall, t_floor = f"RW{spawn_room:03X}", f"RF{spawn_room:03X}"
    solid_wall = CellStyle(0, 0, t_floor, t_ceil, t_wall, 160, solid=True)
    b.fill_rect(0, 0, grid_w, grid_h, solid_wall)

    def room_origin(rid: int) -> tuple[int, int]:
        x, y = layout[rid]
        return (x - min_x) * 32, (y - min_y) * 32

    # Place continuous halls next to one another and isolate different floors.
    for rid, dr in decoded.items():
        ox, oy = room_origin(rid)
        is_sewer = theme == "escape" and rid != 0x12
        # The ROM gives every room its own floor pattern, stone and palette.
        t_wall, t_wall2 = f"RW{rid:03X}", f"RL{rid:03X}"
        t_floor, t_floor2 = f"RF{rid:03X}", f"RG{rid:03X}"
        r_wall, r_floor = t_wall, t_floor
        r_light = 92 if dr.lights_out else (136 if is_sewer else 172)

        # Prune disconnected unused quadrants inside split-layout rooms (e.g. empty left half of 0x50/0x60)
        seeds: list[tuple[int, int]] = []
        if rid == spawn_room:
            seeds.append((int(spawn_local[0]), int(spawn_local[1])))
        for dd in dr.doors:
            seeds.append((dd.tx, dd.ty))
        for sp in dr.sprites:
            seeds.append((sp["x"], sp["y"]))
        for cx, cy, _, _ in dr.chests:
            seeds.append((cx, cy))
        for sr1, p1, sr2, p2 in stair_links:
            if sr1 == rid:
                seeds.append((int(p1[0]), int(p1[1])))
            if sr2 == rid:
                seeds.append((int(p2[0]), int(p2[1])))

        # Flood-fill walkable tiles from seeds so unused empty quadrants stay solid void
        reachable: set[tuple[int, int]] = set()
        q = deque()
        for sx, sy in seeds:
            sx = max(0, min(31, sx))
            sy = max(0, min(31, sy))
            if dr.grid[sy][sx] != CELL_VOID:
                reachable.add((sx, sy))
                q.append((sx, sy))
            else:
                # Find nearest non-void tile within 3 tiles of seed
                for rad in range(1, 4):
                    found = False
                    for dy in range(-rad, rad + 1):
                        for dx in range(-rad, rad + 1):
                            nx, ny = sx + dx, sy + dy
                            if 0 <= nx < 32 and 0 <= ny < 32 and dr.grid[ny][nx] != CELL_VOID:
                                reachable.add((nx, ny))
                                q.append((nx, ny))
                                found = True
                                break
                        if found:
                            break
                    if found:
                        break
        while q:
            cx, cy = q.popleft()
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < 32 and 0 <= ny < 32 and (nx, ny) not in reachable and dr.grid[ny][nx] != CELL_VOID:
                    reachable.add((nx, ny))
                    q.append((nx, ny))

        for y in range(32):
            for x in range(32):
                cell = dr.grid[y][x]
                if cell == CELL_VOID or (x, y) not in reachable:
                    b.set_cell(ox + x, oy + y, CellStyle(0, 0, r_floor, t_ceil, r_wall, r_light, solid=True))
                elif cell == CELL_FLOOR:
                    b.set_cell(ox + x, oy + y, CellStyle(0, 128, r_floor, t_ceil, r_wall, r_light))
                elif cell == CELL_FLOOR2:
                    b.set_cell(ox + x, oy + y, CellStyle(16, 128, t_floor2, t_ceil, t_wall2, r_light + 8))
                elif cell == CELL_CARPET:
                    b.set_cell(ox + x, oy + y, CellStyle(0, 128, t_carpet, t_ceil, r_wall, r_light + 12))
                elif cell == CELL_STAIR:
                    b.set_cell(ox + x, oy + y, CellStyle(16, 128, "HCSTAIR", t_ceil, t_wall2, r_light + 8))
                elif cell == CELL_WALL_LOW:
                    b.set_cell(ox + x, oy + y, CellStyle(36, 128, t_wall2, t_ceil, t_wall2, r_light))
                elif cell == CELL_PILLAR:
                    b.set_cell(ox + x, oy + y, CellStyle(0, 0, r_floor, t_ceil, t_wall2, r_light, solid=True))
                elif cell == CELL_PIT:
                    b.set_cell(ox + x, oy + y, CellStyle(-96, 128, "DNGCEIL", t_ceil, r_wall, max(64, r_light - 48)))
                elif cell == CELL_WATER:
                    b.set_cell(ox + x, oy + y, CellStyle(-20, 128, "LWWATR1", t_ceil, r_wall, r_light - 12))

        # Place ROM Doors (Locked Doors & Bombable Cracked Walls!)
        for dd in ([] if story else dr.doors):
            if dd.kind == "locked":
                b.add_thing_tile(ox + dd.tx + 0.5, oy + dd.ty + 0.5, ED_LOCKED_DOOR, angle=270 if dd.dir < 2 else 0)
            elif dd.kind == "bomb":
                b.add_thing_tile(ox + dd.tx + 0.5, oy + dd.ty + 0.5, ED_CRACKED_WALL, angle=270 if dd.dir < 2 else 0)

        # Place ROM Pots (deduplicated & on walkable cells)
        for px, py in dr.pots:
            if (px, py) in reachable and dr.grid[py][px] in (CELL_FLOOR, CELL_FLOOR2, CELL_CARPET):
                b.add_thing_tile(ox + px, oy + py, ED_POT)

        # Place ROM Torches (plus gentle corner torches if room has none and isn't lights_out)
        if dr.torches or story:
            for tx, ty, lit in dr.torches:
                if (tx, ty) in reachable and (not story or dr.grid[ty][tx] == CELL_FLOOR):
                    b.add_thing_tile(ox + tx, oy + ty, ED_TORCH_LIT if lit else ED_TORCH_UNLIT)
        else:
            # Place 2 atmospheric torches near room center so corridors look inviting
            for tx, ty in [(11, 11), (20, 20)]:
                if (tx, ty) in reachable and dr.grid[ty][tx] in (CELL_FLOOR, CELL_CARPET):
                    b.add_thing_tile(ox + tx, oy + ty, ED_TORCH_UNLIT if dr.lights_out else ED_TORCH_LIT)

        # Place ROM Chests!
        for cx, cy, item_id, is_big in dr.chests:
            cx = max(2, min(29, cx))
            cy = max(2, min(29, cy))
            if (cx, cy) in reachable:
                b.set_cell(ox + cx, oy + cy, CellStyle(0, 128, r_floor, t_ceil, r_wall, r_light + 12))
                ed = ED_CHEST_BOW if is_big else ED_CHEST_ROM
                if story:
                    ed = {0x55: ED_CHEST_LAMP, 0x80: ED_CHEST_LAMP, 0x71: ED_CHEST_BOOMERANG,
                          0x72: ED_CHEST_KEY, 0x32: ED_CHEST_KEY, 0x12: ED_CHEST_HEARTCONT}.get(rid, ed)
                b.add_thing_tile(ox + cx, oy + cy, ed, angle=270, args=(item_id if ed == ED_CHEST_ROM else 0, 0, 0, 0, 0))

        # Place REAL ROM Room Sprites (Guards, Zelda, Uncle, Stalfos, Keese, Ball-and-Chain Trooper, Armos Knights!)
        for sp in dr.sprites:
            ed = DUNGEON_SPRITE_MAP.get(sp["sprite_id"])
            if not ed:
                continue
            if story and rid == 0x12 and ed == ED_NPC_UNCLE:
                continue  # 0x73 here is the priest, not another uncle.
            sx, sy = sp["x"], sp["y"]
            if (sx, sy) in reachable and dr.grid[sy][sx] in (CELL_FLOOR, CELL_FLOOR2, CELL_CARPET):
                if rid == spawn_room and abs(sx - spawn_local[0]) + abs(sy - spawn_local[1]) < 4:
                    continue
                # Keep the key carriers tied to their ROM rooms.
                key_guard = (rid, sx, sy) in ((0x71, 26, 24), (0x21, 17, 9))
                b.add_thing_tile(ox + sx, oy + sy, ed, angle=270, tid=301 if (key_guard if story else sp.get("drop") == "key") else 0)

    # Connect inter-floor staircases seamlessly using paired AlttpStairWarp <-> AlttpStairDest!
    next_tid = 200
    for r1, (x1, y1), r2, (x2, y2) in stair_links:
        ox1, oy1 = room_origin(r1)
        ox2, oy2 = room_origin(r2)
        tid1 = next_tid
        tid2 = next_tid + 1
        next_tid += 2
        for rid, ox, oy, x, y, here, there in (
            (r1, ox1, oy1, x1, y1, tid1, tid2), (r2, ox2, oy2, x2, y2, tid2, tid1)
        ):
            # South-edge stairs must land north of the trigger, inside the room.
            dy = -1 if story and (y >= 26 or rid == 0x51) else 1
            for step in range(3 if story else 1):
                for tx in ({int(x), int(x + 0.5)} if story else {int(x)}):
                    b.set_cell(ox + tx, oy + int(y) + dy * step,
                               CellStyle(0, 128, "HCSTAIR", t_ceil, t_wall, 180))
            b.add_thing_tile(ox + x, oy + y, ED_STAIR_WARP, angle=270 if dy > 0 else 90, args=(there, 0, 0, 0, 0))
            offset = dy * 2 if story else 1.5
            b.add_thing_tile(ox + x, oy + y + offset, ED_STAIR_DEST, angle=270 if dy > 0 else 90, tid=here)

    # Add portals and place scripted locks and rewards.
    for prid, (px, py), ped in portals:
        ox, oy = room_origin(prid)
        b.set_cell(int(ox + px), int(oy + py), CellStyle(0, 128, t_floor, t_ceil, t_wall, 184))
        position = {ED_PORTAL_COURTYARD: 1, ED_PORTAL_OVERWORLD: 2, ED_SANCTUARY_EXIT: 3}.get(ped, 0) if story else 0
        b.add_thing_tile(ox + px, oy + py, ped, angle=90, args=(position, 0, 0, 0, 0))

    if extra_things:
        for crid, (cx, cy), ced in extra_things:
            ox, oy = room_origin(crid)
            b.set_cell(int(ox + cx), int(oy + cy), CellStyle(0, 128, t_floor, t_ceil, t_wall, 184))
            b.add_thing_tile(ox + cx, oy + cy, ced, angle=270)

    # Player spawn inside the authentic entrance room (guaranteed 3x3 open floor pad so player never clips a pillar!)
    sox, soy = room_origin(spawn_room)
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            b.set_cell(int(sox + spawn_local[0]) + dx, int(soy + spawn_local[1]) + dy, CellStyle(0, 128, t_carpet, t_ceil, t_wall, 184))
    b.add_thing_tile(sox + spawn_local[0], soy + spawn_local[1], ED_PLAYER1, angle=spawn_angle)

    if story:
        audit_story_route(b, theme)
    return b.build_textmap()


def build_all_maps(rom: AlttpRom, pk3_dir: Path) -> None:
    maps_dir = pk3_dir / "maps"
    maps_dir.mkdir(parents=True, exist_ok=True)

    manifest_path = pk3_dir.parent / "m16_tex_map.json"
    m16_tex_map = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}

    # The house uses the occupied southeast quadrant of room 0x104.
    house = UdmfGridBuilder(32, 32)
    room = decode_dungeon_room(rom, 0x104)
    for y in range(18, 32):
        for x in range(18, 30):
            if room.grid[y][x] != CELL_VOID:
                raised = room.grid[y][x] == CELL_PILLAR
                house.set_cell(x, y, CellStyle(32 if raised else 0, 128, "RF104", "DNGCEIL", "RW104", 174))
    house.add_thing_tile(22, 24, ED_PLAYER1, angle=335)
    house.add_thing_tile(*room.chests[0][:2], ED_CHEST_LAMP)
    house.add_thing_tile(23.5, 30, ED_PORTAL_OVERWORLD)
    write_udmf_wad("MAP05", house.build_textmap()[0], maps_dir / "MAP05.wad")

    def story_map(name, theme, layout, spawn, stairs, exits, props):
        tm, stats = build_rom_dungeon_map(
            rom, list(layout), theme, *spawn, stairs, exits, props, layout=layout,
        )
        write_udmf_wad(name, tm, maps_dir / f"{name}.wad")
        print(f"  {name} ({theme}) stats: {stats}")

    story_map("MAP06", "passage", {0x55: (0, 0)}, (0x55, (26, 8), 180), [],
              [(0x55, (7.5, 29), ED_PORTAL_COURTYARD)], [])

    # MAP01: 228x132 Real ROM Light World (Kakariko Village, Hyrule Castle, Link's House, Sanctuary, Eastern Palace!)
    print("[build_maps] Converting 1:1 ROM Light World Overworld -> MAP01.wad...")
    tm1, st1 = build_overworld_map(rom, m16_tex_map, dark_world=False, x_start=24, y_start=64, width=228, height=132)
    write_udmf_wad("MAP01", tm1, maps_dir / "MAP01.wad")
    print(f"  MAP01 stats: {st1}")

    # Door neighbours share edges. Stair neighbours occupy separate blocks,
    # so the prison cannot accidentally connect to the ground floor.
    story_map("MAP02", "castle", {
        0x50: (0, 0), 0x01: (1, 0), 0x52: (2, 0),
        0x60: (0, 1), 0x61: (1, 1), 0x62: (2, 1),
        0x51: (0, 3), 0x70: (2, 3), 0x80: (4, 3),
        0x71: (4, 0), 0x72: (5, 0), 0x81: (4, 1), 0x82: (5, 1),
    }, (0x61, (15.5, 26), 90), [
        (0x61, (15.5, 5), 0x51, (15.5, 19)),
        (0x01, (15.5, 5), 0x72, (15.5, 3)),
        (0x71, (9.5, 3), 0x70, (9.5, 2)),
        (0x70, (4.5, 2), 0x80, (4.5, 2)),
    ], [
        (0x61, (15.5, 30), ED_PORTAL_OVERWORLD),
        (0x51, (15.5, 2), ED_MANTLE),
    ], [
        (0x72, (15.5, 15), ED_LOCKED_DOOR),
        (0x71, (7.5, 16), ED_LOCKED_DOOR),
        (0x80, (21.5, 7), ED_CELL_DOOR),
    ])

    story_map("MAP07", "escape", {
        0x41: (0, 3), 0x42: (0, 1), 0x32: (3, 2), 0x22: (3, 1),
        0x21: (2, 1), 0x11: (2, 0), 0x02: (5, 0), 0x12: (5, 1),
    }, (0x41, (15.5, 27), 90), [
        (0x41, (26.5, 2), 0x42, (26.5, 2)),
        (0x42, (15.5, 5), 0x32, (15.5, 29)),
        (0x11, (23.5, 2), 0x02, (23.5, 3)),
    ], [(0x12, (15.5, 29), ED_SANCTUARY_EXIT)], [
        (0x32, (15.5, 2), ED_LOCKED_DOOR),
        (0x21, (23.5, 1), ED_LOCKED_DOOR),
    ])

    # MAP03: Real ROM Eastern Palace (13 stitched ROM rooms from Entrance 0xC9 to Armos Knights 0xC8!)
    print("[build_maps] Decoding & stitching real ROM Eastern Palace -> MAP03.wad...")
    tm3, st3 = build_rom_dungeon_map(
        rom=rom,
        room_ids=[0x89, 0x99, 0xA8, 0xA9, 0xAA, 0xB8, 0xB9, 0xBA, 0xC8, 0xC9, 0xD8, 0xD9, 0xDA],
        theme="eastern",
        spawn_room=0xC9,
        spawn_local=(15.5, 26.5),
        spawn_angle=90,
        stair_links=[
            # 1F North Hall (0x99) <-> 2F East Stairs (0xDA)
            (0x99, (15.5, 6.0), 0xDA, (15.5, 22.0)),
            # 2F West Hall (0xD8) <-> Armos Knights Boss Chamber (0xC8)
            (0xD8, (15.5, 6.0), 0xC8, (23.0, 26.0)),
        ],
        portals=[
            (0xC9, (15.5, 29.0), ED_PORTAL_OVERWORLD),
            (0xC8, (23.0, 18.0), ED_PORTAL_DARKWORLD),
        ],
        extra_things=[
            (0xBA, (20.0, 22.0), ED_CHEST_KEY),
            (0xC8, (23.0, 16.5), ED_CHEST_PENDANT),
        ],
    )
    write_udmf_wad("MAP03", tm3, maps_dir / "MAP03.wad")
    print(f"  MAP03 stats: {st3}")

    # MAP04: 128x128 Real ROM Dark World Overworld (Pyramid of Power!)
    print("[build_maps] Converting 1:1 ROM Dark World Overworld -> MAP04.wad...")
    tm4, st4 = build_overworld_map(rom, m16_tex_map, dark_world=True, x_start=64, y_start=72, width=128, height=128)
    write_udmf_wad("MAP04", tm4, maps_dir / "MAP04.wad")
    print(f"  MAP04 stats: {st4}")


if __name__ == "__main__":
    rom = AlttpRom()
    out = Path(__file__).resolve().parent.parent / "build" / "pk3"
    build_all_maps(rom, out)
