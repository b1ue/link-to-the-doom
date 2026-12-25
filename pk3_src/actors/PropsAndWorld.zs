// Interactive World Props: Bushes, Pots, Torches, Treasure Chests, Locked Doors, Cracked Walls, NPCs, & Portals

class AlttpBush : Actor
{
    Default
    {
        Radius 18;
        Height 32;
        Health 1;
        +SOLID
        +SHOOTABLE
        +NOBLOOD
        +DONTTHRUST
        Tag "Bush";
    }

    // The Dark World grows flowers instead.
    override void PostBeginPlay()
    {
        Super.PostBeginPlay();
        if (level.MapName ~== "MAP04") sprite = GetSpriteIndex("BSHD");
    }

    States
    {
        Preload:
            BSHD A 0;
            Stop;
        Spawn:
            BUSH A -1;
            Stop;
        Death:
            TNT1 A 0
            {
                A_StartSound("alttp/bush_cut", CHAN_BODY);
                A_NoBlocking();
                int r = Random(0, 99);
                if (r < 12)
                    A_SpawnItemEx("AlttpRupeeGreen", 0, 0, 8, 0, 0, 3);
                else if (r < 22)
                    A_SpawnItemEx("AlttpHeart", 0, 0, 8, 0, 0, 3);
            }
            BUSH B 6;
            Stop;
    }
}

class AlttpPot : Actor
{
    Default
    {
        Radius 16;
        Height 32;
        Health 1;
        +SOLID
        +SHOOTABLE
        +NOBLOOD
        +DONTTHRUST
        Tag "Clay Pot";
    }

    States
    {
        Spawn:
            ZPOT A -1;
            Stop;
        Death:
            TNT1 A 0
            {
                A_StartSound("alttp/bush_cut", CHAN_BODY);
                A_NoBlocking();
                int r = Random(0, 99);
                if (r < 40)
                    A_SpawnItemEx("AlttpHeart", 0, 0, 8, 0, 0, 3);
                else if (r < 50)
                    A_SpawnItemEx("AlttpMagicJar", 0, 0, 8, 0, 0, 3);
                else if (r < 60)
                    A_SpawnItemEx("AlttpBombSingle", 0, 0, 8, 0, 0, 3);
                else if (r < 70)
                    A_SpawnItemEx("AlttpArrowFive", 0, 0, 8, 0, 0, 3);
            }
            BUSH B 4;
            Stop;
    }
}

class AlttpTorchLit : Actor
{
    Default
    {
        Radius 12;
        Height 56;
        +SOLID
        +BRIGHT
        Tag "Lit Torch";
    }

    States
    {
        Spawn:
            TRCH BC 6 Bright;
            Loop;
    }
}

class AlttpTorchUnlit : Actor
{
    Default
    {
        Radius 14;
        Height 56;
        Health 1;
        +SOLID
        +SHOOTABLE
        +NOBLOOD
        +DONTTHRUST
        Tag "Unlit Torch (Use Lantern!)";
    }

    override int DamageMobj(Actor inflictor, Actor source, int damage, Name mod, int flags, double angle)
    {
        if (mod == 'Fire')
        {
            A_StartSound("alttp/secret", CHAN_BODY);
            Spawn("AlttpTorchLit", pos);
            Destroy();
            return 0;
        }
        return 0;
    }

    States
    {
        Spawn:
            TRCH A -1;
            Stop;
    }
}

// --- Treasure Chests (Press USE [E / Space] to open!) ---

class AlttpChestBase : Actor abstract
{
    bool Opened;

    Default
    {
        Radius 22;
        Height 36;
        +SOLID
        +USESPECIAL
        Tag "Treasure Chest";
    }

    virtual void GiveReward(Actor activator) {}
    virtual bool CanOpen(Actor activator) { return true; }

    override bool Used(Actor user)
    {
        if (Opened || user == null || !CanOpen(user))
            return false;
        Opened = true;
        A_StartSound("alttp/chest_open", CHAN_BODY);
        A_StartSound("alttp/item_get", CHAN_ITEM);
        SetStateLabel("OpenState");
        GiveReward(user);
        return true;
    }

