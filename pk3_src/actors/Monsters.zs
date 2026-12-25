// ALttP enemies. Health, contact damage and prize packs come from the ROM's
// sprite tables (0x8DB173, 0x8DB266, 0x8DB632). Eight points equal one heart.

class AlttpMonster : Actor abstract
{
    int StunTics;
    bool Sleeping;          // waiting for a later part of the story
    int ContactDamage;
    int PrizePack;          // 1-7, 0 drops nothing
    bool BoomerangKills;

    property ContactDamage: ContactDamage;
    property PrizePack: PrizePack;
    property BoomerangKills: BoomerangKills;

    Default
    {
        Monster;
        +FLOORCLIP
        +NOBLOOD
        +DONTGIB
        PainChance 256;
        PainSound "alttp/enemy_hit";
        DeathSound "alttp/enemy_die";
        MaxStepHeight 24;
        MaxDropOffHeight 24;
        AlttpMonster.ContactDamage 2;
    }

    void StunMonster(int tics)
    {
        if (health <= 0) return;
        StunTics = tics;
        A_StartSound("alttp/stun", CHAN_VOICE);
        vel = (0, 0, 0);
    }

    void SetSleeping(bool asleep)
    {
        if (Sleeping == asleep || health <= 0) return;
        Sleeping = asleep;
        bInvisible = asleep;
        bSolid = !asleep;
        bShootable = !asleep;
    }

    override void Tick()
    {
        if (Sleeping) return;
        if (StunTics > 0 && health > 0)
        {
            // Stunned enemies freeze, then shake just before they recover.
            StunTics--;
            WorldOffset.x = StunTics < 24 && StunTics > 0 ? (StunTics % 4 < 2 ? 1.5 : -1.5) : 0;
            return;
        }
        Super.Tick();
        if (health > 0 && ContactDamage > 0 && !isFrozen()) TouchPlayer();
    }

    // In ALttP walking into an enemy hurts.
    void TouchPlayer()
    {
        let hero = players[0].mo;
        if (!hero || hero.health <= 0) return;
        double reach = radius + hero.radius + 4;
        if (abs(hero.pos.x - pos.x) > reach || abs(hero.pos.y - pos.y) > reach) return;
        if (hero.pos.z > pos.z + height || pos.z > hero.pos.z + hero.height) return;
        hero.DamageMobj(self, self, ContactDamage, 'Touch');
    }

    override int DamageMobj(Actor inflictor, Actor source, int damage, Name mod, int flags, double angle)
    {
        // Every hit in ALttP knocks an ordinary enemy back.
        int dealt = Super.DamageMobj(inflictor, source, damage, mod, flags | DMG_THRUSTLESS, angle);
        if (dealt > 0 && health > 0 && source && !bBoss && !bDontThrust)
            vel.xy += (pos.xy - source.pos.xy).Unit() * 11;
        return dealt;
    }

    override void Die(Actor source, Actor inflictor, int dmgflags, Name MeansOfDeath)
    {
        StunTics = 0;
        if (tid == 301)
        {
            Spawn("AlttpSmallKey", pos);
            A_StartSound("alttp/key", CHAN_ITEM);
        }
        else DropAlttpLoot();
        Super.Die(source, inflictor, dmgflags, MeansOfDeath);
    }

    virtual void DropAlttpLoot()
    {
        let world = AlttpWorldHandler(EventHandler.Find("AlttpWorldHandler"));
        if (!world || PrizePack < 1) return;
        class<Actor> prize = world.NextPrize(PrizePack);
        if (prize) A_SpawnItemEx(prize, 0, 0, 10, 0, 0, 3);
    }

    States
    {
        Death:
            ZEXP A 3 Bright A_Scream();
            ZEXP B 3 Bright A_NoBlocking();
            ZEXP CD 3 Bright;
            Stop;
    }
}

// --- Hyrule Castle soldiers ---

class GreenSoldier : AlttpMonster
{
    Default
    {
        Health 4;
        Radius 18;
        Height 52;
        Speed 10;
        Scale 0.5;
        MeleeRange 56;
        AlttpMonster.ContactDamage 4;
        AlttpMonster.PrizePack 1;
        Tag "Green Soldier";
    }

