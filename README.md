# link-to-the-doom

**The Legend of Doom: A Link to the Past**

A first-person **GZDoom 4.7.1 total conversion (`.pk3`)** in the format of [The Legend of Doom](https://github.com/emawind84/legend-of-doom) and [Legend of Doom 3DS](https://github.com/EstebanPdN/legend-of-doom-3ds), built automatically from a user-supplied **The Legend of Zelda: A Link to the Past (USA)** `.sfc` ROM.

**Source only.** Bring your own USA ROM. This repository contains build tools, scripts and text definitions. The ROM, generated maps, artwork, audio, playable PK3, game engine and IWAD stay on your machine. Please keep them out of commits, issues and release attachments.

## Features

- **ROM-Driven Light World & Dark World Overworlds (`MAP01`, `MAP04`)**: Automatically decodes ALttP's LC-LZ2 compressed Map32/Map16 data, tile collision attributes, SNES BGR555 palettes, bushes, and overworld enemy spawns into greedy-meshed UDMF 3D maps.
- **Playable Multi-Room Dungeons (`MAP02` Hyrule Castle, `MAP07` Sewers & Sanctuary, `MAP03` Eastern Palace)**: Elevated balconies, staircases, locked key doors, dark sewer tunnels lit by your dynamic Lantern, bombable cracked secret walls, Treasure Chests, Link's Uncle, Princess Zelda, Ball-and-Chain Trooper, and Armos Knights.
- **Authentic ALttP First-Person Arsenal**:
  - `[1]` **Fighter's Sword / Master Sword** — Tap to slash in an arc, or hold and release for a spin attack. The shield stops rocks, spears and arrows from the front while you are not attacking. The Master Sword fires beams at full health.
  - `[2]` **Lamp / Lantern** — Lights dark rooms as soon as you own it, and lights torches for a little magic. It does no damage.
  - `[3]` **Hero's Bow** — Found in Eastern Palace. Three arrows fell an Armos Knight.
  - `[4]` **Boomerang** — Stuns most enemies, kills Keese & pulls distant rupees/hearts back to Link (found in Hyrule Castle).
  - `[5]` **Bombs** — Arcing fuse bombs that blast enemies and shatter cracked secret walls.
- **Values from the ROM**: Enemy health, contact damage and prize packs come from the ROM's sprite tables. Damage is counted in eighths of a heart, and Link starts with three hearts. Enemy movement speeds are tuned by hand for first person.
- **Original music and sound effects**: The build runs the game's own SPC700 sound driver through a small emulator (`tools/spc_render.c`) and records the result.
- **The rainy opening**: Hyrule is dark and stormy, with guards on the roads, until Zelda reaches Sanctuary.
- **Classic ALttP HUD & Hub Progression**: Hearts, Green Magic Meter, Rupee/Bomb/Arrow/Key counters, F1 full ROM-rendered Overworld Map, and persistent hub travel across seven maps.
- **GZDoom 4.7.1 & Freedoom Phase 2 Compatible**: Uses `version "4.7.1"` ZScript + `freedoom2.wad` IWAD — the exact stack used by `EstebanPdN/legend-of-doom-3ds`.

## Play the opening

Start a **new game** with **A Link to the Past (Opening)**. Older saves can retain the old maps and quest state. Use **E** or your bound Use key for bushes, doors, NPCs, and chests.

1. Open the chest in Link's house for the lamp. Leave, cross the bridge north, and look east of the castle's main doors for the freestanding green bush. When the lift prompt appears, press or hold **Use** to drop into the passage.
2. Speak to your uncle for the sword, then head south past the guards. The passage opens onto the east lawn. Enter the main doors between the torches.
3. In the entrance hall turn left or right. Follow either wing north and take the stairs in the middle of the north hall. The center stairs in the entrance hall lead to the throne room.
4. Take the first Small Key from the dungeon chest. Head south, west, then north. Search the east side room for the boomerang and defeat the guard for a second key. Cross the B2 landing and defeat the ball-and-chain guard on B3. Pick up the Big Key, unlock the cell, and speak to Zelda.
5. Retrace your steps with Zelda. Return to the entrance hall and climb the center stairs. Use the stone figure at the north wall to move the mantle and enter the escape tunnels.
6. The lamp lights your way. Search the east end of the first locked hall for a key and defeat the enemies beyond the flooded passage for another. Follow the final passage south, speak to Zelda by the Sanctuary altar, then leave through the south door.

The house, secret passage, castle, and escape use decoded ROM rooms. The first-person conversion adjusts walkways, stair landings, and locks where the original layers overlap. Stairs use paired warp markers. The Sanctuary switch puzzle and later story are still simplified. The other episodes are standalone shortcuts.

The build checks the overworld entrances, both castle wings, the order of the keys and locks, the route back from the cell to the throne, and access to Sanctuary.

## Building & Playing

On Linux, install Python 3.12 with virtual environment support, a C compiler (GCC or Clang), and FFmpeg. Install GZDoom or UZDoom separately. Place your Freedoom Phase 2 IWAD at `build/iwads/freedoom2.wad` before launching.

```bash
python3 -m venv .venv
.venv/bin/python -m pip install numpy Pillow
mkdir -p build/iwads
.venv/bin/python build.py --rom "/path/to/your/USA-ROM.sfc"
./play.sh
```

The build verifies the ROM and writes `dist/link-to-the-doom.pk3` locally. The launcher also supports a local executable at `build/engine/uzdoom.AppImage`.

For contributors, `.gitignore` excludes new paths by default. Add only reviewed source paths to the list, then check `git diff --cached` before committing. Never force-add generated files.

### Controls
- `WASD` + Mouse: Move & Look
- `Left Click`: Attack / Use Equipped Item
- Hold and release `Left Click` (sword): Spin Attack
- `E` (Use): Open Treasure Chests, Unlock Doors, Talk to NPCs, Enter Warp Portals
- `1–5`: Sword / Lantern / Bow / Boomerang / Bombs
- `F1`: View ROM-rendered Light/Dark World Map
- `Tab`: Automap