    States
    {
        Spawn:
            CHST A -1;
            Stop;
        OpenState:
            CHST B -1;
            Stop;
    }
}

class ChestSmallKey : AlttpChestBase
{
    override void GiveReward(Actor user)
    {
        user.GiveInventory("AlttpSmallKey", 1);
        AlttpText.Show("You found a Small Key!");
    }
}

class ChestBombs : AlttpChestBase
{
    override void GiveReward(Actor user)
    {
        user.GiveInventory("AlttpBombWeapon", 1);
        user.GiveInventory("AlttpBombAmmo", 3);
        AlttpText.Show("You found 3 Bombs! (Press 5 to equip)");
    }
}

// Holds the item the ROM lists for this chest (arg 0).
class ChestRomItem : AlttpChestBase
{
    override void GiveReward(Actor user)
    {
        String found;
        switch (args[0])
        {
            case 0x0C: user.GiveInventory("AlttpBoomerang", 1); found = "the Boomerang"; break;
            case 0x24: user.GiveInventory("AlttpSmallKey", 1); found = "a Small Key"; break;
            case 0x25: found = "the Compass"; break;
            case 0x33: level.allmap = true; found = "the Dungeon Map"; break;
            case 0x32: user.GiveInventory("EasternBigKey", 1); found = "the Big Key"; break;
            case 0x28: user.GiveInventory("AlttpBombWeapon", 1); user.GiveInventory("AlttpBombAmmo", 3); found = "3 Bombs"; break;
            case 0x44: user.GiveInventory("AlttpArrowAmmo", 10); found = "10 Arrows"; break;
            case 0x34: user.GiveInventory("AlttpRupee", 1); found = "1 Rupee"; break;
            case 0x35: user.GiveInventory("AlttpRupee", 5); found = "5 Rupees"; break;
            case 0x36: user.GiveInventory("AlttpRupee", 20); found = "20 Rupees"; break;
            case 0x40: user.GiveInventory("AlttpRupee", 100); found = "100 Rupees"; break;
            case 0x46: user.GiveInventory("AlttpRupee", 300); found = "300 Rupees"; break;
            default: user.GiveInventory("AlttpRupee", 50); found = "50 Rupees"; break;
        }
        AlttpText.Show(String.Format("You got %s!", found));
    }
}

class ChestBow : AlttpChestBase
{
    Default { Scale 1.5; }

    override bool CanOpen(Actor user)
    {
        if (user.CountInv("EasternBigKey")) return true;
        AlttpText.Show("The big chest needs the Big Key.");
        return false;
    }

    override void GiveReward(Actor user)
    {
        user.GiveInventory("AlttpBow", 1);
        user.GiveInventory("AlttpArrowAmmo", 30);
        AlttpText.Show("You got the HERO'S BOW! (Press 3 to equip)");
    }
}

class ChestBoomerang : AlttpChestBase
{
    override void GiveReward(Actor user)
    {
        user.GiveInventory("AlttpBoomerang", 1);
        AlttpText.Show("You got the BOOMERANG! (Press 4 to stun foes & grab loot)");
    }
}

class ChestHeartContainer : AlttpChestBase
{
    override void GiveReward(Actor user)
    {
        let lp = LinkPlayer(user);
        if (lp != null) lp.AddHeartContainer();
        AlttpText.Show("You got a HEART CONTAINER! Max Hearts increased!");
    }
}

class ChestMasterSword : AlttpChestBase
{
    override void GiveReward(Actor user)
    {
        user.GiveInventory("MasterSword", 1);
        AlttpText.Show("You drew the MASTER SWORD! Full-health beams unlocked!");
    }
}

class ChestPendant : AlttpChestBase
{
    override void GiveReward(Actor user)
    {
        user.GiveInventory("AlttpPendantCount", 1);
        A_StartSound("alttp/secret", CHAN_VOICE);
        AlttpText.Show("You obtained the PENDANT OF COURAGE!");
    }
}

class ChestLamp : AlttpChestBase
{
    override void GiveReward(Actor user)
    {
        if (user.CountInv("AlttpLantern"))
        {
            user.GiveInventory("AlttpRupee", 5);
            AlttpText.Show("You found 5 Rupees!");
            return;
        }
        user.GiveInventory("AlttpLantern", 1);
        AlttpText.Show("You found the Lamp! Press 2 to equip it.");
    }
}

