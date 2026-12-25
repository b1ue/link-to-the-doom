// ALttP Inventory Counters & World Pickups

class AlttpRupee : Inventory
{
    Default
    {
        Inventory.MaxAmount 999;
        Inventory.InterHubAmount 999;
        +INVENTORY.UNDROPPABLE
    }
}

class AlttpSmallKey : Inventory
{
    Default
    {
        Inventory.MaxAmount 9;
        Inventory.InterHubAmount 9;
        Inventory.PickupMessage "Got a Small Key!";
        Inventory.PickupSound "alttp/key";
        +INVENTORY.UNDROPPABLE
    }

    States
    {
        Spawn:
            ZKEY A -1 Bright;
            Stop;
    }
}

class CastleBigKey : AlttpSmallKey
{
    Default
    {
        Inventory.MaxAmount 1;
        Inventory.InterHubAmount 1;
        Inventory.PickupMessage "Big Key! Open the cell and speak to Zelda.";
        Inventory.PickupSound "alttp/item_get";
    }

    States
    {
        Spawn:
            ZBKY A -1 Bright;
            Stop;
    }
}

class EasternBigKey : CastleBigKey
{
    Default { Inventory.PickupMessage "Big Key! Now open the big chest."; }
}

class ZeldaRescued : Inventory
{
    Default
    {
        Inventory.MaxAmount 1;
        Inventory.InterHubAmount 1;
        +INVENTORY.UNDROPPABLE
    }
}

class ZeldaSafe : ZeldaRescued {}

class AlttpMagic : Ammo
{
    Default
    {
        Inventory.MaxAmount 128;
        Inventory.InterHubAmount 128;
    }
}

class AlttpBombAmmo : Ammo
{
    Default
    {
        Inventory.MaxAmount 10;
        Inventory.InterHubAmount 10;
    }
}

class AlttpArrowAmmo : Ammo
{
    Default
    {
        Inventory.MaxAmount 30;
        Inventory.InterHubAmount 30;
    }
}

class AlttpPendantCount : Inventory
{
    Default
    {
        Inventory.MaxAmount 3;
        Inventory.InterHubAmount 3;
        +INVENTORY.UNDROPPABLE
    }
}

class AlttpHeartContainerCount : Inventory
{
    Default
    {
        Inventory.MaxAmount 14;
        Inventory.InterHubAmount 14;
        +INVENTORY.UNDROPPABLE
    }
}

// --- World Pickups ---

class AlttpHeart : Health
{
    Default
    {
        Radius 14;
        Height 20;
        Inventory.Amount 8; // 1 full heart
        Inventory.PickupMessage "Recovered a Heart!";
        Inventory.PickupSound "alttp/heart";
        +FLOATBOB
    }

    States
    {
        Spawn:
            HRTS A -1 Bright;
            Stop;
    }
}

class AlttpHeartContainer : CustomInventory
{
    Default
    {
        Radius 16;
        Height 24;
        Inventory.PickupMessage "Got a Heart Container! Max life increased!";
        Inventory.PickupSound "alttp/item_get";
        +FLOATBOB
    }

    States
    {
        Spawn:
            HCNT A -1 Bright;
            Stop;
        Pickup:
            TNT1 A 0
            {
                let lp = LinkPlayer(self);
                if (lp != null)
                {
                    lp.AddHeartContainer();
                }
            }
            Stop;
    }
}

class AlttpRupeeGreen : CustomInventory
{
    Default
    {
        Radius 12;
        Height 20;
        Inventory.PickupMessage "+1 Rupee";
        Inventory.PickupSound "alttp/rupee";
        +FLOATBOB
    }

    States
    {
        Spawn:
            RUPE A -1 Bright;
            Stop;
        Pickup:
            TNT1 A 0 A_GiveInventory("AlttpRupee", 1);
            Stop;
    }
}

