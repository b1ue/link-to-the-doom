// Classic ALttP First-Person HUD & Pause Inventory Screen (GZDoom 4.7.1 BaseStatusBar)

class AlttpHud : BaseStatusBar
{
    HUDFont smallFont;
    HUDFont textFont;

    override void Init()
    {
        Super.Init();
        SetSize(0, 320, 200);
        Font fnt = "CONFONT";
        smallFont = HUDFont.Create(fnt);
        Font dialogue = "alttp";
        textFont = HUDFont.Create(dialogue);
    }

    override void Draw(int state, double TicFrac)
    {
        Super.Draw(state, TicFrac);
        if (!CPlayer || !CPlayer.mo) return;
        if (automapactive) return;

        BeginHUD(1.0, false, 256, 224);
        DrawAlttpTopBar();
        DrawMessage();
    }

    // Dialogue appears in ALttP's framed box at the foot of the screen.
    void DrawMessage()
    {
        let world = AlttpWorldHandler(EventHandler.Find("AlttpWorldHandler"));
        if (!world || world.MessageTics <= 0) return;
        BrokenLines lines = textFont.mFont.BreakLines(world.Message, 190);
        int h = lines.Count() * 16 + 10;
        int top = -h - 12;
        int flags = DI_SCREEN_CENTER_BOTTOM;
        Fill(Color(255, 255, 255, 255), -105, top, 210, h, flags);
        Fill(Color(255, 80, 96, 176), -104, top + 1, 208, h - 2, flags);
        Fill(Color(255, 16, 16, 48), -103, top + 2, 206, h - 4, flags);
        for (int i = 0; i < lines.Count(); i++)
            DrawString(textFont, lines.StringAt(i), (-96, top + 5 + i * 16), flags | DI_TEXT_ALIGN_LEFT);
    }

    void DrawNumber(int value, int digits, Vector2 at)
    {
        String text = String.Format("%0*d", digits, value);
        for (int i = 0; i < digits; i++)
            DrawImage("HUDNUM" .. text.Mid(i, 1), at + (i * 8, 0), DI_SCREEN_LEFT_TOP | DI_ITEM_LEFT_TOP);
    }

    // Laid out like the SNES HUD, one unit per SNES pixel.
    void DrawAlttpTopBar()
    {
        let mo = CPlayer.mo;
        int topLeft = DI_SCREEN_LEFT_TOP | DI_ITEM_LEFT_TOP;

        DrawImage("HUDFRAME", (8, 6), topLeft);
        int fill = Clamp(mo.CountInv("AlttpMagic"), 0, 128) * 32 / 128;
        if (fill > 0)
        {
            Fill(Color(255, 33, 198, 41), 16, 14 + 32 - fill, 8, fill, DI_SCREEN_LEFT_TOP);
            Fill(Color(255, 255, 255, 255), 17, 14 + 32 - fill, 6, 1, DI_SCREEN_LEFT_TOP);
        }

        if (CPlayer.ReadyWeapon)
        {
            String icon = "ICOSWD1";
            Name held = CPlayer.ReadyWeapon.GetClassName();
            if (held == 'MasterSword') icon = "ICOSWD2";
            else if (held == 'AlttpLantern') icon = "ICOLAMP";
            else if (held == 'AlttpBow') icon = "ICOBOW";
            else if (held == 'AlttpBoomerang') icon = "ICOBOOM";
            else if (held == 'AlttpBombWeapon') icon = "ICOBOMB";
            DrawImage(icon, (30, 13), topLeft);
        }

        DrawImage("ICNRUP", (76, 8), topLeft);
        DrawNumber(mo.CountInv("AlttpRupee"), 3, (68, 17));
        DrawImage("ICNBMB", (100, 8), topLeft);
        DrawNumber(mo.CountInv("AlttpBombAmmo"), 2, (100, 17));
        DrawImage("ICNARW", (124, 8), topLeft);
        DrawNumber(mo.CountInv("AlttpArrowAmmo"), 2, (124, 17));
        DrawImage("ICNKEY", (148, 8), topLeft);
        DrawNumber(mo.CountInv("AlttpSmallKey"), 1, (148, 17));

        // Ten hearts per row. ALttP rounds up to half hearts.
        int topRight = DI_SCREEN_RIGHT_TOP | DI_ITEM_LEFT_TOP;
        DrawImage("HUDLIFE", (-72, 8), topRight);
        int hearts = Clamp(mo.GetMaxHealth(true) / 8, 1, 20);
        for (int i = 0; i < hearts; i++)
        {
            int left = Max(0, mo.Health) - i * 8;
            String img = left > 4 ? "HRFULL" : left > 0 ? "HRHALF" : "HREMPT";
            DrawImage(img, (-88 + i % 10 * 8, 17 + i / 10 * 8), topRight);
        }

        // Quest reminder and pendants
        string quest = "";
        if (mo.CountInv("CastleBigKey")) quest = "Big Key - open the cell";
        else if (mo.CountInv("ZeldaRescued") && !mo.CountInv("ZeldaSafe"))
            quest = level.MapName ~== "MAP02" ? "Zelda - back to the throne" : "Zelda - reach Sanctuary";
        if (quest != "")
            DrawString(textFont, quest, (-6, -23), DI_SCREEN_RIGHT_BOTTOM | DI_TEXT_ALIGN_RIGHT, Font.CR_UNTRANSLATED);
        int pend = mo.CountInv("AlttpPendantCount");
        if (pend > 0)
        {
            DrawString(smallFont, String.Format("Pendants: %d/3", pend), (-6, -12), DI_SCREEN_RIGHT_BOTTOM | DI_TEXT_ALIGN_RIGHT, Font.CR_GREEN);
        }
    }