class ChestRupeeCache : AlttpChestBase
{
    override void GiveReward(Actor user)
    {
        user.GiveInventory("AlttpRupee", 50);
        AlttpText.Show("You found 50 Rupees!");
    }
}

// --- Locked Door & Bombable Cracked Wall ---

class AlttpLockedDoor : Actor
{
    Default
    {
        Radius 42;
        Height 96;
        +SOLID
        +DONTTHRUST
        +USESPECIAL
        +WALLSPRITE
        Tag "Locked Door";
    }

    // Each dungeon draws the same door in its own stone.
    override void PostBeginPlay()
    {
        Super.PostBeginPlay();
        if (GetClass() != "AlttpLockedDoor") return;
        if (level.MapName ~== "MAP03") sprite = GetSpriteIndex("DLOE");
        else if (level.MapName ~== "MAP07") sprite = GetSpriteIndex("DLOS");
    }

    override bool Used(Actor user)
    {
        if (user == null) return false;
        if (user.CountInv("AlttpSmallKey") > 0)
        {
            user.TakeInventory("AlttpSmallKey", 1);
            A_StartSound("alttp/door_open", CHAN_BODY);
            AlttpText.Show("Unlocked the door with a Small Key!");
            Destroy();
            return true;
        }
        A_StartSound("alttp/stun", CHAN_BODY);
        AlttpText.Show("Locked. Search nearby chests and defeat the enemies for a Small Key.");
        return true;
    }

    States
    {
        Spawn:
            DLOK A -1;
            Stop;
        Preload:
            DLOE A 0;
            DLOS A 0;
            Stop;
    }
}

class CastleCellDoor : AlttpLockedDoor
{
    override bool Used(Actor user)
    {
        if (!user) return false;
        if (!user.CountInv("CastleBigKey"))
        {
            AlttpText.Show("The ball-and-chain guard carries the Big Key.");
            return true;
        }
        user.TakeInventory("CastleBigKey", 1);
        A_StartSound("alttp/door_open", CHAN_BODY);
        AlttpText.Show("Cell unlocked. Speak to Zelda.");
        Destroy();
        return true;
    }

    States
    {
        Spawn:
            DBIG A -1;
            Stop;
    }
}

class AlttpCrackedWall : Actor
{
    Default
    {
        Radius 42;
        Height 96;
        Health 10;
        +SOLID
        +SHOOTABLE
        +NOBLOOD
        +DONTTHRUST
        +WALLSPRITE
        Tag "Cracked Wall (Use a Bomb!)";
    }

    override void PostBeginPlay()
    {
        Super.PostBeginPlay();
        if (level.MapName ~== "MAP03") sprite = GetSpriteIndex("CRKE");
    }

    void ShatterWall()
    {
        A_StartSound("alttp/secret", CHAN_BODY);
        AlttpText.Show("Secret passage blasted open!");
        Destroy();
    }

    override int DamageMobj(Actor inflictor, Actor source, int damage, Name mod, int flags, double angle)
    {
        if (mod == 'Bomb')
        {
            ShatterWall();
            return 0;
        }
        return 0;
    }

    States
    {
        Spawn:
            CRKW A -1;
            Stop;
        Preload:
            CRKE A 0;
            Stop;
    }
}

// --- NPCs ---

class NpcLinksUncle : Actor
{
    bool Talked;

    Default
    {
        Radius 18;
        Height 52;
        Scale 0.5;
        +SOLID
        +USESPECIAL
        +DONTTHRUST
        Tag "Link's Uncle";
    }

    override bool Used(Actor user)
    {
        if (user == null) return false;
        A_StartSound("alttp/text", CHAN_VOICE);
        if (!Talked)
        {
            Talked = true;
            user.GiveInventory("FighterSword", 1);
            user.A_StartSound("alttp/item_get", CHAN_ITEM);
            AlttpText.Show("Uncle: Take my sword [1]. Follow the passage south to the courtyard.");
        }
        else
            AlttpText.Show("Uncle: Enter the castle through the front doors. Zelda is in the dungeon.");
        return true;
    }