    States
    {
        Spawn:
            GRSD A 10 A_Look();
            Loop;
        See:
            GRSD AABB 3 A_Chase();
            Loop;
        Melee:
            GRSD C 8 A_FaceTarget();
            GRSD A 6 A_CustomMeleeAttack(4, "alttp/sword_slash", "alttp/sword_slash");
            Goto See;
        Pain:
            GRSD A 6 A_Pain();
            Goto See;
    }
}

class BlueSoldier : GreenSoldier
{
    Default
    {
        Health 6;
        Speed 12;
        Tag "Blue Soldier";
    }

    States
    {
        Spawn:
            BLSD A 10 A_Look();
            Loop;
        See:
            BLSD AABB 3 A_Chase();
            Loop;
        Melee:
            BLSD C 7 A_FaceTarget();
            BLSD A 6 A_CustomMeleeAttack(4, "alttp/sword_slash", "alttp/sword_slash");
            Goto See;
        Pain:
            BLSD A 6 A_Pain();
            Goto See;
    }
}

class RedSpearSoldier : GreenSoldier
{
    Default
    {
        Health 8;
        Speed 13;
        MeleeRange 72;
        AlttpMonster.ContactDamage 8;
        Tag "Red Spear Soldier";
    }

    States
    {
        Spawn:
            RDSD A 10 A_Look();
            Loop;
        See:
            RDSD AABB 3 A_Chase();
            Loop;
        Melee:
            RDSD C 7 A_FaceTarget();
            RDSD A 6 A_CustomMeleeAttack(8, "alttp/sword_slash", "alttp/sword_slash");
            Goto See;
        Pain:
            RDSD A 6 A_Pain();
            Goto See;
    }
}

// Before Zelda is safe, guards block the roads and send Link home.
class RoadGuard : GreenSoldier
{
    Default
    {
        -COUNTKILL
        -SHOOTABLE
        +USESPECIAL
        AlttpMonster.ContactDamage 0;
        Tag "Guard";
    }

    override bool Used(Actor user)
    {
        A_StartSound("alttp/text", CHAN_VOICE);
        AlttpText.Show("Guard: No one passes tonight. Go back home, kid.");
        return true;
    }

    States
    {
        Spawn:
            GRSD A 10 A_FaceTracer();
            Loop;
    }

    override void PostBeginPlay()
    {
        Super.PostBeginPlay();
        tracer = players[0].mo;
    }
}

// --- Overworld monsters ---

class OctorokRock : Actor
{
    Default
    {
        Radius 6;
        Height 8;
        Speed 14;
        DamageFunction (4);
        Projectile;
    }

    States
    {
        Spawn:
            ROCK A -1;
            Stop;
        Death:
            TNT1 A 1;
            Stop;
    }
}

class AlttpOctorok : AlttpMonster
{
    Default
    {
        Health 2;
        Radius 16;
        Height 36;
        Speed 5;
        AlttpMonster.ContactDamage 4;
        AlttpMonster.PrizePack 2;
        Tag "Octorok";
    }

    States
    {
        Spawn:
            OCTO AB 12 A_Look();
            Loop;
        See:
            OCTO AABB 6 A_Chase();
            Loop;
        Missile:
            OCTO A 14 A_FaceTarget();
            OCTO B 8 A_SpawnProjectile("OctorokRock", 18, 0, 0);
            Goto See;
        Pain:
            OCTO A 6 A_Pain();
            Goto See;
    }
}

class MoblinSpear : OctorokRock
{
    Default
    {
        Speed 18;
        DamageFunction (8);
    }

    States
    {
        Spawn:
            SPRP A -1;
            Stop;
    }
}

class AlttpMoblin : AlttpMonster
{
    Default
    {
        Health 4;
        Radius 18;
        Height 52;
        Speed 10;
        Scale 0.5;
        AlttpMonster.ContactDamage 16;
        AlttpMonster.PrizePack 1;
        Tag "Moblin";
    }