    override bool DrawPaused(int player)
    {
        if (!CPlayer || !CPlayer.mo) return false;
        let mo = CPlayer.mo;

        BeginHUD(1.0, false, 320, 200);
        Fill(Color(210, 12, 16, 36), 36, 42, 248, 124, DI_SCREEN_CENTER);
        DrawString(smallFont, "A LINK TO THE PAST - EQUIPMENT", (160, 48), DI_SCREEN_CENTER | DI_TEXT_ALIGN_CENTER, Font.CR_GOLD);

        DrawString(smallFont, "[1] Sword: " .. (mo.CountInv("MasterSword") > 0 ? "Master Sword" : (mo.CountInv("FighterSword") ? "Fighter's Sword" : "None")), (50, 68), DI_SCREEN_CENTER | DI_TEXT_ALIGN_LEFT, Font.CR_WHITE);
        DrawString(smallFont, "[2] Lamp: " .. (mo.CountInv("AlttpLantern") > 0 ? "Equipped (Lights Dark Rooms)" : "None"), (50, 82), DI_SCREEN_CENTER | DI_TEXT_ALIGN_LEFT, Font.CR_WHITE);
        DrawString(smallFont, "[3] Bow: " .. (mo.CountInv("AlttpBow") > 0 ? "Hero's Bow" : "Find in Eastern Palace"), (50, 96), DI_SCREEN_CENTER | DI_TEXT_ALIGN_LEFT, Font.CR_WHITE);
        DrawString(smallFont, "[4] Boomerang: " .. (mo.CountInv("AlttpBoomerang") > 0 ? "Equipped (Stuns Enemies)" : "Find in Hyrule Castle"), (50, 110), DI_SCREEN_CENTER | DI_TEXT_ALIGN_LEFT, Font.CR_WHITE);
        DrawString(smallFont, "[5] Bombs: " .. String.Format("%d", mo.CountInv("AlttpBombAmmo")), (50, 124), DI_SCREEN_CENTER | DI_TEXT_ALIGN_LEFT, Font.CR_WHITE);
        DrawString(smallFont, "Controls: E=Open Chests/Doors/Portals  Hold attack=Spin  F1=Map", (160, 146), DI_SCREEN_CENTER | DI_TEXT_ALIGN_CENTER, Font.CR_YELLOW);
        return false;
    }
}