    States
    {
        Spawn:
            UNCL A -1;
            Stop;
    }
}

class NpcPrincessZelda : Actor
{
    // Follow the player's recent footsteps through corners and narrow doors.
    // Only the actor in Sanctuary has an altar position to return to.
    Vector3 Trail[10];
    Vector3 Altar;
    int Head;
    bool Following;
    bool AtAltar;

    override void PostBeginPlay()
    {
        Super.PostBeginPlay();
        Altar = pos;
    }

    override void Tick()
    {
        Super.Tick();
        let hero = players[0].mo;
        if (!hero || !hero.CountInv("ZeldaRescued") || AtAltar) return;
        if (hero.CountInv("ZeldaSafe"))
        {
            if (level.MapName ~== "MAP02") Destroy();
            return;
        }
        if (level.MapName ~== "MAP07" && (hero.pos - Altar).Length() < 384)
        {
            AtAltar = true;
            Following = false;
            bInvisible = false;
            bUseSpecial = true;
            SetOrigin(Altar, false);
            S_ChangeMusic("M_SANCT");
            AlttpText.Show("SANCTUARY\nSpeak to Zelda beside the altar.");
            return;
        }

        // Reset across stairs so the trail never cuts through other rooms.
        if (!Following || (hero.pos - Trail[Head]).Length() > 128)
        {
            Following = true;
            bSolid = false;
            bUseSpecial = false;
            for (int i = 0; i < 10; i++) Trail[i] = hero.pos;
        }
        if ((hero.pos - Trail[Head]).Length() >= 8)
        {
            Head = (Head + 1) % 10;
            Trail[Head] = hero.pos;
        }
        Vector3 stepPos = Trail[(Head + 1) % 10];
        bInvisible = (hero.pos - stepPos).Length() < 36;
        if ((stepPos - pos).Length() > 1) angle = VectorAngle(stepPos.x - pos.x, stepPos.y - pos.y);
        SetOrigin(stepPos, true);
    }

    Default
    {
        Radius 18;
        Height 52;
        Scale 0.5;
        +SOLID
        +USESPECIAL
        +DONTTHRUST
        Tag "Princess Zelda";
    }

    override bool Used(Actor user)
    {
        if (user == null) return false;
        if (Following) return false;
        if (level.MapName ~== "MAP07")
        {
            if (!AtAltar || !user.CountInv("ZeldaRescued")) return false;
            if (user.CountInv("ZeldaSafe")) return true;
            user.GiveInventory("ZeldaSafe", 1);
            AlttpText.Show("Zelda: We're safe here. Seek the elder near Eastern Palace.");
        }
        else
        {
            user.GiveInventory("ZeldaRescued", 1);
            AlttpText.Show("Zelda: Take me back to the entrance hall. Go north to the throne and push the mantle.");
        }
        user.A_SetHealth(user.GetMaxHealth(true));
        user.GiveInventory("AlttpMagic", 128);
        return true;
    }

    States
    {
        Spawn:
            ZLDA A -1 Bright;
            Stop;
    }
}

// --- Area Warp Portals (Press USE or touch to travel between Light World, Castle, Eastern Palace, Dark World!) ---

class AlttpPortalBase : Actor abstract
{
    string TargetMap;
    string PortalPrompt;
    int Cooldown;

    property TargetMap: TargetMap;
    property PortalPrompt: PortalPrompt;

    Default
    {
        Radius 28;
        Height 72;
        +BRIGHT
        +NOGRAVITY
        +SPECIAL
        +USESPECIAL
        Tag "Warp Portal";
    }

