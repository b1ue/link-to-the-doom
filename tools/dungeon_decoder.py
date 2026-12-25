"""Real ALttP ROM Underworld/Dungeon Room Decoder (rooms 0..295 -> 32x32 16px-tile grids)."""

from __future__ import annotations

from dataclasses import dataclass, field

from tools.rom_reader import AlttpRom

# Cell types in decoded 32x32 room grid (each cell = 16x16 SNES px = 2x2 8px tiles)
CELL_VOID = 0       # Solid outer wall / ceiling mass
CELL_FLOOR = 1      # Walkable main dungeon floor
CELL_FLOOR2 = 2     # Secondary/elevated floor or platform
CELL_CARPET = 3     # Decorative carpet / runner
CELL_PIT = 4        # Chasm / pit
CELL_WATER = 5      # Dungeon water / sewer channel
CELL_WALL_LOW = 6   # Low inner wall / ledge / railing
CELL_STAIR = 7      # Walkable staircase
CELL_PILLAR = 8     # Solid interior pillar / column / statue / block


@dataclass
class RoomDoor:
    dir: int        # 0=N, 1=S, 2=W, 3=E
    pos: int        # 0..11
    door_type: int  # raw ROM door type byte
    tx: int         # 0..31 in 16px tile space
    ty: int         # 0..31 in 16px tile space
    kind: str       # "open", "locked", "bomb", "exit", "bigkey"


@dataclass
class DecodedRoom:
    room_id: int
    layout: int
    palette: int
    blockset: int
    lights_out: bool
    grid: list[list[int]] = field(default_factory=lambda: [[CELL_FLOOR] * 32 for _ in range(32)])
    doors: list[RoomDoor] = field(default_factory=list)
    pots: list[tuple[int, int]] = field(default_factory=list)
    chests: list[tuple[int, int, int, bool]] = field(default_factory=list)  # (tx, ty, item_id, big)
    torches: list[tuple[int, int, bool]] = field(default_factory=list)      # (tx, ty, lit)
    stairs: list[tuple[int, int]] = field(default_factory=list)
    sprites: list[dict] = field(default_factory=list)
    stair_dests: list[int] = field(default_factory=list)


def _decode_layer_objects(rom: AlttpRom, ptr: int) -> tuple[int, list[tuple[int, int, int, int, int, int]], list[dict]]:
    """Decode one room layer into (next_ptr, objects, doors).
    Each object: (subtype, idx, x8, y8, w, h) where x8, y8 are in 0..63 (8x8 tile coords).
    """
    objs: list[tuple[int, int, int, int, int, int]] = []
    doors: list[dict] = []
    while True:
        p0 = rom.get_byte(ptr)
        p1 = rom.get_byte(ptr + 1)
        a = p0 | (p1 << 8)
        if a == 0xFFFF:
            return ptr + 2, objs, doors
        if a == 0xFFF0:
            ptr += 2
            break
        p2 = rom.get_byte(ptr + 2)
        if (a & 0xFC) != 0xFC:
            dst = ((p1 >> 2) << 7) | ((p0 & 0xFC) >> 1)
            x8 = (dst >> 1) & 0x3F
            y8 = (dst >> 7) & 0x3F
            w = p0 & 3
            h = p1 & 3
            if p2 < 0xF8:
                objs.append((0, p2, x8, y8, w, h))
            else:
                idx1 = ((p2 & 7) << 4) | (h << 2) | w
                objs.append((1, idx1, x8, y8, 0, 0))
        else:
            x8 = ((p0 << 4) | (p1 >> 4)) & 0x3F
            y8 = ((p1 << 2) | (p2 >> 6)) & 0x3F
            objs.append((2, p2 & 0x3F, x8, y8, 0, 0))
        ptr += 3

    while True:
        p0 = rom.get_byte(ptr)
        p1 = rom.get_byte(ptr + 1)
        a = p0 | (p1 << 8)
        if a == 0xFFFF:
            return ptr + 2, objs, doors
        doors.append({"type": p1, "pos": p0 >> 4, "dir": a & 3})
        ptr += 2


