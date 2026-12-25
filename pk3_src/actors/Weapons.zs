// ALttP First-Person Weapons: Fighter's Sword, Master Sword, Lantern, Bow, Boomerang, Bombs

class AlttpSwordBeam : Actor
{
    Default
    {
        Radius 10;
        Height 10;
        Speed 26;
        DamageFunction (2);
        DamageType "Sword";
        SeeSound "alttp/sword_beam";
        Projectile;
        +BRIGHT
        +BLOODLESSIMPACT
    }

    States
    {
        Spawn:
            SBMP AB 3 Bright;
            Loop;
        Death:
            SBMP B 4 Bright;
            Stop;
    }
}

// Tap to slash. Keep the button held and the blade charges; let go for a spin.
class AlttpSwordBase : Weapon abstract
{
    int SwingDamage;
    bool ShootsBeamAtFullHealth;
    int Charge;

    property SwingDamage: SwingDamage;
    property ShootsBeamAtFullHealth: ShootsBeamAtFullHealth;

    const CHARGE_TICS = 28;     // 48 frames at 60 Hz

    Default
    {
        Weapon.SlotNumber 1;
        Weapon.BobStyle "Smooth";
        Weapon.BobRangeX 0.5;
        Weapon.BobRangeY 0.5;
        Inventory.PickupSound "alttp/item_get";
        +WEAPON.MELEEWEAPON
        +WEAPON.NOALERT
        +WEAPON.NOAUTOAIM
    }

    action void A_LinkSwordReady()
    {
        invoker.Charge = 0;
        A_WeaponReady();
        if (player != null && player.FindPSprite(5) == null)
            A_Overlay(5, "ShieldIdle");
    }

    action void A_LinkSlash()
    {
        static const Sound swings[] = { "alttp/sword_slash", "alttp/sword_slash2", "alttp/sword_slash3" };
        A_StartSound(swings[Random(0, 2)], CHAN_WEAPON);
        // The swing covers an arc, so sweep it instead of striking a single line.
        A_SwordArc(invoker.SwingDamage, 100, 55);
        if (invoker.ShootsBeamAtFullHealth && health >= GetMaxHealth(true))
            A_FireProjectile("AlttpSwordBeam", 0, false, 0, 2);
    }

    action void A_SwordArc(int dmg, double reach, double halfArc)
    {
        Array<Actor> hits;
        BlockThingsIterator it = BlockThingsIterator.Create(self, reach + 48);
        while (it.Next())
        {
            Actor mo = it.thing;
            if (!mo || mo == self || !mo.bShootable || mo.health <= 0) continue;
            if (Distance2D(mo) - mo.radius > reach) continue;
            if (mo.pos.z > pos.z + height + 24 || mo.pos.z + mo.height < pos.z - 24) continue;
            if (halfArc < 180 && AbsAngle(angle, AngleTo(mo)) > halfArc) continue;
            if (!CheckSight(mo) || hits.Find(mo) != hits.Size()) continue;
            hits.Push(mo);
        }
        for (int i = 0; i < hits.Size(); i++)
            if (hits[i]) hits[i].DamageMobj(self, self, dmg, 'Sword');
    }

    // Returns the next state once the button is released.
    action State A_ChargeSword()
    {
        invoker.Charge++;
        if (invoker.Charge == CHARGE_TICS) A_StartSound("alttp/sword_charge", CHAN_WEAPON);
        if (player.cmd.buttons & (BT_ATTACK | BT_ALTATTACK)) return ResolveState(null);
        if (invoker.Charge >= CHARGE_TICS) return ResolveState("Spin");
        return ResolveState("Ready");
    }

    action void A_LinkSpinAttack()
    {
        A_StartSound("alttp/sword_spin", CHAN_WEAPON);
        A_SwordArc(invoker.SwingDamage * 2, 128, 180);
    }

    States
    {
        ShieldIdle:
            SHLD A 1;
            Loop;
    }
}

