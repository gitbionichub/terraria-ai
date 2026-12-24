using System.Collections.Generic;
using System.Reflection;
using Newtonsoft.Json.Linq;
using Terraria;

namespace AIBridge.Bridge
{
    public sealed class StateSnapshot
    {
        private const float TPS = 60f / 16f;
        private const float TPS2 = 3600f / 16f;
        private const int BossCap = 4;

        public long Tick;
        public float PosX, PosY, VelX, VelY;
        public int Hp, MaxHp;
        public string Held = "";

        public float MaxRun, AccRun, MoveSpeed, RunAccel, RunSlow, MaxFall, JumpSpeedBoost, WingTime;
        public int Jump, WingsLogic, WingTimeMax;
        public bool JumpBoost, AutoJump, IceSkate, Slippy, Slippy2, Sticky, Powerrun, OnSand;

        public bool HasWeapon;
        public string WName = "", WDamageType = "";
        public int WDamage, WOrigDamage, WUseTime, WUseAnim, WReuse, WUseStyle;
        public int WShoot, WUseAmmo, WAmmo, WMana, WCrit, WPick, WAxe, WHammer, WCreateTile;
        public float WShootSpeed, WKnockback;
        public bool WUseTurn, WAutoReuse, WChannel, WNoUseGraphic;

        public bool UChannel;
        public int UItemAnim, UItemTime, UHeldProj;

        public EntitySnapshot Entities;
        public TileSnapshot Tiles;

        public float PVx0, PVy0, PVx1, PVy1;

        public sealed class BossRow
        {
            public string Name = "";
            public int Hp, HpMax, Id;
            public bool OnScreen;
        }
        public List<BossRow> Bosses = new List<BossRow>();

        private static PropertyInfo _bossName;
        private static bool _bossNameResolved;

        private static string BossName(NPC n)
        {
            if (!_bossNameResolved) {
                _bossNameResolved = true;
                var t = typeof(NPC);
                _bossName = t.GetProperty("FullName") ?? t.GetProperty("TypeName");
            }
            if (_bossName == null) return "";
            try { return _bossName.GetValue(n)?.ToString() ?? ""; }
            catch { return ""; }
        }

        public static StateSnapshot Capture(Player p)
        {
            var s = new StateSnapshot {
                Tick = (long)Main.GameUpdateCount,
                PosX = p.position.X / 16f, PosY = p.position.Y / 16f,
                VelX = p.velocity.X * TPS, VelY = p.velocity.Y * TPS,
                Hp = p.statLife, MaxHp = p.statLifeMax2,
                Held = p.HeldItem?.Name ?? "",

                MaxRun = p.maxRunSpeed * TPS, AccRun = p.accRunSpeed * TPS,
                MoveSpeed = p.moveSpeed,
                RunAccel = p.runAcceleration * TPS2, RunSlow = p.runSlowdown * TPS2,
                MaxFall = p.maxFallSpeed * TPS, JumpSpeedBoost = p.jumpSpeedBoost * TPS,
                Jump = p.jump, WingsLogic = p.wingsLogic,
                WingTime = p.wingTime, WingTimeMax = p.wingTimeMax,
                JumpBoost = p.jumpBoost, AutoJump = p.autoJump,
                IceSkate = p.iceSkate, Slippy = p.slippy, Slippy2 = p.slippy2,
                Sticky = p.sticky, Powerrun = p.powerrun, OnSand = p.runningOnSand,

                UChannel = p.channel, UItemAnim = p.itemAnimation,
                UItemTime = p.itemTime, UHeldProj = p.heldProj,

                Entities = EntitySnapshot.Capture(p),
                Tiles = TileSnapshot.Capture(p)
            };

            s.PVx0 = Main.screenPosition.X / 16f;
            s.PVy0 = Main.screenPosition.Y / 16f;
            s.PVx1 = (Main.screenPosition.X + Main.screenWidth) / 16f;
            s.PVy1 = (Main.screenPosition.Y + Main.screenHeight) / 16f;

            float vx0 = s.PVx0 - 2f, vy0 = s.PVy0 - 2f;
            float vx1 = s.PVx1 + 2f, vy1 = s.PVy1 + 2f;

            for (int i = 0; i < Main.npc.Length; i++) {
                var n = Main.npc[i];
                if (n == null || !n.active || !n.boss || n.life <= 0) continue;
                float cx = (n.position.X + n.width * 0.5f) / 16f;
                float cy = (n.position.Y + n.height * 0.5f) / 16f;
                s.Bosses.Add(new BossRow {
                    Name = BossName(n), Hp = n.life, HpMax = n.lifeMax, Id = n.whoAmI,
                    OnScreen = cx >= vx0 && cx <= vx1 && cy >= vy0 && cy <= vy1
                });
            }
            s.Bosses.Sort((a, b) => a.HpMax != b.HpMax ? b.HpMax.CompareTo(a.HpMax) : a.Id.CompareTo(b.Id));
            if (s.Bosses.Count > BossCap) s.Bosses.RemoveRange(BossCap, s.Bosses.Count - BossCap);

            var it = p.HeldItem;
            if (it != null && !it.IsAir) {
                string dt = it.DamageType?.ToString() ?? "";
                int dot = dt.LastIndexOf('.');
                if (dot >= 0) dt = dt.Substring(dot + 1);

                s.HasWeapon = true;
                s.WName = it.Name ?? ""; s.WDamageType = dt;
                s.WDamage = it.damage; s.WOrigDamage = it.OriginalDamage;
                s.WUseTime = it.useTime; s.WUseAnim = it.useAnimation;
                s.WReuse = it.reuseDelay; s.WUseStyle = it.useStyle;
                s.WShoot = it.shoot; s.WShootSpeed = it.shootSpeed * TPS;
                s.WUseAmmo = it.useAmmo; s.WAmmo = it.ammo; s.WMana = it.mana;
                s.WCrit = it.crit; s.WPick = it.pick; s.WAxe = it.axe;
                s.WHammer = it.hammer; s.WCreateTile = it.createTile;
                s.WKnockback = it.knockBack;
                s.WUseTurn = it.useTurn; s.WAutoReuse = it.autoReuse;
                s.WChannel = it.channel; s.WNoUseGraphic = it.noUseGraphic;
            }
            return s;
        }