    States
    {
        Spawn:
            MOBL A 10 A_Look();
            Loop;
        See:
            MOBL AABB 3 A_Chase();
            Loop;
        Missile:
            MOBL B 12 A_FaceTarget();
            MOBL A 8 A_SpawnProjectile("MoblinSpear", 30, 0, 0);
            Goto See;
        Pain:
            MOBL A 6 A_Pain();
            Goto See;
    }
}

class AlttpTektite : AlttpMonster
{
    Default
    {
        Health 8;
        Radius 16;
        Height 36;
        Speed 10;
        AlttpMonster.ContactDamage 16;
        AlttpMonster.PrizePack 2;
        Tag "Tektite";
    }

    States
    {
        Spawn:
            TEKT A 10 A_Look();
            Loop;
        See:
            // Rest, then leap toward Link.
            TEKT A 14 A_FaceTarget();
            TEKT B 1 { if (target) { Thrust(9, AngleTo(target)); vel.z = 9; } }
            TEKT B 22;
            TEKT A 4 A_Chase();
            Loop;
        Pain:
            TEKT A 6 A_Pain();
            Goto See;
    }
}

// --- Dungeon monsters ---

class AlttpKeese : AlttpMonster
{
    Default
    {
        Health 1;
        Radius 14;
        Height 28;
        Speed 9;
        +FLOAT
        +NOGRAVITY
        +DONTTHRUST
        AlttpMonster.PrizePack 1;
        AlttpMonster.BoomerangKills true;
        Tag "Keese";
    }

    States
    {
        Spawn:
            KEES B 8 A_Look();
            Loop;
        See:
            // Flutter in erratic bursts, then rest.
            KEES ABABABAB 3 { A_Chase(null, null); if (Random(0, 2) == 0) A_Wander(); }
            KEES B 10 A_JumpIf(Random(0, 1), "See");
            Loop;
        Pain:
            KEES A 4 A_Pain();
            Goto See;
    }
}

class AlttpRat : AlttpMonster
{
    Default
    {
        Health 2;
        Radius 14;
        Height 28;
        Speed 9;
        AlttpMonster.PrizePack 2;
        Tag "Rat";
    }

    States
    {
        Spawn:
            RATS A 10 A_Look();
            Loop;
        See:
            RATS ABABABAB 3 { if (Random(0, 3)) A_Wander(); else A_Chase(null, null); }
            RATS A 14;
            Loop;
        Pain:
            RATS A 6 A_Pain();
            Goto See;
    }
}

class AlttpRope : AlttpMonster
{
    Default
    {
        Health 4;
        Radius 14;
        Height 32;
        Speed 5;
        AlttpMonster.ContactDamage 4;
        AlttpMonster.PrizePack 1;
        Tag "Rope";
    }

    States
    {
        Spawn:
            ROPE AB 8 A_Look();
            Loop;
        See:
            // Slither about, but charge once Link is in line.
            ROPE AABB 4 A_Chase();
            ROPE A 0 A_JumpIfTargetInLOS("Charge", 30, JLOSF_DEADNOJUMP, 512);
            Loop;
        Charge:
            ROPE ABABABAB 2 { A_FaceTarget(); A_Recoil(-2.5); }
            ROPE A 12;
            Goto See;
        Pain:
            ROPE A 6 A_Pain();
            Goto See;
    }
}

class AlttpStalfos : AlttpMonster
{
    Default
    {
        Health 4;
        Radius 18;
        Height 52;
        Speed 10;
        Scale 0.5;
        AlttpMonster.ContactDamage 4;
        AlttpMonster.PrizePack 6;
        Tag "Stalfos";
    }

    int LeapDelay;

    // Stalfos hop away when Link swings at them.
    override void Tick()
    {
        Super.Tick();
        if (LeapDelay > 0) { LeapDelay--; return; }
        let hero = players[0].mo;
        if (health <= 0 || StunTics > 0 || !target || !hero || Distance2D(hero) > 150) return;
        if (!(hero.player.cmd.buttons & BT_ATTACK) || !CheckSight(hero)) return;
        LeapDelay = 50;
        if (pos.z <= floorz && Random(0, 1))
        {
            vel.xy = (pos.xy - hero.pos.xy).Unit() * 9;
            vel.z = 7;
        }
    }