class FighterSword : AlttpSwordBase
{
    Default
    {
        Tag "Fighter's Sword";
        Weapon.SelectionOrder 200;
        Weapon.SlotPriority 0.5;
        AlttpSwordBase.SwingDamage 2;
        AlttpSwordBase.ShootsBeamAtFullHealth false;
        Inventory.PickupMessage "You got the Fighter's Sword and Shield!";
    }

    States
    {
        Spawn:
            ZSW1 A -1 Bright;
            Stop;
        Select:
            FSWD A 1 A_Raise(12);
            Loop;
        Deselect:
            TNT1 A 0 A_ClearOverlays(5, 5);
        Lowering:
            FSWD A 1 A_Lower(12);
            Loop;
        Ready:
            FSWD A 1 A_LinkSwordReady();
            Loop;
        Fire:
            TNT1 A 0 A_ClearOverlays(5, 5);
            FSWD B 1;
            FSWD C 4 A_LinkSlash();
            FSWD D 3;
        AltFire:
            FSWD A 1 A_ChargeSword();
            Wait;
        Spin:
            TNT1 A 0 A_ClearOverlays(5, 5);
            FSWD B 2;
            FSWD C 4 A_LinkSpinAttack();
            FSWD D 4;
            FSWD C 4;
            FSWD D 3;
            Goto Ready;
    }
}

class MasterSword : AlttpSwordBase
{
    Default
    {
        Tag "Master Sword";
        Weapon.SelectionOrder 100;
        Weapon.SlotPriority 1.0;
        AlttpSwordBase.SwingDamage 4;
        AlttpSwordBase.ShootsBeamAtFullHealth true;
        Inventory.PickupMessage "You got the Master Sword!";
    }

    States
    {
        Spawn:
            ZSW2 A -1 Bright;
            Stop;
        Select:
            MSWD A 1 A_Raise(12);
            Loop;
        Deselect:
            TNT1 A 0 A_ClearOverlays(5, 5);
        Lowering:
            MSWD A 1 A_Lower(12);
            Loop;
        Ready:
            MSWD A 1 A_LinkSwordReady();
            Loop;
        Fire:
            TNT1 A 0 A_ClearOverlays(5, 5);
            MSWD B 1;
            MSWD C 4 A_LinkSlash();
            MSWD D 3;
        AltFire:
            MSWD A 1 A_ChargeSword();
            Wait;
        Spin:
            TNT1 A 0 A_ClearOverlays(5, 5);
            MSWD B 2;
            MSWD C 4 A_LinkSpinAttack();
            MSWD D 4;
            MSWD C 4;
            MSWD D 3;
            Goto Ready;
    }
}

// --- ALttP Lantern (Dynamic Light + lights torches) ---

class AlttpFlameShot : Actor
{
    Default
    {
        Radius 10;
        Height 12;
        Speed 16;
        DamageFunction (0);         // the lamp lights torches, it is no weapon
        DamageType "Fire";
        SeeSound "alttp/lantern";
        Projectile;
        +BRIGHT
        +RIPPER
    }

    States
    {
        Spawn:
            ZFLM ABAB 4 Bright;
            Goto Death;
        Death:
            ZFLM AB 3 Bright;
            Stop;
    }
}

class AlttpLantern : Weapon
{
    Default
    {
        Tag "Lamp / Lantern";
        Weapon.SlotNumber 2;
        Weapon.SelectionOrder 400;
        Weapon.AmmoType "AlttpMagic";
        Weapon.AmmoUse 4;
        Inventory.PickupMessage "You got the Lamp! Hold to light dark rooms, Fire to ignite torches!";
        Inventory.PickupSound "alttp/item_get";
        +WEAPON.AMMO_OPTIONAL
        +WEAPON.NOALERT
    }

    States
    {
        Spawn:
            ZLNT A -1 Bright;
            Stop;
        Select:
            LANT A 1 A_Raise(12);
            Loop;
        Deselect:
            LANT A 1 A_Lower(12);
            Loop;
        Ready:
            LANT A 6 Bright A_WeaponReady();
            LANT B 6 Bright A_WeaponReady();
            Loop;
        Fire:
            TNT1 A 0 A_JumpIfNoAmmo("NoMagic");
            LANT C 4 Bright A_FireProjectile("AlttpFlameShot", 0, true, 4, 0);
            LANT B 6 Bright;
            Goto Ready;
        NoMagic:
            LANT A 6 Bright;
            Goto Ready;
    }
}