def _door_kind(dtype: int) -> str:
    if dtype in (0x1C, 0x1E, 0x26, 0x28, 0x2A, 0x2C):
        return "locked"
    if dtype in (0x2E, 0x30, 0x32):
        return "bomb"
    if dtype in (0x0A, 0x0C, 0x46, 0x48):
        return "exit"
    if dtype in (0x20, 0x22):
        return "bigkey"
    return "open"


def _apply_default_layout(grid: list[list[int]], layout: int) -> None:
    """Apply ALttP's 8 canonical room wall layouts (32x32 16px-tile space).
    Every ALttP room has a 2-tile-thick outer wall border (rows 0..1, 30..31; cols 0..1, 30..31),
    plus optional quadrant divider walls (rows 14..17 or cols 14..17).
    """
    # Outer perimeter walls (2 tiles thick = 32 SNES px = matches default room borders!)
    for y in range(32):
        for x in range(32):
            if x < 2 or x >= 30 or y < 2 or y >= 30:
                grid[y][x] = CELL_VOID

    # Layout quadrant walls (matching Default0..Default7 directly from ROM!)
    # 0: 4 quadrants (both vertical center wall & horizontal center wall)
    # 1: Left/Right split (vertical center wall full height)
    # 2: Left split horizontally + vertical center wall
    # 3: Right split horizontally + vertical center wall
    # 4: Top/Bottom split (horizontal center wall full width)
    # 5: Top split vertically + horizontal center wall
    # 6: Bottom split vertically + horizontal center wall
    # 7: Full open 32x32 hall!
    def fill_wall(x0: int, y0: int, x1: int, y1: int) -> None:
        for yy in range(max(0, y0), min(32, y1)):
            for xx in range(max(0, x0), min(32, x1)):
                grid[yy][xx] = CELL_VOID

    if layout in (0, 1, 2, 3):
        fill_wall(14, 0, 18, 32)
    if layout in (0, 4, 5, 6):
        fill_wall(0, 14, 32, 18)
    if layout == 2:
        fill_wall(0, 14, 18, 18)
    elif layout == 3:
        fill_wall(14, 14, 32, 18)
    elif layout == 5:
        fill_wall(14, 0, 18, 18)
    elif layout == 6:
        fill_wall(14, 14, 18, 32)


def _paint(grid: list[list[int]], x0: int, y0: int, w: int, h: int, val: int) -> None:
    for y in range(max(0, y0), min(32, y0 + h)):
        for x in range(max(0, x0), min(32, x0 + w)):
            grid[y][x] = val