class AlttpRupeeBlue : CustomInventory
{
    Default
    {
        Radius 12;
        Height 20;
        Inventory.PickupMessage "+5 Rupees!";
        Inventory.PickupSound "alttp/rupee";
        +FLOATBOB
    }

    States
    {
        Spawn:
            RUPE B -1 Bright;
            Stop;
        Pickup:
            TNT1 A 0 A_GiveInventory("AlttpRupee", 5);
            Stop;
    }
}

class AlttpRupeeRed : CustomInventory
{
    Default
    {
        Radius 12;
        Height 20;
        Inventory.PickupMessage "+20 Rupees!";
        Inventory.PickupSound "alttp/rupee";
        +FLOATBOB
    }

    States
    {
        Spawn:
            RUPE C -1 Bright;
            Stop;
        Pickup:
            TNT1 A 0 A_GiveInventory("AlttpRupee", 20);
            Stop;
    }
}

class AlttpMagicJar : CustomInventory
{
    Default
    {
        Radius 12;
        Height 20;
        Inventory.PickupMessage "Restored Magic Power!";
        Inventory.PickupSound "alttp/heart";
        +FLOATBOB
    }

    States
    {
        Spawn:
            ZMAG A -1 Bright;
            Stop;
        Pickup:
            TNT1 A 0 A_GiveInventory("AlttpMagic", 16);
            Stop;
    }
}

class AlttpBombBundle : CustomInventory
{
    Default
    {
        Radius 14;
        Height 20;
        Inventory.PickupMessage "Got 4 Bombs!";
        Inventory.PickupSound "alttp/item_get";
        +FLOATBOB
    }

    States
    {
        Spawn:
            ZBMB A -1;
            Stop;
        Pickup:
            TNT1 A 0
            {
                A_GiveInventory("AlttpBombWeapon", 1);
                A_GiveInventory("AlttpBombAmmo", 4);
            }
            Stop;
    }
}

class AlttpArrowBundle : CustomInventory
{
    Default
    {
        Radius 14;
        Height 20;
        Inventory.PickupMessage "Got 10 Arrows!";
        Inventory.PickupSound "alttp/rupee";
        +FLOATBOB
    }

    States
    {
        Spawn:
            ZAPK A -1;
            Stop;
        Pickup:
            TNT1 A 0 A_GiveInventory("AlttpArrowAmmo", 10);
            Stop;
    }
}


// --- Prize pack variants ---

class AlttpBigMagicJar : AlttpMagicJar
{
    Default { Scale 1.4; }

    States
    {
        Pickup:
            TNT1 A 0 A_GiveInventory("AlttpMagic", 128);
            Stop;
    }
}

class AlttpBombSingle : AlttpBombBundle
{
    Default { Inventory.PickupMessage "Got a Bomb!"; }

    States
    {
        Pickup:
            TNT1 A 0 { A_GiveInventory("AlttpBombWeapon", 1); A_GiveInventory("AlttpBombAmmo", 1); }
            Stop;
    }
}

class AlttpBombEight : AlttpBombBundle
{
    Default { Inventory.PickupMessage "Got 8 Bombs!"; }

    States
    {
        Pickup:
            TNT1 A 0 { A_GiveInventory("AlttpBombWeapon", 1); A_GiveInventory("AlttpBombAmmo", 8); }
            Stop;
    }
}

class AlttpArrowFive : AlttpArrowBundle
{
    Default { Inventory.PickupMessage "Got 5 Arrows!"; }

    States
    {
        Pickup:
            TNT1 A 0 A_GiveInventory("AlttpArrowAmmo", 5);
            Stop;
    }
}

// A fairy restores seven hearts.
class AlttpFairy : AlttpHeart
{
    Default
    {
        Inventory.Amount 56;
        Inventory.PickupMessage "A fairy healed you!";
        +NOGRAVITY
    }

    States
    {
        Spawn:
            SBMP AB 4 Bright;
            Loop;
    }
}
