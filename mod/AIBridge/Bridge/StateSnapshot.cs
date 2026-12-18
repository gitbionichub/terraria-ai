using Terraria;

namespace AIBridge.Bridge
{
    // Снимок состояния. Создаётся ТОЛЬКО в игровом потоке.
    // Поля дальше не меняются — фоновый поток может читать безопасно.
    public sealed class StateSnapshot
    {
        public long Tick;
        public float PosX, PosY, VelX, VelY;
        public int Hp, MaxHp;
        public string Held = "";

        public static StateSnapshot Capture(Player p)
        {
            return new StateSnapshot {
                Tick = (long)Main.GameUpdateCount,
                PosX = p.position.X / 16f,
                PosY = p.position.Y / 16f,
                VelX = p.velocity.X / 16f * 60f,
                VelY = p.velocity.Y / 16f * 60f,
                Hp = p.statLife,
                MaxHp = p.statLifeMax2,
                Held = p.HeldItem?.Name ?? ""
            };
        }
    }
}