def _apply_object(room: DecodedRoom, subtype: int, idx: int, x8: int, y8: int, w: int, h: int, is_layer2: bool) -> None:
    """Interpret one ALttP room object from Layer 1/2/3 onto the 32x32 room grid."""
    tx, ty = x8 // 2, y8 // 2
    sz = (w << 2) | h  # 0..15 length indicator used by horizontal/vertical walls
    gw = (w + 1) * 2
    gh = (h + 1) * 2

    if subtype == 0:
        # Type 0 objects (0x00..0xF7)
        if idx == 0x00:
            # Ceiling horizontal bar
            _paint(room.grid, tx, ty, max(2, sz + 2), 2, CELL_VOID)
        elif idx in (0x01, 0x02):
            # [N]/[S] Wall Horz [L-R]
            _paint(room.grid, tx, ty, max(2, (sz + 1) * 1 + 1), 2, CELL_VOID)
        elif idx in (0x03, 0x04, 0x07, 0x08, 0x0B, 0x0C):
            # Low horizontal inner walls / ledges
            _paint(room.grid, tx, ty, max(2, sz + 2), 1, CELL_WALL_LOW)
        elif idx in (0x0D, 0x0E, 0x0F, 0x10, 0x11, 0x12, 0x13, 0x14):
            # Diagonal walls (stepped corners)
            span = max(2, (w + 1) * 2)
            for d in range(span):
                dx = d if idx in (0x0E, 0x10, 0x12, 0x14) else -d
                _paint(room.grid, tx + dx, ty + d, 2, 2, CELL_VOID)
        elif idx in (0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x29, 0x2A, 0x2B):
            # Thin horizontal rails / trim / wall ledges
            _paint(room.grid, tx, ty, max(2, sz + 2), 1, CELL_WALL_LOW)
        elif idx in (0x33, 0x34, 0x35, 0x36, 0x37, 0x38, 0x39, 0x3E, 0x3F, 0x40, 0x41, 0x42, 0x43, 0x44, 0x45, 0x46, 0x47, 0x48, 0x49, 0x4A, 0x4B, 0x4C, 0x4D, 0x4E, 0x4F):
            # Wall columns, blocks, statues, shelves
            if idx in (0x34, 0x4D, 0x4E, 0x4F):
                _paint(room.grid, tx, ty, max(1, w + 1), 1, CELL_PILLAR)
        elif idx in (0x60, 0x61, 0x62):
            # [W]/[E] Wall Vert [U-D]
            _paint(room.grid, tx, ty, 2, max(2, (sz + 1) * 1 + 1), CELL_VOID)
        elif idx in (0x63, 0x64, 0x67, 0x68, 0x69, 0x6A, 0x6B, 0x6C):
            # Low vertical walls / rails
            _paint(room.grid, tx, ty, 1, max(2, sz + 2), CELL_WALL_LOW)
        elif idx in (0x70, 0x71, 0x72, 0x73, 0x74, 0x75):
            # Vertical pillars / pegs / blocks
            _paint(room.grid, tx, ty, 1, max(1, h + 1), CELL_PILLAR)
        elif idx in (0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7, 0xA8, 0xA9, 0xAA, 0xAB, 0xAC):
            # Pits (4-way pit regions!)
            _paint(room.grid, tx, ty, gw, gh, CELL_PIT)
        elif idx in (0xC0, 0xC1, 0xC2):
            # C0/C1 = Ceiling Large [4-way] (solid architectural mass!), C2 = Pit/void
            _paint(room.grid, tx, ty, gw, gh, CELL_VOID if idx != 0xC2 else CELL_PIT)
        elif idx in (0xC3, 0xC4):
            # Decorative red/royal carpets!
            _paint(room.grid, tx, ty, gw, gh, CELL_CARPET)
        elif idx in (0xC5, 0xC6, 0xC7, 0xD0, 0xD1, 0xD2, 0xD9, 0xDA, 0xDB, 0xDC):
            # Floor2 / elevated/tiled floors!
            _paint(room.grid, tx, ty, gw, gh, CELL_FLOOR2 if is_layer2 else CELL_FLOOR)
        elif idx in (0xC8, 0xC9, 0xCA, 0xD8):
            # Water pools / sewer channels!
            _paint(room.grid, tx, ty, gw, gh, CELL_WATER)
        elif idx in (0xDD, 0xDE, 0xDF):
            # Table / rock / decorative block
            _paint(room.grid, tx, ty, max(1, w + 1), max(1, h + 1), CELL_PILLAR)
    elif subtype == 1:
        # Type 1 objects (0xF80..0xFFF): chests, pots, stairs, switches, single props!
        full_id = 0xF80 + idx
        if full_id in (0xF99, 0xF9A):
            # Chest / Big Chest (link with room chest list later)
            room.chests.append((tx, ty, 0, full_id == 0xF9A))
        elif full_id in (0xFAF, 0xFB0, 0xFBB):
            room.pots.append((tx, ty))
        elif full_id in (0xF90, 0xF91, 0xF92, 0xF93, 0xF94, 0xF95, 0xF96, 0xF97, 0xFA0, 0xFA1):
            _paint(room.grid, tx, ty, 2, 2, CELL_STAIR)
            room.stairs.append((tx, ty))
        elif full_id in (0xF80, 0xF81, 0xF82, 0xF83, 0xF84, 0xF85, 0xF86, 0xF87, 0xF88, 0xF89, 0xF8A, 0xF8B, 0xF8C, 0xF8D, 0xF8E, 0xF8F):
            _paint(room.grid, tx, ty, 2, 2, CELL_PILLAR)
        elif full_id in (0xF9C, 0xF9D, 0xF9E, 0xF9F):
            room.torches.append((tx, ty, True))
    elif subtype == 2:
        # Type 2 objects (0x100..0x13F): corners, stairs, statues, furniture!
        full_id = 0x100 + idx
        if 0x100 <= full_id <= 0x107:
            # High outer/inner wall corners (2x2)
            _paint(room.grid, tx, ty, 2, 2, CELL_VOID)
        elif 0x108 <= full_id <= 0x117:
            # Low corners & S-bends
            _paint(room.grid, tx, ty, 1, 1, CELL_WALL_LOW)
        elif full_id in (0x11C, 0x11D, 0x11E, 0x11F, 0x120, 0x121, 0x122, 0x123, 0x124, 0x125, 0x128, 0x129):
            # Statues, Bed, Table, Decoration
            _paint(room.grid, tx, ty, 2, 2, CELL_PILLAR)
        elif 0x12D <= full_id <= 0x13F:
            # Inter-room / in-room staircases!
            _paint(room.grid, tx, ty, 2, 2, CELL_STAIR)
            room.stairs.append((tx, ty))