// --- Hero's Bow ---

class AlttpArrowProjectile : Actor
{
    Default
    {
        Radius 6;
        Height 6;
        Speed 40;
        DamageFunction (4);
        DamageType "Arrow";
        SeeSound "alttp/arrow";
        Projectile;
        +BLOODLESSIMPACT
    }

    States
    {
        Spawn:
            ZARW A -1;
            Stop;
        Death:
            ZARW A 12 A_StartSound("alttp/arrow_hit", CHAN_BODY);
            Stop;
    }
}

class AlttpBow : Weapon
{
    Default
    {
        Tag "Hero's Bow";
        Weapon.SlotNumber 3;
        Weapon.SelectionOrder 250;
        Weapon.AmmoType "AlttpArrowAmmo";
        Weapon.AmmoUse 1;
        Weapon.AmmoGive 0;
        Inventory.PickupMessage "You got the Hero's Bow! Press 3 to equip!";
        Inventory.PickupSound "alttp/item_get";
        +WEAPON.NOALERT
    }

    States
    {
        Spawn:
            ZBOW A -1 Bright;
            Stop;
        Select:
            HBOW A 1 A_Raise(12);
            Loop;
        Deselect:
            HBOW A 1 A_Lower(12);
            Loop;
        Ready:
            HBOW A 1 A_WeaponReady();
            Loop;
        Fire:
            HBOW B 3;
            HBOW C 4;
            HBOW D 6 A_FireProjectile("AlttpArrowProjectile", 0, true, 0, 2);
            HBOW A 4 A_ReFire();
            Goto Ready;
    }
}

// --- Boomerang (Stuns Enemies & Pulls Nearby Pickups!) ---

class AlttpBoomerangProjectile : Actor
{
    int FlightTics;
    bool Returning;

    Default
    {
        Radius 12;
        Height 12;
        Speed 24;
        DamageFunction (0);
        DamageType "Boomerang";
        Projectile;
        +RIPPER
        +BLOODLESSIMPACT
        +NOGRAVITY
    }

    // Weak enemies die outright, the rest freeze for 255 frames.
    override int SpecialMissileHit(Actor victim)
    {
        let mon = AlttpMonster(victim);
        if (!mon || mon.health <= 0) return victim == target ? 1 : -1;
        if (mon.BoomerangKills) mon.DamageMobj(self, target, mon.health, 'Boomerang');
        else if (!mon.bBoss && mon.StunTics < 130) mon.StunMonster(149);
        else if (mon.bBoss && !Returning) A_StartSound("alttp/stun", CHAN_ITEM);
        Returning = true;
        return 1;
    }

    override void Tick()
    {
        Super.Tick();
        if (isFrozen()) return;

        FlightTics++;
        if (FlightTics % 6 == 0)
        {
            A_StartSound("alttp/boomerang", CHAN_BODY, CHANF_DEFAULT, 0.7);
        }

        // Pull nearby loose rupees/hearts toward Link!
        if (target != null)
        {
            BlockThingsIterator it = BlockThingsIterator.Create(self, 72);
            while (it.Next())
            {
                Actor item = it.thing;
                if (item != null && (item is "AlttpHeart" || item is "AlttpRupeeGreen" || item is "AlttpRupeeBlue" || item is "AlttpRupeeRed" || item is "AlttpMagicJar" || item is "AlttpSmallKey" || item is "AlttpBombBundle" || item is "AlttpArrowBundle"))
                {
                    item.SetOrigin(target.pos + (0, 0, 8), true);
                }
            }
        }

        if (!Returning && FlightTics >= 16)
        {
            Returning = true;
        }
        if (Returning && target != null)
        {
            Vector3 toOwner = (target.pos + (0, 0, 32)) - pos;
            double dist = toOwner.Length();
            if (dist < 36.0 || FlightTics > 65)
            {
                Destroy();
                return;
            }
            vel = toOwner.Unit() * 24.0;
        }
    }

