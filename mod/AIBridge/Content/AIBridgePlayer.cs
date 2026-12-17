using Terraria;
using Terraria.ModLoader;

namespace AIBridge.Content
{
    // Применяет команды агента к игроку.
    // Раскладка битов — docs/action_contract_v1.md
    public class AIBridgePlayer : ModPlayer
    {
        public static int Controls;   // маска удерживаемых флагов
        public static bool Override;  // true — рулит агент, false — человек

        private int _t;

        // ВРЕМЕННЫЙ самотест. Позже заменится командами из сети.
        public override void PreUpdate()
        {
            if (Main.myPlayer != Player.whoAmI) return;

            _t++;
            if (_t == 60)  { Override = true; Controls = 1 << 1; Main.NewText("AIBridge: иду вправо"); }
            if (_t == 240) { Controls = 0;                       Main.NewText("AIBridge: стоп"); }
            if (_t == 300) { Controls = 1 << 4;                  Main.NewText("AIBridge: прыжок"); }
            if (_t == 312) { Controls = 0; Override = false;     Main.NewText("AIBridge: тест завершён, управление твоё"); }
        }

        public override void SetControls()
        {
            if (!Override) return;

            int c = Controls;
            Player.controlLeft    = (c & (1 << 0)) != 0;
            Player.controlRight   = (c & (1 << 1)) != 0;
            Player.controlUp      = (c & (1 << 2)) != 0;
            Player.controlDown    = (c & (1 << 3)) != 0;
            Player.controlJump    = (c & (1 << 4)) != 0;
            Player.releaseJump    = (c & (1 << 4)) == 0;
            Player.controlUseItem = (c & (1 << 5)) != 0;
            Player.controlUseTile = (c & (1 << 6)) != 0;
            Player.controlHook    = (c & (1 << 7)) != 0;
        }
    }
}