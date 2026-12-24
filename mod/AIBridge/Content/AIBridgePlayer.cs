using Terraria;
using Terraria.ModLoader;
using AIBridge.Bridge;

namespace AIBridge.Content
{
    public class AIBridgePlayer : ModPlayer
    {
        public static int Controls;
        public static bool Override;

        private bool _prevJump;

        public override void PreUpdate()
        {
            if (Main.myPlayer != Player.whoAmI) return;
            TcpBridge.Pump();
        }

        public override void PostUpdate()
        {
            if (Main.myPlayer != Player.whoAmI) return;
            TcpBridge.SetSnapshot(StateSnapshot.Capture(Player));
        }

        public override void SetControls()
        {
            if (!Override) { _prevJump = false; return; }

            int c = Controls;
            bool jump = (c & (1 << 4)) != 0;
            bool edge = jump && !_prevJump;

            Player.controlLeft    = (c & (1 << 0)) != 0;
            Player.controlRight   = (c & (1 << 1)) != 0;
            Player.controlUp      = (c & (1 << 2)) != 0;
            Player.controlDown    = (c & (1 << 3)) != 0;
            Player.controlUseItem = (c & (1 << 5)) != 0;
            Player.controlUseTile = (c & (1 << 6)) != 0;
            Player.controlHook    = (c & (1 << 7)) != 0;

            // releaseJump — взвод. На фронте нажатия ставим true, игра сама его сбросит.
            Player.controlJump = jump;
            Player.releaseJump = !jump || edge;

            _prevJump = jump;
        }
    }
}