    void TriggerWarp(Actor user)
    {
        if (Cooldown > 0 || user == null || !(user is "LinkPlayer")) return;
        if ((TargetMap ~== "MAP02" || self is "PortalToCourtyard") &&
            !user.CountInv("FighterSword") && !user.CountInv("MasterSword"))
        {
            AlttpText.Show(level.MapName ~== "MAP06" ?
                "Speak to your uncle in the north passage first." :
                "Lift the bush east of the entrance [E] to find your uncle.");
            return;
        }
        if (level.MapName ~== "MAP02" && TargetMap ~== "MAP01" &&
            user.CountInv("ZeldaRescued") && !user.CountInv("ZeldaSafe"))
        {
            AlttpText.Show("Zelda: We must leave through the throne room!");
            return;
        }
        if (TargetMap ~== "MAP07" && !user.CountInv("ZeldaRescued"))
        {
            AlttpText.Show("The mantle won't move alone. Find Zelda below the north hall.");
            return;
        }
        if ((self is "SanctuaryExit" || (level.MapName ~== "MAP01" &&
            (TargetMap ~== "MAP03" || TargetMap ~== "MAP04"))) && !user.CountInv("ZeldaSafe"))
        {
            AlttpText.Show(level.MapName ~== "MAP07" ?
                "Speak to Zelda by the altar first." : "Bring Zelda to Sanctuary first.");
            return;
        }
        Cooldown = 70;
        user.A_StartSound(self is "ThroneMantle" ? "alttp/mantle" : self is "PortalToPassage" ? "alttp/fall" : "alttp/stairs", CHAN_ITEM);
        AlttpText.Show(PortalPrompt);
        level.ChangeLevel(TargetMap, args[0], CHANGELEVEL_NOINTERMISSION);
    }

    override void Touch(Actor toucher)
    {
        if (toucher is "LinkPlayer")
        {
            TriggerWarp(toucher);
        }
    }

    override bool Used(Actor user)
    {
        TriggerWarp(user);
        return true;
    }

    override void Tick()
    {
        Super.Tick();
        if (Cooldown > 0) Cooldown--;
    }

    States
    {
        Spawn:
            PRTL AB 8 Bright;
            Loop;
    }
}

class PortalToCastle : AlttpPortalBase
{
    Default
    {
        +WALLSPRITE
        AlttpPortalBase.TargetMap "MAP02";
        AlttpPortalBase.PortalPrompt "Entering Hyrule Castle...";
        Tag "Hyrule Castle Entrance";
    }

    States
    {
        Spawn:
            DOOP A -1;
            Stop;
    }
}

class PortalToEasternPalace : AlttpPortalBase
{
    Default
    {
        +WALLSPRITE
        AlttpPortalBase.TargetMap "MAP03";
        AlttpPortalBase.PortalPrompt "Entering Eastern Palace...";
        Tag "Eastern Palace Entrance";
    }

    States
    {
        Spawn:
            DOOP A -1;
            Stop;
    }
}

class PortalToDarkWorld : AlttpPortalBase
{
    Default
    {
        AlttpPortalBase.TargetMap "MAP04";
        AlttpPortalBase.PortalPrompt "Warping to the Dark World...";
        Tag "Dark World Portal";
    }
}

class PortalToPassage : AlttpPortalBase
{
    int HintStage;

    // A short Use trace can miss a low sprite when looking down at its leaves.
    // Allow holding Use while approaching the bush with a clear line of sight.
    override void Tick()
    {
        Super.Tick();
        let hero = players[0].mo;
        if (!hero || hero.health <= 0 || Cooldown > 0) return;
        Vector2 delta = pos.xy - hero.pos.xy;
        double distance = delta.Length();
        if (distance > 300 || !CheckSight(hero))
        {
            HintStage = 0;
            return;
        }
        bool facing = (delta dot AngleToVector(hero.angle)) > distance * 0.45;
        int stage = distance <= 104 ? 3 : (facing ? 2 : 1);
        if (stage != HintStage)
        {
            HintStage = stage;
            if (stage == 3) AlttpText.Show("Use [E] to lift the bush");
            else if (stage == 2) AlttpText.Show("Approach the bush in the courtyard.");
            else AlttpText.Show("Turn around to find the hidden bush.");
        }
        if (stage == 3 && (hero.player.cmd.buttons & BT_USE))
            TriggerWarp(hero);
    }

    Default
    {
        AlttpPortalBase.TargetMap "MAP06";
        AlttpPortalBase.PortalPrompt "You lift the bush and drop into the hidden passage.";
        +SOLID
        Scale 1.5;
        Tag "Lift Bush";
    }

    override void Touch(Actor toucher) {}