    States
    {
        Spawn:
            ZBMR ABCD 2 Bright;
            Loop;
        Death:
            TNT1 A 1;
            Stop;
    }
}

class AlttpBoomerang : Weapon
{
    Default
    {
        Tag "Boomerang";
        Weapon.SlotNumber 4;
        Weapon.SelectionOrder 350;
        Inventory.PickupMessage "You got the Boomerang! Stuns enemies & grabs distant loot!";
        Inventory.PickupSound "alttp/item_get";
        +WEAPON.NOALERT
    }

    States
    {
        Spawn:
            ZBMR A -1 Bright;
            Stop;
        Select:
            BOOM A 1 A_Raise(12);
            Loop;
        Deselect:
            BOOM A 1 A_Lower(12);
            Loop;
        Ready:
            BOOM A 1 A_WeaponReady();
            Loop;
        Fire:
            BOOM B 3;
            TNT1 A 4 A_FireProjectile("AlttpBoomerangProjectile", 0, false, 4, 2);
            TNT1 A 14;
            BOOM A 3;
            Goto Ready;
    }
}

// --- ALttP Bombs (Arcing Throw, Blinking Fuse, Blasts Cracked Walls & Enemies!) ---

class AlttpThrownBomb : Actor
{
    Default
    {
        Radius 10;
        Height 16;
        Speed 18;
        Gravity 0.55;
        DamageType "Bomb";
        BounceType "Doom";
        BounceFactor 0.45;
        Projectile;
        -NOGRAVITY
        +BOUNCEONFLOORS
        +BOUNCEONWALLS
    }

    States
    {
        Spawn:
            ZBMB A 8;
            ZBMB B 6;
            ZBMB A 6;
            ZBMB B 5;
            ZBMB A 4;
            ZBMB B 3;
            ZBMB A 3;
            ZBMB B 2;
            ZBMB A 2;
            ZBMB B 2;
            Goto Detonate;
        Death:
            ZBMB A 6;
            ZBMB B 5;
            ZBMB A 4;
            ZBMB B 3;
            ZBMB A 2;
            ZBMB B 2;
        Detonate:
            TNT1 A 0
            {
                bNOGRAVITY = true;
                vel = (0, 0, 0);
                A_StartSound("alttp/bomb_explode", CHAN_BODY);
                A_Explode(4, 128, XF_HURTSOURCE, true, 128, 0, 0, "BulletPuff", 'Bomb');
                // Specifically shatter nearby Cracked Walls!
                BlockThingsIterator it = BlockThingsIterator.Create(self, 168);
                while (it.Next())
                {
                    let cw = AlttpCrackedWall(it.thing);
                    if (cw != null && Distance3D(cw) <= 168)
                    {
                        cw.ShatterWall();
                    }
                }
            }
            ZBLA ABC 5 Bright;
            Stop;
    }
}

class AlttpBombWeapon : Weapon
{
    Default
    {
        Tag "Bombs";
        Weapon.SlotNumber 5;
        Weapon.SelectionOrder 300;
        Weapon.AmmoType "AlttpBombAmmo";
        Weapon.AmmoUse 1;
        Weapon.AmmoGive 0;
        Inventory.PickupMessage "You got Bombs! Press 5 to blast enemies & cracked walls!";
        Inventory.PickupSound "alttp/item_get";
        +WEAPON.NOALERT
    }

    States
    {
        Spawn:
            ZBMB A -1;
            Stop;
        Select:
            HBMB A 1 A_Raise(12);
            Loop;
        Deselect:
            HBMB A 1 A_Lower(12);
            Loop;
        Ready:
            HBMB A 8 A_WeaponReady();
            HBMB B 4 A_WeaponReady();
            Loop;
        Fire:
            HBMB B 3 A_StartSound("alttp/bomb_drop", CHAN_WEAPON);
            TNT1 A 8 A_FireProjectile("AlttpThrownBomb", 0, true, 0, 6, 0, -6);
            HBMB A 6;
            Goto Ready;
    }
}
