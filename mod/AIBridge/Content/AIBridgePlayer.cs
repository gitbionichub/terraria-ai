using System;
using System.Reflection;
using Terraria;
using Terraria.ModLoader;
using AIBridge.Bridge;

namespace AIBridge.Content
{
    public class AIBridgePlayer : ModPlayer
    {
        public static int Controls;
        public static bool Override;
        public static bool HasAim;
        public static float AimX, AimY;
        public static int CurrentActionId = -1;
        public static long CurrentBasedOnTick = -1;

        private bool _prevJump, _prevHook;
        private static float _kx = 1f, _ky = 1f;
        private static FieldInfo _piX, _piY;
        private static bool _piResolved;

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

        private static void ResolveInput()
        {
            _piResolved = true;
            var t = typeof(Player).Assembly.GetType("Terraria.GameInput.PlayerInput");
            const BindingFlags F = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
            _piX = t?.GetField("MouseX", F);
            _piY = t?.GetField("MouseY", F);
        }

        private void ApplyAim()
        {
            int mx = Main.mouseX, my = Main.mouseY;
            float sx = Main.screenPosition.X, sy = Main.screenPosition.Y;
            if (Math.Abs(mx) > 50) {
                float k = (Main.MouseWorld.X - sx) / mx;
                if (k > 0.05f && k < 20f) _kx = k;
            }
            if (Math.Abs(my) > 50) {
                float k = (Main.MouseWorld.Y - sy) / my;
                if (k > 0.05f && k < 20f) _ky = k;
            }
            int nx = (int)Math.Round((AimX * 16f - sx) / _kx);
            int ny = (int)Math.Round((AimY * 16f - sy) / _ky);
            nx = Math.Max(0, Math.Min(Main.screenWidth, nx));
            ny = Math.Max(0, Math.Min(Main.screenHeight, ny));
            Main.mouseX = nx; Main.mouseY = ny;
            if (!_piResolved) ResolveInput();
            try { _piX?.SetValue(null, nx); _piY?.SetValue(null, ny); } catch { }
        }

        public override void SetControls()
        {
            if (Main.myPlayer != Player.whoAmI) return;

            if (!Override) {
                _prevJump = false; _prevHook = false;
                TcpBridge.PublishApplied(new Applied(
                    CurrentActionId, CurrentBasedOnTick, (long)Main.GameUpdateCount,
                    0, 0, false));
                return;
            }

            int c = Controls;
            bool jump = (c & (1 << 4)) != 0;
            bool jedge = jump && !_prevJump;
            bool hook = (c & (1 << 7)) != 0 && HasAim;
            bool hedge = hook && !_prevHook;

            Player.controlLeft    = (c & (1 << 0)) != 0;
            Player.controlRight   = (c & (1 << 1)) != 0;
            Player.controlUp      = (c & (1 << 2)) != 0;
            Player.controlDown    = (c & (1 << 3)) != 0;
            Player.controlUseItem = (c & (1 << 5)) != 0;
            Player.controlUseTile = (c & (1 << 6)) != 0;
            Player.controlJump = jump;
            Player.releaseJump = !jump || jedge;
            Player.controlHook = hook;
            Player.releaseHook = !hook || hedge;

            if (HasAim) ApplyAim();

            _prevJump = jump;
            _prevHook = hook;

            int appliedMask = c & 0xFF;
            if ((c & (1 << 7)) != 0 && !HasAim) appliedMask &= ~(1 << 7);
            TcpBridge.PublishApplied(new Applied(
                CurrentActionId, CurrentBasedOnTick, (long)Main.GameUpdateCount,
                c, appliedMask, true));
        }
    }
}