    States
    {
        Spawn:
            BUSH A -1;
            Stop;
    }
}

class PortalToCourtyard : AlttpPortalBase
{
    Default
    {
        +WALLSPRITE
        AlttpPortalBase.TargetMap "MAP01";
        AlttpPortalBase.PortalPrompt "Hyrule Castle courtyard";
    }

    States
    {
        Spawn:
            DOOP A -1;
            Stop;
    }
}

class ThroneMantle : AlttpPortalBase
{
    Default
    {
        AlttpPortalBase.TargetMap "MAP07";
        AlttpPortalBase.PortalPrompt "Zelda helps you slide the mantle aside.";
        +SOLID
        Tag "Throne Room Mantle";
    }

    override void Touch(Actor toucher) {}

    States
    {
        Spawn:
            STAT A -1;
            Stop;
    }
}

class SanctuaryExit : AlttpPortalBase
{
    Default
    {
        +WALLSPRITE
        AlttpPortalBase.TargetMap "MAP01";
        AlttpPortalBase.PortalPrompt "Leaving Sanctuary...";
    }

    States
    {
        Spawn:
            DOOP A -1;
            Stop;
    }
}

class PortalToLightWorld : AlttpPortalBase
{
    Default
    {
        +WALLSPRITE
        AlttpPortalBase.TargetMap "MAP01";
        AlttpPortalBase.PortalPrompt "Returning to Light World Hyrule...";
        Tag "Return to Light World";
    }

    States
    {
        Spawn:
            DOOP A -1;
            Stop;
    }
}

// --- Authentic ROM Overworld Props (Oak Trees, Dark Trees, Courtyard Statues, Wooden Signs) ---

class AlttpTree : Actor
{
    Default
    {
        Radius 28;
        Height 116;
        +SOLID
        +DONTTHRUST
        Tag "Hyrule Oak Tree";
    }

    States
    {
        Spawn:
            OTRE A -1;
            Stop;
    }
}

class AlttpDarkTree : Actor
{
    Default
    {
        Radius 28;
        Height 116;
        +SOLID
        +DONTTHRUST
        Tag "Dark World Tree";
    }

    States
    {
        Spawn:
            DTRE A -1;
            Stop;
    }
}

class AlttpStatue : Actor
{
    Default
    {
        Radius 18;
        Height 44;
        +SOLID
        +DONTTHRUST
        Tag "Hyrule Statue";
    }

    States
    {
        Spawn:
            STAT A -1;
            Stop;
    }
}

class AlttpSign : Actor
{
    Default
    {
        Radius 14;
        Height 36;
        +SOLID
        +DONTTHRUST
        Tag "Wooden Signpost";
    }

    override bool Used(Actor user)
    {
        if (user == null) return false;
        A_StartSound("alttp/text", CHAN_VOICE);
        AlttpText.Show("Signpost: 'North: Hyrule Castle  |  West: Kakariko Village  |  East: Eastern Palace'");
        return true;
    }

    States
    {
        Spawn:
            SIGN A -1;
            Stop;
    }
}

// --- In-Map Dungeon Staircase Teleporter (connects real ALttP multi-floor rooms seamlessly!) ---
// arg0 = destination Thing ID (TID) of the paired staircase landing pad!

class AlttpStairDest : Actor
{
    Default
    {
        +NOBLOCKMAP
        +NOGRAVITY
        +NOINTERACTION
    }

    States
    {
        Spawn:
            TNT1 A -1;
            Stop;
    }
}

class AlttpStairWarp : Actor
{
    int Cooldown;

    Default
    {
        Radius 28;
        Height 56;
        +NOGRAVITY
        +SPECIAL
        +USESPECIAL
        +WALLSPRITE
        -BRIGHT
        Tag "Dungeon Staircase";
    }

