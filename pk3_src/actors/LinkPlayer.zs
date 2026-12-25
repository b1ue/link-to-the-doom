// Link Player Class (A Link to the Past FPS Hero)

class LinkLanternLight : Actor
{
    Default
    {
        +NOBLOCKMAP
        +NOGRAVITY
        +NOINTERACTION
        +DONTSPLASH
    }

    States
    {
        Spawn:
            TNT1 A 2;
            Stop;
    }
}

class LinkPlayer : DoomPlayer
{
    int DamageCooldown;
    Vector3 SafePos;        // last solid ground, used after falling into a pit

    Default
    {
        Player.DisplayName "Link";
        Player.SoundClass "LinkPlayer";
        Health 24;                  // 3 hearts, 8 points each
        Player.MaxHealth 24;
        Player.ForwardMove 0.95, 1.35;
        Player.SideMove 0.90, 1.25;
        Player.JumpZ 0;
        Player.ViewHeight 42;
        Player.AttackZOffset 12;

        Player.StartItem "AlttpMagic", 128;

        Player.WeaponSlot 1, "FighterSword", "MasterSword";
        Player.WeaponSlot 2, "AlttpLantern";
        Player.WeaponSlot 3, "AlttpBow";
        Player.WeaponSlot 4, "AlttpBoomerang";
        Player.WeaponSlot 5, "AlttpBombWeapon";

        +NOBLOOD
    }

    void SyncMaxHealth()
    {
        MaxHealth = Min(160, 24 + CountInv("AlttpHeartContainerCount") * 8);
    }

    void AddHeartContainer()
    {
        GiveInventory("AlttpHeartContainerCount", 1);
        SyncMaxHealth();
        A_SetHealth(MaxHealth);
    }

    override void PostBeginPlay()
    {
        Super.PostBeginPlay();
        SafePos = pos;
        SyncMaxHealth();
    }

    // The shield stops rocks, spears and arrows while Link faces them and
    // is not swinging or shooting.
    bool ShieldBlocks(Actor missile)
    {
        if (!missile || !missile.bMissile || missile is "BallChainMace" || !player) return false;
        if (!CountInv("FighterSword") && !CountInv("MasterSword")) return false;
        if (player.cmd.buttons & (BT_ATTACK | BT_ALTATTACK)) return false;
        return AbsAngle(angle, AngleTo(missile)) < 50;
    }

    override int DamageMobj(Actor inflictor, Actor source, int damage, Name mod, int flags, double angle)
    {
        if (damage < TELEFRAG_DAMAGE)
        {
            if (DamageCooldown > 0) return 0;
            if (ShieldBlocks(inflictor))
            {
                A_StartSound("alttp/stun", CHAN_ITEM);
                return 0;
            }
            if (mod == 'Bomb') damage = 8;
        }
        int dealt = Super.DamageMobj(inflictor, source, damage, mod, flags | DMG_THRUSTLESS, angle);
        if (dealt > 0)
        {
            DamageCooldown = 35;
            if (inflictor && health > 0)
                vel.xy += (pos.xy - inflictor.pos.xy).Unit() * 9;
        }
        return dealt;
    }

    // Falling costs a heart and returns Link to where he stood.
    void CheckPit()
    {
        if (floorz > -90)
        {
            if (pos.z <= floorz && floorz > -30) SafePos = pos;
            return;
        }
        if (pos.z > floorz) return;
        A_StartSound("alttp/fall", CHAN_BODY);
        vel = (0, 0, 0);
        Teleport((SafePos.x, SafePos.y, ONFLOORZ), angle, TF_NOFOG | TF_TELEFRAG);
        DamageCooldown = 0;
        DamageMobj(null, null, 8, 'Falling');
    }

    override void Tick()
    {
        Super.Tick();
        if (!player || player.mo != self || health <= 0) return;

        if (DamageCooldown > 0)
        {
            DamageCooldown--;
            A_SetRenderStyle(DamageCooldown % 4 > 1 ? 0.3 : 1.0, STYLE_Translucent);
            if (DamageCooldown == 0) A_SetRenderStyle(1.0, STYLE_Normal);
        }
        CheckPit();

        if (health <= 8 && level.maptime % 35 == 0)
            A_StartSound("alttp/low_life", CHAN_5, CHANF_LOCAL, 0.6);

        // Owning the lamp is enough to light a dark room.
        bool holding = player.ReadyWeapon && player.ReadyWeapon is "AlttpLantern";
        if (holding || (CountInv("AlttpLantern") && cursector.lightlevel < 110))
            Spawn("LinkLanternLight", pos + (0, 0, 24));
    }
}