        public JObject ToJson()
        {
            var weapon = HasWeapon ? new JObject {
                ["name"] = WName, ["damage_type"] = WDamageType,
                ["damage"] = WDamage, ["original_damage"] = WOrigDamage,
                ["use_time"] = WUseTime, ["use_animation"] = WUseAnim,
                ["reuse_delay"] = WReuse, ["use_style"] = WUseStyle,
                ["use_turn"] = WUseTurn, ["auto_reuse"] = WAutoReuse,
                ["channel"] = WChannel, ["shoot"] = WShoot,
                ["shoot_speed"] = WShootSpeed, ["use_ammo"] = WUseAmmo,
                ["ammo"] = WAmmo, ["mana"] = WMana,
                ["knockback"] = WKnockback, ["crit"] = WCrit,
                ["no_use_graphic"] = WNoUseGraphic,
                ["pick"] = WPick, ["axe"] = WAxe, ["hammer"] = WHammer,
                ["create_tile"] = WCreateTile
            } : null;

            var bosses = new JArray();
            foreach (var b in Bosses) {
                bosses.Add(new JObject {
                    ["name"] = b.Name, ["hp"] = b.Hp,
                    ["hp_max"] = b.HpMax, ["on_screen"] = b.OnScreen
                });
            }

            var t = Tiles;
            return new JObject {
                ["schema_version"] = 1, ["type"] = "state_lite", ["tick"] = Tick,
                ["pos_tile"] = new JArray(PosX, PosY),
                ["vel_tps"] = new JArray(VelX, VelY),
                ["hp"] = Hp, ["max_hp"] = MaxHp, ["held"] = Held,
                ["perception"] = new JObject {
                    ["viewport_tile"] = new JArray(PVx0, PVy0, PVx1, PVy1),
                    ["light_threshold"] = TileSnapshot.LightThreshold
                },
                ["body"] = new JObject {
                    ["max_run_speed"] = MaxRun, ["acc_run_speed"] = AccRun,
                    ["move_speed"] = MoveSpeed, ["run_accel"] = RunAccel,
                    ["run_slowdown"] = RunSlow, ["max_fall_speed"] = MaxFall,
                    ["jump"] = Jump, ["jump_speed_boost"] = JumpSpeedBoost,
                    ["jump_boost"] = JumpBoost, ["auto_jump"] = AutoJump,
                    ["ice_skate"] = IceSkate, ["slippy"] = Slippy, ["slippy2"] = Slippy2,
                    ["sticky"] = Sticky, ["powerrun"] = Powerrun,
                    ["running_on_sand"] = OnSand, ["wings_logic"] = WingsLogic,
                    ["wing_time"] = WingTime, ["wing_time_max"] = WingTimeMax
                },
                ["weapon"] = weapon,
                ["use_state"] = new JObject {
                    ["channel"] = UChannel, ["item_animation"] = UItemAnim,
                    ["item_time"] = UItemTime, ["held_proj"] = UHeldProj
                },
                ["entities"] = Entities?.ToJson() ?? new JArray(),
                ["bosses"] = bosses,
                ["tiles"] = t?.ToJson(),
                ["truncated"] = new JObject {
                    ["entities"] = Entities?.Truncated ?? false,
                    ["objects"] = t?.ObjTruncated ?? false
                }
            };
        }
    }
}