    void DoStairWarp(Actor user)
    {
        if (Cooldown > 0 || user == null || !(user is "LinkPlayer")) return;
        int destTid = args[0];
        if (destTid <= 0) return;
        ActorIterator it = level.CreateActorIterator(destTid, "AlttpStairDest");
        Actor dest = it.Next();
        if (dest != null)
        {
            Cooldown = 50;
            user.A_StartSound("alttp/stairs", CHAN_ITEM);
            user.Teleport(dest.pos, dest.angle, TF_TELEFRAG | TF_NOFOG);
            if (level.MapName ~== "MAP02")
            {
                switch (destTid)
                {
                    case 200: AlttpText.Show("Entrance hall - both wings lead to the dungeon."); break;
                    case 201: AlttpText.Show("Throne room - use the mantle at the north wall."); break;
                    case 202: AlttpText.Show("North hall - follow either wing south to the entrance hall."); break;
                    case 203: AlttpText.Show("Dungeon B1 - search the chest for a Small Key."); break;
                    case 204: AlttpText.Show("Dungeon B1 - return through the guard halls."); break;
                    case 205: case 206: AlttpText.Show("Dungeon B2 - cross the landing to the other stairs."); break;
                    case 207: AlttpText.Show("Dungeon B3 - defeat the jailer for the Big Key."); break;
                }
            }
            else if (level.MapName ~== "MAP07" && destTid == 205)
                AlttpText.Show("Follow the south passage to Sanctuary.");
        }
    }

    override void Touch(Actor toucher)
    {
        if (toucher is "LinkPlayer")
            DoStairWarp(toucher);
    }

    override bool Used(Actor user)
    {
        DoStairWarp(user);
        return true;
    }

    override void Tick()
    {
        Super.Tick();
        if (Cooldown > 0) Cooldown--;
    }

    States
    {
        Spawn:
            STRS A -1;
            Stop;
    }
}

// --- World Event Handler ---

class AlttpText play
{
    static void Show(String text)
    {
        let world = AlttpWorldHandler(EventHandler.Find("AlttpWorldHandler"));
        if (!world) return;
        world.Message = text;
        world.MessageTics = 105 + text.Length() * 2;
    }
}

class AlttpWorldHandler : EventHandler
{
    const LOOT_TID = 400;       // overworld enemies that arrive after the escape
    const GUARD_TID = 401;      // road guards of the opening night

    String Message;             // drawn by AlttpHud
    int MessageTics;
    int PrizeIndex[7];
    bool Raining;

    // Prize packs (ROM 0x86FA72). Packs are walked in order, which is why
    // ALttP's drops seem to run in streaks.
    class<Actor> NextPrize(int pack)
    {
        static const int items[] = {
            0xD8, 0xD8, 0xD8, 0xD8, 0xD9, 0xD8, 0xD8, 0xD9,
            0xDA, 0xD9, 0xDA, 0xDB, 0xDA, 0xD9, 0xDA, 0xDA,
            0xE0, 0xDF, 0xDF, 0xDA, 0xE0, 0xDF, 0xD8, 0xDF,
            0xDC, 0xDC, 0xDC, 0xDD, 0xDC, 0xDC, 0xDE, 0xDC,
            0xE1, 0xD8, 0xE1, 0xE2, 0xE1, 0xD8, 0xE1, 0xE2,
            0xDF, 0xD9, 0xD8, 0xE1, 0xDF, 0xDC, 0xD9, 0xD8,
            0xD8, 0xE3, 0xE0, 0xDB, 0xDE, 0xD8, 0xDB, 0xE2 };
        // Pack 4 always pays out, the others half of the time (0x86FA5C).
        if (pack != 4 && Random(0, 1)) return null;
        int at = (pack - 1) * 8 + PrizeIndex[pack - 1];
        PrizeIndex[pack - 1] = (PrizeIndex[pack - 1] + 1) % 8;
        switch (items[at])
        {
            case 0xD9: return "AlttpRupeeGreen";
            case 0xDA: return "AlttpRupeeBlue";
            case 0xDB: return "AlttpRupeeRed";
            case 0xDC: return "AlttpBombSingle";
            case 0xDD: return "AlttpBombBundle";
            case 0xDE: return "AlttpBombEight";
            case 0xDF: return "AlttpMagicJar";
            case 0xE0: return "AlttpBigMagicJar";
            case 0xE1: return "AlttpArrowFive";
            case 0xE2: return "AlttpArrowBundle";
            case 0xE3: return "AlttpFairy";
        }
        return "AlttpHeart";
    }