def _apply_door(rom: AlttpRom, room: DecodedRoom, door_dict: dict) -> None:
    """Carve an authentic doorway opening in the 32x32 room grid and record the RoomDoor."""
    d = door_dict["dir"]
    pos = door_dict["pos"] % 12
    dtype = door_dict["type"]
    # Four sets of 12 little-endian door positions, in north/south/west/east order.
    dsto = rom.get_word(0x00997E + 2 * (12 * d + pos)) // 2
    x8 = dsto & 0x3F
    y8 = (dsto >> 6) & 0x3F
    tx = min(30, max(1, x8 // 2))
    ty = min(30, max(1, y8 // 2))
    kind = _door_kind(dtype)

    # Carve clean 2-tile wide walkable corridor straight through wall border!
    if d == 0:  # North door
        # Carve north from door position through wall (rows ty-3 .. ty+2)
        for yy in range(max(0, ty - 3), min(32, ty + 3)):
            for xx in range(max(0, tx), min(32, tx + 2)):
                room.grid[yy][xx] = CELL_FLOOR
    elif d == 1:  # South door
        for yy in range(max(0, ty - 1), min(32, ty + 5)):
            for xx in range(max(0, tx), min(32, tx + 2)):
                room.grid[yy][xx] = CELL_FLOOR
    elif d == 2:  # West door
        for yy in range(max(0, ty), min(32, ty + 2)):
            for xx in range(max(0, tx - 3), min(32, tx + 3)):
                room.grid[yy][xx] = CELL_FLOOR
    else:  # East door
        for yy in range(max(0, ty), min(32, ty + 2)):
            for xx in range(max(0, tx - 1), min(32, tx + 5)):
                room.grid[yy][xx] = CELL_FLOOR

    room.doors.append(RoomDoor(dir=d, pos=pos, door_type=dtype, tx=tx, ty=ty, kind=kind))


def decode_dungeon_room(rom: AlttpRom, room_id: int) -> DecodedRoom:
    """Decode one real ALttP underworld room directly from the ROM."""
    summary = rom.get_dungeon_room_summary(room_id)
    p = 0x1F8000 + room_id * 3
    addr = rom.get_byte(p) | (rom.get_byte(p + 1) << 8) | (rom.get_byte(p + 2) << 16)
    hp = 0x40000 | rom.get_word(0x4F502 + room_id * 2)
    if hp == 0x4FFEF:
        hp = 0x82EDC5

    stair_dests = [rom.get_byte(hp + 10 + i) for i in range(4)]

    room = DecodedRoom(
        room_id=room_id,
        layout=summary["layout"],
        palette=summary["palette"],
        blockset=summary["blockset"],
        lights_out=summary["lights_out"],
        sprites=summary["sprites"],
        stair_dests=stair_dests,
    )

    _apply_default_layout(room.grid, room.layout)

    p1, o1, d1 = _decode_layer_objects(rom, addr + 2)
    p2, o2, d2 = _decode_layer_objects(rom, p1)
    _, o3, d3 = _decode_layer_objects(rom, p2)

    for obj in o1:
        _apply_object(room, *obj, is_layer2=False)
    for obj in o2:
        _apply_object(room, *obj, is_layer2=True)
    for obj in o3:
        _apply_object(room, *obj, is_layer2=False)

    # Read ROM torch placements for this room (kTorchDataInit at 0x84F36A)
    tptr = 0x84F36A
    end_ptr = 0x84F36A + 144 * 2
    while tptr < end_ptr:
        rid = rom.get_word(tptr)
        tptr += 2
        if rid == room_id:
            while tptr < end_ptr:
                val = rom.get_word(tptr)
                tptr += 2
                if val == 0xFFFF:
                    break
                offs = (val & 0x1FFF) // 2
                room.torches.append(((offs & 0x3F) // 2, ((offs >> 6) & 0x3F) // 2, not room.lights_out))
            break
        else:
            while tptr < end_ptr:
                val = rom.get_word(tptr)
                tptr += 2
                if val == 0xFFFF:
                    break

    # Apply all ROM doors (Layer 1, 2, 3)
    for dd in d1 + d2 + d3:
        _apply_door(rom, room, dd)

    # Match chest object coordinates with ROM chest contents
    rom_chests = summary["chests"]
    matched: list[tuple[int, int, int, bool]] = []
    for idx, (cx, cy, _, big) in enumerate(room.chests):
        item_id = rom_chests[idx]["item_id"] if idx < len(rom_chests) else 0x24
        is_big = rom_chests[idx]["big"] if idx < len(rom_chests) else big
        matched.append((cx, cy, item_id, is_big))
    # If ROM declares chests without F99 objects, place them cleanly in room center
    for idx in range(len(matched), len(rom_chests)):
        matched.append((15, 15, rom_chests[idx]["item_id"], rom_chests[idx]["big"]))
    room.chests = matched

    return room


if __name__ == "__main__":
    from pathlib import Path
    from PIL import Image

    previews = Path(__file__).resolve().parents[1] / "build" / "previews"
    previews.mkdir(parents=True, exist_ok=True)

    rom = AlttpRom()
    colors = {
        CELL_VOID: (20, 20, 28),
        CELL_FLOOR: (168, 152, 120),
        CELL_FLOOR2: (192, 176, 136),
        CELL_CARPET: (176, 48, 48),
        CELL_PIT: (12, 8, 24),
        CELL_WATER: (40, 104, 208),
        CELL_WALL_LOW: (120, 104, 88),
        CELL_STAIR: (232, 200, 72),
        CELL_PILLAR: (96, 84, 72),
    }

    def render_supergrid(name: str, rooms: list[int], out_png: Path) -> None:
        xs = [r & 15 for r in rooms]
        ys = [r >> 4 for r in rooms]
        min_x, max_x = min(xs), max(xs)
        min_y, max_y = min(ys), max(ys)
        w = (max_x - min_x + 1) * 32
        h = (max_y - min_y + 1) * 32
        img = Image.new("RGB", (w, h), (10, 10, 14))
        px = img.load()
        for r in rooms:
            dr = decode_dungeon_room(rom, r)
            ox = ((r & 15) - min_x) * 32
            oy = ((r >> 4) - min_y) * 32
            for y in range(32):
                for x in range(32):
                    px[ox + x, oy + y] = colors[dr.grid[y][x]]
            for cx, cy, _, _ in dr.chests:
                if 0 <= cx < 32 and 0 <= cy < 32:
                    px[ox + cx, oy + cy] = (255, 220, 0)
            for dd in dr.doors:
                px[ox + dd.tx, oy + dd.ty] = (0, 255, 120) if dd.kind == "open" else (255, 80, 0)
        img.resize((w * 4, h * 4), Image.Resampling.NEAREST).save(out_png)
        print(f"Rendered {name}: {w}x{h} tiles -> {out_png}")

    render_supergrid(
        "Hyrule Castle",
        [0x50, 0x51, 0x52, 0x60, 0x61, 0x62, 0x71, 0x72, 0x80, 0x81, 0x82],
        previews / "decoded_castle.png",
    )
    render_supergrid(
        "Eastern Palace",
        [0x89, 0x99, 0xA8, 0xA9, 0xAA, 0xB8, 0xB9, 0xBA, 0xC8, 0xC9, 0xD8, 0xD9, 0xDA],
        previews / "decoded_eastern.png",
    )