    States
    {
        Spawn:
            STLF A 10 A_Look();
            Loop;
        See:
            STLF AABB 3 A_Chase();
            Loop;
        Pain:
            STLF A 6 A_Pain();
            Goto See;
    }
}

class AlttpPopo : AlttpMonster
{
    Default
    {
        Health 2;
        Radius 14;
        Height 30;
        Speed 3;
        AlttpMonster.ContactDamage 4;
        AlttpMonster.PrizePack 2;
        Tag "Popo";
    }

    States
    {
        Spawn:
            POPO AB 10 A_Look();
            Loop;
        See:
            POPO AABB 6 A_Chase();
            Loop;
        Pain:
            POPO A 6 A_Pain();
            Goto See;
    }
}

// Eyegores sleep until Link is close. Their eye is shut, and they shrug off
// every hit, unless they are walking.
class AlttpEyegore : AlttpMonster
{
    bool EyeOpen;
    bool ArrowsOnly;
    property ArrowsOnly: ArrowsOnly;

    Default
    {
        Health 16;
        Radius 24;
        Height 60;
        Speed 6;
        Mass 1000;
        +DONTTHRUST
        AlttpMonster.ContactDamage 8;
        AlttpMonster.PrizePack 5;
        Tag "Green Eyegore";
    }

    override int DamageMobj(Actor inflictor, Actor source, int damage, Name mod, int flags, double angle)
    {
        if (!EyeOpen || (ArrowsOnly && mod != 'Arrow'))
        {
            A_StartSound("alttp/stun", CHAN_BODY);
            return 0;
        }
        return Super.DamageMobj(inflictor, source, damage, mod, flags, angle);
    }

    States
    {
        Spawn:
            EYEG A 10 { EyeOpen = false; A_LookEx(LOF_NOSOUNDCHECK, 0, 220); }
            Loop;
        See:
            EYEG A 12 A_FaceTarget();
            EYEG B 0 { EyeOpen = true; }
            EYEG BBBBBBBBBBBBBBBBBBBB 5 A_Chase(null, null);
            EYEG A 45 { EyeOpen = false; }
            Loop;
        Pain:
            EYEG B 6 A_Pain();
            EYEG BBBBBBBBBB 5 A_Chase(null, null);
            Goto See;
    }
}

class AlttpRedEyegore : AlttpEyegore
{
    Default
    {
        Health 8;
        AlttpEyegore.ArrowsOnly true;
        Tag "Red Eyegore";
    }

    States
    {
        Spawn:
            EYER A 10 { EyeOpen = false; A_LookEx(LOF_NOSOUNDCHECK, 0, 220); }
            Loop;
        See:
            EYER A 12 A_FaceTarget();
            EYER B 0 { EyeOpen = true; }
            EYER BBBBBBBBBBBBBBBBBBBB 5 A_Chase(null, null);
            EYER A 45 { EyeOpen = false; }
            Loop;
        Pain:
            EYER B 6 A_Pain();
            EYER BBBBBBBBBB 5 A_Chase(null, null);
            Goto See;
    }
}

// Bounces around the room forever and drains magic.
class AlttpAntifairy : AlttpMonster
{
    Default
    {
        Health 1;
        Radius 14;
        Height 28;
        Speed 6;
        +NOGRAVITY
        +DONTTHRUST
        -COUNTKILL
        -SHOOTABLE
        -SOLID
        +BRIGHT
        AlttpMonster.ContactDamage 8;
        Tag "Antifairy";
    }

    override void PostBeginPlay()
    {
        Super.PostBeginPlay();
        SetZ(floorz + 24);
        vel.xy = (RandomPick(-4, 4), RandomPick(-4, 4));
    }

    override void Tick()
    {
        Vector2 going = vel.xy;
        Super.Tick();
        // Reflect off whichever axis was stopped.
        if (vel.x == 0) going.x = -going.x;
        if (vel.y == 0) going.y = -going.y;
        vel = (going.x, going.y, 0);
    }