    // The game opens on a stormy night. It clears once Zelda is safe.
    void SetOpeningNight(bool night)
    {
        Raining = night;
        for (int i = 0; i < level.Sectors.Size(); i++)
            level.Sectors[i].SetLightLevel(night ? 132 : 220);
        ThinkerIterator it = ThinkerIterator.Create("AlttpMonster");
        AlttpMonster mo;
        while (mo = AlttpMonster(it.Next()))
        {
            if (mo.tid == LOOT_TID) mo.SetSleeping(night);
            else if (mo.tid == GUARD_TID && !night) mo.Destroy();
        }
        TextureID sky = TexMan.CheckForTexture(night ? "SKYRAIN" : "SKYHYR", TexMan.Type_Any);
        level.ChangeSky(sky, sky);
        S_ChangeMusic(night ? "M_RAIN" : "M_OVERW");
    }

    override void WorldTick()
    {
        if (MessageTics > 0) MessageTics--;
        let hero = players[0].mo;
        if (!Raining || !hero) return;
        for (int i = 0; i < 24; i++)
        {
            Vector2 off = (FRandom(-360, 360), FRandom(-360, 360));
            double top = FRandom(60, 220);
            // Three stacked particles read as one falling streak.
            for (int j = 0; j < 3; j++)
                hero.A_SpawnParticle("A8B8E0", SPF_FULLBRIGHT, 14, 3, 0, off.x, off.y, top + j * 5,
                    1.5, 0, -17, startalphaf: 0.55);
        }
    }

    override void WorldLoaded(WorldEvent e)
    {
        let hero = players[0].mo;
        if (!hero || e.IsSaveGame) return;
        if (level.MapName ~== "MAP05")
            AlttpText.Show("LINK'S HOUSE\nOpen the chest for the Lamp, then follow your uncle to Hyrule Castle.");
        else if (level.MapName ~== "MAP06")
            AlttpText.Show("SECRET PASSAGE\nFind your uncle and speak to him with E.");
        else if (level.MapName ~== "MAP01")
        {
            SetOpeningNight(!hero.CountInv("ZeldaSafe"));
            if (hero.CountInv("ZeldaSafe"))
                AlttpText.Show("HYRULE\nKakariko lies west. Eastern Palace lies east.");
            else if (hero.CountInv("FighterSword"))
                AlttpText.Show("CASTLE COURTYARD\nEnter the main doors between the torches.");
            else
                AlttpText.Show("HYRULE\nCross the bridge north. Lift the bush east of the castle doors [E].");
        }
        else if (level.MapName ~== "MAP07")
            AlttpText.Show("SECRET ESCAPE\nThe lamp lights the dark. Follow the tunnels north to Sanctuary.");
        else
        {
            // Standalone episodes skip the uncle and the house.
            if (!hero.CountInv("FighterSword") && !hero.CountInv("MasterSword"))
            {
                hero.GiveInventory("FighterSword", 1);
                hero.GiveInventory("AlttpLantern", 1);
                if (!(level.MapName ~== "MAP02"))
                {
                    hero.GiveInventory("ZeldaSafe", 1);
                    hero.GiveInventory("AlttpBombWeapon", 1);
                    hero.GiveInventory("AlttpBombAmmo", 10);
                    let lp = LinkPlayer(hero);
                    if (lp) lp.AddHeartContainer();
                }
            }
            if (hero.player && (!hero.player.ReadyWeapon || !(hero.player.ReadyWeapon is "AlttpSwordBase")))
            {
                let blade = Weapon(hero.FindInventory(hero.CountInv("MasterSword") ? "MasterSword" : "FighterSword"));
                if (blade && level.maptime == 0) hero.player.PendingWeapon = blade;
            }
            if (level.MapName ~== "MAP02")
                AlttpText.Show("HYRULE CASTLE\nTake either side passage north to the dungeon stairs.");
            else if (level.MapName ~== "MAP03")
                AlttpText.Show("EASTERN PALACE\nFind the Big Key, claim the Bow, and defeat the Armos Knights.");
            else if (level.MapName ~== "MAP04")
                AlttpText.Show("THE DARK WORLD\nClimb the Pyramid of Power.");
        }
    }
}
