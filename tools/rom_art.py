"""ALttP art assembled from ROM tiles, ROM palettes and ROM tile tables.

Characters in ALttP are drawn from several hardware sprites, normally a 16x16
head overlapping a 16x16 body. Each entry below lists those pieces as
(first tile, x, y, width in tiles, height in tiles, horizontal flip) in draw
order, so later pieces cover earlier ones.
"""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from tools.rom_reader import AlttpRom, snes_color_to_rgb

ROOM_TILE_DATA = 0x809B52       # dungeon object tile words
ROOM_OBJ_SUBTYPE0 = 0x818000    # tile data offsets, objects 0x00..0xF7
DOOR_TILES_NORTH = 0x80CD9E     # tile data offsets, north doors by type / 2
DUNGEON_PALETTE_INFO = 0x8ED460  # [bg * 2, sp0, sp5, sp6] per room palette
HUD_TILEMAP = 0x8DFE77
CHEST_CLOSED, CHEST_OPEN = 0x149C, 0x14A4

Piece = tuple[int, int, int, int, int, bool]


class RomArt:
    def __init__(self, rom: AlttpRom):
        self.rom = rom

        def colors(ea: int, n: int) -> list[tuple[int, int, int]]:
            return [snes_color_to_rgb(w) for w in rom.get_words(ea, n)]

        main, aux1, aux3 = colors(0x9BD218, 120), colors(0x9BD4E0, 168), colors(0x9BD39E, 84)
        sword, shield = colors(0x9BD630, 12), colors(0x9BD648, 12)
        self.link = [None] + colors(0x9BD308, 15)
        # Object palettes 1-4 are fixed per world. 0, 5 and 6 depend on the area.
        self.sp = {i + 1: [None] + main[i * 15:i * 15 + 15] for i in range(4)}
        self.aux1 = lambda i: [None] + aux1[i * 7:i * 7 + 7]
        self.aux3 = lambda i: [None] + aux3[i * 7:i * 7 + 7]
        self.gear = lambda sw, sh: [None] * 9 + sword[sw * 3:sw * 3 + 3] + shield[sh * 4:sh * 4 + 4]
        self.hud = colors(0x9BD660, 64)

    # --- Object (sprite) graphics ---

    def compose(self, sheet: int, pal: list, pieces: list[Piece]) -> Image.Image:
        """Draw pieces and crop the result to its visible pixels."""
        tiles = self.rom.decode_sprite_sheet_3bpp(sheet)
        im = Image.new("RGBA", (96, 96))
        for tile, px, py, w, h, flip in pieces:
            part = Image.new("RGBA", (w * 8, h * 8))
            for ty in range(h):
                for tx in range(w):
                    for i, v in enumerate(tiles[tile + ty * 16 + tx]):
                        if v & 7:
                            part.putpixel((tx * 8 + i % 8, ty * 8 + i // 8), pal[v] + (255,))
            if flip:
                part = part.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            im.alpha_composite(part, (32 + px, 32 + py))
        return im.crop(im.getbbox())

    # --- Dungeon background graphics ---

    def room_tiles(self, offset: int, w: int, h: int, blockset: int, palette: int,
                   row_major: bool = False) -> Image.Image:
        """Draw w x h tiles of dungeon object data. Most objects are stored by column."""
        rom = self.rom
        vram = rom.load_bg_vram_tiles(blockset, blockset)
        cgram = rom.get_dungeon_cgram(rom.get_byte(DUNGEON_PALETTE_INFO + palette * 4) // 2)
        im = Image.new("RGBA", (w * 8, h * 8))
        for i, word in enumerate(rom.get_words(ROOM_TILE_DATA + offset, w * h)):
            tx, ty = (i % w, i // w) if row_major else (i // h, i % h)
            row = (word >> 10) & 7
            for k, v in enumerate(vram[word & 0x1FF]):
                x, y = k % 8, k // 8
                if word & 0x4000:
                    x = 7 - x
                if word & 0x8000:
                    y = 7 - y
                if v:
                    im.putpixel((tx * 8 + x, ty * 8 + y), cgram[row * 16 + v] + (255,))
        return im

    # --- HUD (2bpp) graphics ---

    def hud_words(self, words: list[int], w: int) -> Image.Image:
        """Draw HUD tilemap words, w tiles per row. Tile 0x7F is blank."""
        im = Image.new("RGBA", (w * 8, -(-len(words) // w) * 8))
        for n, word in enumerate(words):
            tile, row = word & 0x1FF, (word >> 10) & 7
            if tile == 0x7F:
                continue
            _, _, raw = self.rom.decode_2bpp_sheet((106, 107, 105, 105)[tile >> 7])
            tile &= 0x7F
            base = tile // 16 * 8 * 128 + tile % 16 * 8
            for k in range(64):
                v = raw[base + k // 8 * 128 + k % 8]
                x = 7 - k % 8 if word & 0x4000 else k % 8
                y = 7 - k // 8 if word & 0x8000 else k // 8
                if v:
                    im.putpixel((n % w * 8 + x, n // w * 8 + y), self.hud[row * 4 + v] + (255,))
        return im


def _p(tile: int, x: int = 0, y: int = 0, w: int = 2, h: int = 2, flip: bool = False) -> Piece:
    return (tile, x, y, w, h, flip)


def _zoom(im: Image.Image, k: int) -> Image.Image:
    return im.resize((im.width * k, im.height * k), Image.Resampling.NEAREST)


def extract_actor_sprites(art: RomArt, save) -> None:
    """Characters. `save(image, lump, scale)` writes a sprite standing on the floor.

    People are stored at 5x and displayed at half size (Scale 0.5 in ZScript),
    which gives 2.5 map units per SNES pixel without uneven pixels.
    """
    sp, aux1 = art.sp, art.aux1
    castle_a, castle_b = aux1(3), aux1(1)     # castle object palettes 5 and 6
    east_a, east_b = aux1(6), aux1(7)

    def turnaround(name: str, frame: str, front, side, back, scale: int = 5) -> None:
        # Side art faces left. The engine mirrors it for the opposite rotations.
        for rot, im in (("1", front), (f"2{frame}8", front), (f"3{frame}7", side),
                        (f"4{frame}6", side), ("5", back)):
            save(im, f"{name}{frame}{rot}", scale)

    # Soldiers share one sheet and differ by palette and weapon.
    def soldier(name: str, pal: list, spear: bool) -> None:
        sheet = 73
        weapon = art.compose(23, sp[4], [_p(16, 0, 0, 1, 1)]) if spear else \
            art.compose(sheet, sp[4], [_p(46, 0, 0, 1, 2)])
        if spear:
            shaft = Image.new("RGBA", (weapon.width, weapon.height + 14))
            shaft.paste((200, 96, 40, 255), (weapon.width // 2 - 1, weapon.height, weapon.width // 2 + 1, shaft.height))
            shaft.alpha_composite(weapon)
            weapon = shaft

        def armed(body: Image.Image, x: int, y: int, behind: bool = False) -> Image.Image:
            im = Image.new("RGBA", (body.width + 16, body.height + 10))
            at = ((im.width - body.width) // 2, 10)
            if behind:
                im.alpha_composite(weapon, (at[0] + x, at[1] + y))
            im.alpha_composite(body, at)
            if not behind:
                im.alpha_composite(weapon, (at[0] + x, at[1] + y))
            box = im.getbbox()
            return im.crop((0, box[1], im.width, box[3]))   # keep the body centred

        for frame, front, side, back, dy in (
            ("A", _p(8, -4, 9, 3), _p(14, 0, 9), _p(38, -4, 9, 3), 0),
            ("B", _p(8, -4, 9, 3, 2, True), _p(32, 0, 9), _p(38, -4, 9, 3, 2, True), 0),
            ("C", _p(8, -4, 9, 3), _p(34, 0, 9), _p(38, -4, 9, 3), -7),
        ):
            turnaround(
                name, frame,
                armed(art.compose(sheet, pal, [front, _p(0)]), -3, 5 + dy),
                armed(art.compose(sheet, pal, [side, _p(2)]), -5, 5 + dy),
                armed(art.compose(sheet, pal, [back, _p(4)]), 19, 5 + dy, True),
            )

    soldier("GRSD", castle_a, False)
    soldier("BLSD", sp[4], False)
    soldier("RDSD", sp[3], True)

    # Ball-and-Chain Trooper
    for frame, body in (("A", _p(12, -4, 10, 3)), ("B", _p(12, -4, 10, 3, 2, True))):
        turnaround("BCTR", frame, art.compose(70, castle_b, [body, _p(0)]),
                   art.compose(70, castle_b, [_p(8, 0, 10), _p(2)]),
                   art.compose(70, castle_b, [_p(44, -4, 10, 3), _p(4)]), 6)
    save(art.compose(70, castle_b, [_p(42)]), "MACEA0", 3)

    # Stalfos
    for frame, front, side in (("A", 12, 8), ("B", 10, 14)):
        turnaround("STLF", frame, art.compose(31, sp[4], [_p(front, 0, 10), _p(0)]),
                   art.compose(31, sp[4], [_p(side, 0, 10), _p(2)]),
                   art.compose(31, sp[4], [_p(front, 0, 10), _p(4)]))

    # Moblin and its trident
    for frame, front, side, flip in (("A", 10, 36, False), ("B", 34, 38, True)):
        turnaround("MOBL", frame, art.compose(23, sp[4], [_p(front, 0, 9), _p(6)]),
                   art.compose(23, sp[4], [_p(side, 0, 9), _p(8)]),
                   art.compose(23, sp[4], [_p(2, 0, 9, 2, 2, flip), _p(4)]))
    save(art.compose(23, sp[4], [_p(0, 0, 0, 2, 1)]), "SPRPA0", 3)

    # Armos Knight, Eyegore (closed, open), Popo, Antifairy
    save(art.compose(29, sp[4], [_p(0, 0, 0, 4, 4)]), "ARMSA0", 3)
    save(art.compose(29, sp[4], [_p(0, 0, 0, 4, 4)]), "ARMSB0", 3)
    legs = [_p(44, 0, 16, 1, 1), _p(45, 8, 16, 1, 1), _p(44, 16, 16, 1, 1, True)]
    for name, pal in (("EYEG", east_a), ("EYER", sp[3])):
        save(art.compose(46, pal, legs + [_p(34), _p(34, 16, 0, 1, 2, True)]), f"{name}A0", 3)
        save(art.compose(46, pal, legs + [_p(12, 0, 0, 1), _p(13, 8, 0, 1), _p(12, 16, 0, 1, 2, True)]), f"{name}B0", 3)
    for i, frame in enumerate("AB"):
        save(art.compose(44, east_b, [_p(i * 2)]), f"POPO{frame}0", 3)
        save(art.compose(31, sp[4], [_p(38 + i * 2)]), f"ANTI{frame}0", 3)
        save(art.compose(28, sp[4], [_p(i * 2)]), f"KEES{frame}0", 3)
        save(art.compose(28, castle_b, [_p(40 + i * 2)]), f"ROPE{frame}0", 3)
        save(art.compose(28, castle_b, [_p(8 + i * 2)]), f"RATS{frame}0", 3)
        save(art.compose(12, castle_b, [_p(i * 2)]), f"OCTO{frame}0", 3)
        save(art.compose(17, aux1(10), [_p(38 + i * 2)]), f"TEKT{frame}0", 3)
    rock = art.compose(12, sp[4], [_p(4)])
    save(rock.crop((0, 0, rock.width, 10)), "ROCKA0", 3)     # drop its shadow

    # Zelda and Link's uncle
    turnaround("ZLDA", "A", art.compose(100, sp[4], [_p(10, 0, 8), _p(0)]),
               art.compose(100, sp[4], [_p(6, 0, 8), _p(4)]),
               art.compose(100, sp[4], [_p(12, 0, 8), _p(2)]))
    save(art.compose(81, sp[3], [_p(6, 0, 9), _p(0)]), "UNCLA0", 5)


def extract_item_sprites(art: RomArt, save, centred) -> None:
    """Pickups, projectiles and effects. `centred` anchors the image middle."""
    sp = art.sp
    c = art.compose
    save(c(92, sp[1], [_p(38, 0, 0, 1)]), "HRTSA0", 4)
    save(c(92, sp[1], [_p(32)]), "HCNTA0", 3)
    for frame, pal in (("A", 4), ("B", 2), ("C", 1)):
        save(c(92, sp[pal], [_p(0, 0, 0, 1)]), f"RUPE{frame}0", 3)
    save(c(92, sp[4], [_p(39, 0, 0, 1)]), "ZMAGA0", 4)
    save(c(90, sp[4], [_p(46, 0, 0, 1)]), "ZKEYA0", 3)
    save(c(91, sp[4], [_p(46)]), "ZBKYA0", 3)
    save(c(91, sp[2], [_p(4)]), "ZBMBA0", 3)
    save(c(91, sp[1], [_p(4)]), "ZBMBB0", 3)
    save(c(90, sp[4], [_p(32, 0, 0, 1)]), "ZBOWA0", 3)
    save(c(91, sp[1], [_p(6)]), "ZLNTA0", 3)
    save(c(94, art.gear(0, 0), [_p(0, 0, 0, 1)]), "ZSW1A0", 3)
    save(c(94, art.gear(1, 1), [_p(12, 0, 0, 1)]), "ZSW2A0", 3)
    arrow = c(92, sp[2], [_p(40, 0, 0, 1)])
    save(arrow, "ZAPKA0", 3)
    # In flight the arrow is seen from behind.
    centred(c(0, sp[3], [_p(2, 0, 0, 1)]).crop((0, 0, 8, 8)), "ZARWA0", 3)
    boomerang = c(90, sp[2], [_p(47, 0, 0, 1)])
    for turn, frame in enumerate("ABCD"):
        centred(boomerang.rotate(90 * turn, expand=True), f"ZBMR{frame}0", 3)

    # Explosions and flames cycle through warm colours, white hot in the middle.
    fire = [None, (255, 255, 255), (214, 49, 24), (255, 115, 33), (255, 206, 66), (156, 24, 16), (255, 173, 49), (231, 82, 24)]

    # Bomb blast: a 32x32 burst mirrored from one quarter, then smoke.
    quarter = Image.new("RGBA", (16, 16))
    tiles = art.rom.decode_sprite_sheet_3bpp(6)
    for ty in range(2):
        for tx in range(2):
            for i, v in enumerate(tiles[4 + ty * 16 + tx]):
                if v & 7:
                    quarter.putpixel((tx * 8 + i % 8, ty * 8 + i // 8), fire[v] + (255,))
    flip = Image.Transpose
    burst = Image.new("RGBA", (32, 32))
    burst.paste(quarter, (0, 0))
    burst.paste(quarter.transpose(flip.FLIP_LEFT_RIGHT), (16, 0))
    burst.paste(burst.crop((0, 0, 32, 16)).transpose(flip.FLIP_TOP_BOTTOM), (0, 16))
    centred(burst, "ZBLAA0", 5)
    centred(c(6, fire, [_p(6, 0, 0), _p(6, 14, 0, 2, 2, True), _p(6, 0, 14), _p(6, 14, 14, 2, 2, True)]), "ZBLAB0", 5)
    centred(c(6, fire, [_p(10, 0, 0), _p(10, 14, 0, 2, 2, True), _p(10, 0, 14), _p(10, 14, 14, 2, 2, True)]), "ZBLAC0", 5)
    # Defeated enemies vanish in a puff.
    for frame, tile in (("A", 42), ("B", 6), ("C", 10), ("D", 12)):
        centred(c(6, sp[2], [_p(tile)]), f"ZEXP{frame}0", 4)
    save(c(6, fire, [_p(14)]), "ZFLMA0", 3)
    save(c(6, fire, [_p(32)]), "ZFLMB0", 3)
    for frame, tile in (("A", 0), ("B", 38)):
        centred(c(6, sp[2], [_p(tile)]), f"SBMP{frame}0", 3)


def extract_dungeon_props(art: RomArt, save, flat) -> None:
    """Chests, pots and doors as drawn in the castle. `flat` anchors bottom centre
    for actors displayed as wall sprites."""
    def props(offset: int, w: int, h: int) -> Image.Image:
        return art.room_tiles(offset, w, h, 0, 0)

    save(props(CHEST_CLOSED, 2, 2), "CHSTA0", 3)
    save(props(CHEST_OPEN, 2, 2), "CHSTB0", 3)
    singles = art.rom.get_words(0x8184F0, 0x40)     # objects 0xF80..0xFBF
    pot = props(singles[0x2F], 2, 2)
    # The tile includes the grey stand painted on the floor. Keep only the pot.
    stack = [(x, y) for x in range(16) for y in (0, 15)] + [(x, y) for y in range(16) for x in (0, 15)]
    while stack:
        x, y = stack.pop()
        if not (0 <= x < 16 and 0 <= y < 16):
            continue
        r, g, b, a = pot.getpixel((x, y))
        if a and max(r, g, b) - min(r, g, b) < 24:
            pot.putpixel((x, y), (0, 0, 0, 0))
            stack += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    save(pot, "ZPOTA0", 3)

    doors = art.rom.get_words(DOOR_TILES_NORTH, 52)
    # Doors cover the lower 24 of a wall's 32 pixels. Keep the course above them.
    for lump, kind, blockset, palette in (
        ("DLOK", 0x1C, 0, 0), ("DBIG", 0x1E, 0, 0), ("DLOE", 0x1C, 5, 11),
        ("CRKW", 0x2E, 0, 0), ("CRKE", 0x2E, 5, 11), ("DLOS", 0x1C, 1, 1),
    ):
        im = Image.new("RGBA", (32, 32))
        wall = wall_section(art, blockset, palette)
        im.paste(wall, (0, 0))
        im.paste(wall, (16, 0))
        door = art.room_tiles(doors[kind // 2], 4, 3, blockset, palette)
        im.paste(door, (0, 8), door)
        flat(im, f"{lump}A0", 4)
    flat(props(doors[0], 4, 3), "DOOPA0", 4)
    flat(props(art.rom.get_word(0x8183F0 + 0x2D * 2), 4, 4), "STRSA0", 4)    # object 0x12D


def wall_section(art: RomArt, blockset: int, palette: int) -> Image.Image:
    """The 16x32 repeating section of a room's north wall (object 0x01)."""
    offset = art.rom.get_word(ROOM_OBJ_SUBTYPE0 + 2)
    im = Image.new("RGB", (16, 32))
    im.paste(art.room_tiles(offset, 2, 4, blockset, palette), (0, 0))
    return im


def extract_room_textures(art: RomArt, out_tex: Path, rooms: list[int]) -> None:
    """Export each room's own floor patterns and wall, at 4 map units per pixel.

    RFxxx / RGxxx are floor 1 and 2 of room xxx, RWxxx the full-height wall and
    RLxxx its lower brickwork for ledges.
    """
    for rid in rooms:
        info = art.rom.get_dungeon_room_summary(rid)
        blockset, palette = info["blockset"], info["palette"]
        if blockset == 16:      # secret passage and caves reuse the sewer walls
            blockset = 1
        for prefix, floor in (("RF", info["floor1"]), ("RG", info["floor2"])):
            if floor == 14:     # "no floor": the layer is empty
                floor = info["floor1"]
            half = art.room_tiles(floor * 16, 4, 2, blockset, palette, row_major=True)
            tile = Image.new("RGB", (32, 32))
            tile.paste(half, (0, 0))
            tile.paste(half, (0, 16))
            _zoom(tile, 4).save(out_tex / f"{prefix}{rid:03X}.png")
        wall = wall_section(art, blockset, palette)
        _zoom(wall, 4).save(out_tex / f"RW{rid:03X}.png")
        ledge = Image.new("RGB", (16, 16))
        ledge.paste(wall.crop((0, 0, 16, 9)), (0, 0))
        ledge.paste(wall.crop((0, 25, 16, 32)), (0, 9))
        _zoom(ledge, 4).save(out_tex / f"RL{rid:03X}.png")
    # The castle's red runner is floor pattern 7.
    runner = art.room_tiles(7 * 16, 4, 2, 0, 0, row_major=True)
    tile = Image.new("RGB", (32, 32))
    tile.paste(runner, (0, 0))
    tile.paste(runner, (0, 16))
    _zoom(tile, 4).save(out_tex / "HCCARPT.png")


def extract_viewmodels(art: RomArt, save_at) -> None:
    """First-person weapons enlarged from the ROM's item pictures.
    `save_at(image, lump, x, y)` places the image on the 320x200 weapon canvas."""
    sp, link = art.sp, art.link
    skin, dark_skin, outline = link[4], link[3], link[5]
    sleeve, cuff = link[11], link[12]

    def held(item: Image.Image, grip: int, width: int = 24) -> Image.Image:
        """Draw Link's fist over an item, `grip` pixels from the item's top."""
        im = Image.new("RGBA", (width, grip + 16))
        im.alpha_composite(item, ((width - item.width) // 2, 0))
        cx = width // 2
        rows = [(-3, 3), (-4, 4), (-4, 4), (-4, 4), (-3, 3), (-3, 3)]
        for i, (a, b) in enumerate(rows):
            for x in range(a, b):
                edge = i == 0 or x in (a, b - 1)
                im.putpixel((cx + x, grip + i), (outline if edge else dark_skin if i == 4 else skin) + (255,))
        for y in range(grip + 6, grip + 16):
            for x in range(-4, 4):
                color = outline if x in (-4, 3) else cuff if y == grip + 6 else sleeve
                im.putpixel((cx + x, y), color + (255,))
        return im

    near = Image.Resampling.NEAREST
    for lump, tile, tier, tint in (("FSWD", 0, 0, (255, 255, 255)), ("MSWD", 12, 1, (150, 215, 255))):
        blade = art.compose(94, art.gear(tier, tier), [_p(tile, 0, 0, 1)])
        big = _zoom(held(blade, blade.height - 2), 7)
        save_at(big, f"{lump}A0", 176, 60)
        save_at(big.rotate(-24, near, expand=True), f"{lump}B0", 172, 36)
        # Sweep right to left behind a crescent, like the ROM's swing frames.
        swing = big.rotate(52, near, expand=True)
        arc = Image.new("RGBA", (55, 40))
        for y in range(40):
            for x in range(55):
                dx, dy = (x - 27) / 27, (y - 39) / 38
                outer, inner = dx * dx + dy * dy, dx * dx + (dy * 1.45 + .42) ** 2
                if outer <= 1 and inner >= .8:
                    arc.putpixel((x, y), tint + (235 if outer < .93 else 150,))
        canvas = Image.new("RGBA", (260, 170))
        canvas.alpha_composite(_zoom(arc, 4), (4, 0))
        canvas.alpha_composite(swing, (60, 20))
        save_at(canvas, f"{lump}C0", 36, 50)
        save_at(big.rotate(82, near, expand=True), f"{lump}D0", 10, 104)

    shield = art.compose(95, art.gear(0, 0), [_p(32)])
    save_at(_zoom(shield, 6), "SHLDA0", 8, 118)

    lamp = art.compose(91, sp[1], [_p(6)])
    for frame, glow in (("A", (255, 206, 66)), ("B", (255, 239, 140)), ("C", (255, 255, 255))):
        lit = lamp.copy()
        for x in range(lit.width):
            for y in range(lit.height):
                if 6 <= y <= 12 and lit.getpixel((x, y))[:3] == sp[1][9]:
                    lit.putpixel((x, y), glow + (255,))
        save_at(_zoom(held(lit, lit.height - 1), 5), f"LANT{frame}0", 172, 76)

    bow = art.compose(90, sp[4], [_p(32, 0, 0, 1)]).rotate(90, expand=True)
    arrow = art.compose(92, sp[2], [_p(40, 0, 0, 1)])
    for frame, pull in (("A", 0), ("B", 3), ("C", 6), ("D", None)):
        im = Image.new("RGBA", (24, 30))
        im.alpha_composite(bow, ((24 - bow.width) // 2, 5))
        if pull is not None:
            im.alpha_composite(arrow, ((24 - arrow.width) // 2, pull))
        fist = held(Image.new("RGBA", (1, 1)), 0)
        im.alpha_composite(fist, (0, 12 + (pull or 0)))
        save_at(_zoom(im, 6), f"HBOW{frame}0", 88, 92)

    boomerang = art.compose(90, sp[2], [_p(47, 0, 0, 1)])
    ready = _zoom(held(boomerang, boomerang.height - 3), 6)
    save_at(ready, "BOOMA0", 176, 92)
    save_at(ready.rotate(-35, near, expand=True), "BOOMB0", 168, 72)

    for frame, pal in (("A", 2), ("B", 1)):
        bomb = art.compose(91, sp[pal], [_p(4)])
        save_at(_zoom(held(bomb, bomb.height - 2), 5), f"HBMB{frame}0", 172, 84)


def extract_hud(art: RomArt, out_gfx: Path) -> None:
    """The real HUD: magic meter and item frame, hearts, counters and digits."""
    tilemap = art.rom.get_words(HUD_TILEMAP, 165) + [0x207F] * 27
    tilemap[35] = 0x304E    # an unused key tile sits at the top of the meter
    rows = [tilemap[y * 32 + 2:y * 32 + 9] for y in range(6)]
    art.hud_words(sum(rows, []), 7).save(out_gfx / "HUDFRAME.png")
    for n in range(10):
        art.hud_words([0x2490 + n], 1).save(out_gfx / f"HUDNUM{n}.png")
    for lump, words in (
        ("HRFULL", [0x24A0]), ("HRHALF", [0x24A1]), ("HREMPT", [0x24A2]),
        ("ICNRUP", [0x3CA8]), ("ICNBMB", [0x2C88, 0x2C89]),
        ("ICNARW", [0x20A7, 0x20A9]), ("ICNKEY", [0x2871]),
        ("HUDLIFE", [0x288B, 0x288F, 0x24AB, 0x24AC, 0x688F, 0x688B]),
    ):
        art.hud_words(words, len(words)).save(out_gfx / f"{lump}.png")
    # Equipped item pictures without sprite offsets
    for lump, sheet, pal, piece in (
        ("ICOSWD1", 94, art.gear(0, 0), _p(0, 0, 0, 1)), ("ICOSWD2", 94, art.gear(1, 1), _p(12, 0, 0, 1)),
        ("ICOLAMP", 91, art.sp[1], _p(6)), ("ICOBOW", 90, art.sp[4], _p(32, 0, 0, 1)),
        ("ICOBOOM", 90, art.sp[2], _p(47, 0, 0, 1)), ("ICOBOMB", 91, art.sp[2], _p(4)),
    ):
        item = art.compose(sheet, pal, [piece])
        item = item.crop(item.getbbox())
        square = Image.new("RGBA", (16, 16))
        square.alpha_composite(item, ((16 - item.width) // 2, (16 - item.height) // 2))
        square.save(out_gfx / f"{lump}.png")


def extract_font(art: RomArt, out_font: Path) -> None:
    """Export the dialogue font (2bpp 8x16 glyphs at 0x8E8000, widths at 0x8ECADF)."""
    out_font.mkdir(parents=True, exist_ok=True)
    codes = {chr(65 + i): i for i in range(26)} | {chr(97 + i): 26 + i for i in range(26)}
    codes |= {str(i): 52 + i for i in range(10)}
    codes |= {"!": 62, "?": 63, "-": 64, ".": 65, ",": 66, "(": 69, ")": 70, "[": 69, "]": 70,
              '"': 76, "'": 81}
    widths = art.rom.get_bytes(0x8ECADF, 99)
    colors = {1: (24, 24, 72, 255), 2: (255, 255, 255, 255), 3: (232, 56, 48, 255)}

    def glyph(code: int) -> Image.Image:
        im = Image.new("RGBA", (widths[code], 16))
        for half in range(2):
            tile = (code & 0xF0) * 2 + (code & 15) + half * 16
            raw = art.rom.get_bytes(0x8E8000 + tile * 16, 16)
            for y in range(8):
                for x in range(im.width):
                    v = (raw[y * 2] >> (7 - x) & 1) | (raw[y * 2 + 1] >> (7 - x) & 1) << 1
                    if v:
                        im.putpixel((x, y + half * 8), colors[v])
        return im

    images = {char: glyph(code) for char, code in codes.items()}
    colon = images["."].copy()              # the ROM font has no colon
    colon.alpha_composite(images["."].crop((0, 6, colon.width, 16)))
    images[":"] = colon
    for char, im in images.items():
        im.save(out_font / f"{ord(char):04X}.png")
    (out_font / "font.inf").write_text("SpaceWidth 4\nFontHeight 16\nTranslationType Console\n")