    States
    {
        Spawn:
            ANTI AB 3 Bright;
            Loop;
    }
}

// --- Bosses ---

class BallChainMace : Actor
{
    Default
    {
        Radius 10;
        Height 10;
        Speed 20;
        DamageFunction (8);
        Projectile;
    }

    // The ball flies out on its chain and is hauled back.
    override void Tick()
    {
        Super.Tick();
        if (!target || target.health <= 0) { Destroy(); return; }
        if (GetAge() < 11) return;
        Vector3 home = target.pos + (0, 0, 32) - pos;
        if (home.Length() < 30) { Destroy(); return; }
        vel = home.Unit() * 18;
    }

    States
    {
        Spawn:
            MACE A 4;
            Loop;
        Death:
            MACE A 4;
            Stop;
    }
}

class BallChainTrooper : AlttpMonster
{
    Default
    {
        Health 16;
        Radius 24;
        Height 68;
        Speed 5;
        Scale 0.5;
        +BOSS
        +DONTTHRUST
        AlttpMonster.ContactDamage 8;
        Tag "Ball-and-Chain Trooper";
    }

    override void DropAlttpLoot()
    {
        if (!(level.MapName ~== "MAP02")) return;
        Spawn("CastleBigKey", pos);
        AlttpText.Show("The Big Key! Pick it up to open Zelda's cell.");
    }

    States
    {
        Spawn:
            BCTR A 10 A_Look();
            Loop;
        See:
            BCTR AABB 6 A_Chase("Missile", "Missile");
            Loop;
        Missile:
            BCTR ABAB 5 A_FaceTarget();
            BCTR B 24 A_SpawnProjectile("BallChainMace", 36, 0, 0);
            BCTR A 8;
            Goto See;
        Pain:
            BCTR A 5 A_Pain();
            Goto See;
    }
}

// Six Armos Knights. The last one stomps after Link.
class ArmosKnightBoss : AlttpMonster
{
    Default
    {
        Health 48;
        Radius 30;
        Height 80;
        Speed 9;
        PainChance 0;
        +BOSS
        +DONTTHRUST
        PainSound "alttp/boss_hit";
        AlttpMonster.ContactDamage 4;
        Tag "Armos Knight";
    }

    int Remaining()
    {
        int n = 0;
        ThinkerIterator it = ThinkerIterator.Create("ArmosKnightBoss");
        ArmosKnightBoss k;
        while (k = ArmosKnightBoss(it.Next())) if (k.health > 0) n++;
        return n;
    }

    override int DamageMobj(Actor inflictor, Actor source, int damage, Name mod, int flags, double angle)
    {
        if (mod == 'Arrow') damage = 16;    // three arrows each, as in the ROM
        int dealt = Super.DamageMobj(inflictor, source, damage, mod, flags, angle);
        if (dealt > 0) A_StartSound("alttp/boss_hit", CHAN_BODY);
        return dealt;
    }

    override void DropAlttpLoot()
    {
        if (Remaining() > 0) return;
        Spawn("AlttpHeartContainer", pos + (0, 0, 8));
        A_StartSound("alttp/secret", CHAN_AUTO, attenuation: ATTN_NONE);
        S_ChangeMusic("M_DUNG");
    }

    States
    {
        Spawn:
            ARMS A 10 A_Look();
            Loop;
        See:
            ARMS A 0 { S_ChangeMusic("M_BOSS"); }
        Hop:
            ARMS A 8 A_Chase(null, null);
            ARMS B 1
            {
                A_FaceTarget();
                bool enraged = Remaining() == 1;
                Thrust(enraged ? 11 : 6, angle);
                vel.z = enraged ? 11 : 6;
                if (enraged) bBRIGHT = true;
            }
            ARMS B 16;
            ARMS A 1 A_StartSound("alttp/bomb_drop", CHAN_BODY);
            Loop;
        Death:
            ZEXP A 5 Bright A_Scream();
            ZBLA A 5 Bright;
            ZBLA B 5 Bright;
            ZBLA C 5 Bright A_NoBlocking();
            Stop;
    }
}
