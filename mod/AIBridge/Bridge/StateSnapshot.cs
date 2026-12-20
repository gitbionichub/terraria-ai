using Newtonsoft.Json.Linq;
using Terraria;

namespace AIBridge.Bridge
{
    // Снимок состояния. Создаётся ТОЛЬКО в игровом потоке, дальше не меняется.
    // JSON собирается в фоновом потоке через ToJson().
    public sealed class StateSnapshot
    {
        private const float TPS = 60f / 16f;     // px/тик  -> тайлов/сек
        private const float TPS2 = 3600f / 16f;  // px/тик² -> тайлов/сек²

        public long Tick;
        public float PosX, PosY, VelX, VelY;
        public int Hp, MaxHp;
        public string Held = "";

        // body
        public float MaxRun, AccRun, MoveSpeed, RunAccel, RunSlow, MaxFall, JumpSpeedBoost, WingTime;
        public int Jump, WingsLogic, WingTimeMax;
        public bool JumpBoost, AutoJump, IceSkate, Slippy, Slippy2, Sticky, Powerrun, OnSand;

        // weapon
        public bool HasWeapon;
        public string WName = "", WDamageType = "";
        public int WDamage, WOrigDamage, WUseTime, WUseAnim, WReuse, WUseStyle;
        public int WShoot, WUseAmmo, WAmmo, WMana, WCrit, WPick, WAxe, WHammer, WCreateTile;
        public float WShootSpeed, WKnockback;
        public bool WUseTurn, WAutoReuse, WChannel, WNoUseGraphic;

        // use_state
        public bool UChannel;
        public int UItemAnim, UItemTime, UHeldProj;

        public static StateSnapshot Capture(Player p)
        {
            var s = new StateSnapshot {
                Tick = (long)Main.GameUpdateCount,
                PosX = p.position.X / 16f,
                PosY = p.position.Y / 16f,
                VelX = p.velocity.X * TPS,
                VelY = p.velocity.Y * TPS,
                Hp = p.statLife,
                MaxHp = p.statLifeMax2,
                Held = p.HeldItem?.Name ?? "",

                MaxRun = p.maxRunSpeed * TPS,
                AccRun = p.accRunSpeed * TPS,
                MoveSpeed = p.moveSpeed,            // множитель, без единиц
                RunAccel = p.runAcceleration * TPS2,
                RunSlow = p.runSlowdown * TPS2,
                MaxFall = p.maxFallSpeed * TPS,
                JumpSpeedBoost = p.jumpSpeedBoost * TPS,
                Jump = p.jump,                      // тики
                WingsLogic = p.wingsLogic,
                WingTime = p.wingTime,              // тики
                WingTimeMax = p.wingTimeMax,
                JumpBoost = p.jumpBoost,
                AutoJump = p.autoJump,
                IceSkate = p.iceSkate,
                Slippy = p.slippy,
                Slippy2 = p.slippy2,
                Sticky = p.sticky,
                Powerrun = p.powerrun,
                OnSand = p.runningOnSand,

                UChannel = p.channel,
                UItemAnim = p.itemAnimation,
                UItemTime = p.itemTime,
                UHeldProj = p.heldProj
            };

            var it = p.HeldItem;
            if (it != null && !it.IsAir) {
                string dt = it.DamageType?.ToString() ?? "";
                int dot = dt.LastIndexOf('.');
                if (dot >= 0) dt = dt.Substring(dot + 1);

                s.HasWeapon = true;
                s.WName = it.Name ?? "";
                s.WDamageType = dt;
                s.WDamage = it.damage;
                s.WOrigDamage = it.OriginalDamage;
                s.WUseTime = it.useTime;
                s.WUseAnim = it.useAnimation;
                s.WReuse = it.reuseDelay;
                s.WUseStyle = it.useStyle;
                s.WShoot = it.shoot;
                s.WShootSpeed = it.shootSpeed * TPS;
                s.WUseAmmo = it.useAmmo;
                s.WAmmo = it.ammo;
                s.WMana = it.mana;
                s.WCrit = it.crit;
                s.WPick = it.pick;
                s.WAxe = it.axe;
                s.WHammer = it.hammer;
                s.WCreateTile = it.createTile;
                s.WKnockback = it.knockBack;
                s.WUseTurn = it.useTurn;
                s.WAutoReuse = it.autoReuse;
                s.WChannel = it.channel;
                s.WNoUseGraphic = it.noUseGraphic;
            }

            return s;
        }

        public JObject ToJson()
        {
            var weapon = HasWeapon ? new JObject {
                ["name"] = WName,
                ["damage_type"] = WDamageType,
                ["damage"] = WDamage,
                ["original_damage"] = WOrigDamage,
                ["use_time"] = WUseTime,
                ["use_animation"] = WUseAnim,
                ["reuse_delay"] = WReuse,
                ["use_style"] = WUseStyle,
                ["use_turn"] = WUseTurn,
                ["auto_reuse"] = WAutoReuse,
                ["channel"] = WChannel,
                ["shoot"] = WShoot,
                ["shoot_speed"] = WShootSpeed,
                ["use_ammo"] = WUseAmmo,
                ["ammo"] = WAmmo,
                ["mana"] = WMana,
                ["knockback"] = WKnockback,
                ["crit"] = WCrit,
                ["no_use_graphic"] = WNoUseGraphic,
                ["pick"] = WPick,
                ["axe"] = WAxe,
                ["hammer"] = WHammer,
                ["create_tile"] = WCreateTile
            } : null;

            return new JObject {
                ["schema_version"] = 1,
                ["type"] = "state_lite",
                ["tick"] = Tick,
                ["pos_tile"] = new JArray(PosX, PosY),
                ["vel_tps"] = new JArray(VelX, VelY),
                ["hp"] = Hp,
                ["max_hp"] = MaxHp,
                ["held"] = Held,
                ["body"] = new JObject {
                    ["max_run_speed"] = MaxRun,
                    ["acc_run_speed"] = AccRun,
                    ["move_speed"] = MoveSpeed,
                    ["run_accel"] = RunAccel,
                    ["run_slowdown"] = RunSlow,
                    ["max_fall_speed"] = MaxFall,
                    ["jump"] = Jump,
                    ["jump_speed_boost"] = JumpSpeedBoost,
                    ["jump_boost"] = JumpBoost,
                    ["auto_jump"] = AutoJump,
                    ["ice_skate"] = IceSkate,
                    ["slippy"] = Slippy,
                    ["slippy2"] = Slippy2,
                    ["sticky"] = Sticky,
                    ["powerrun"] = Powerrun,
                    ["running_on_sand"] = OnSand,
                    ["wings_logic"] = WingsLogic,
                    ["wing_time"] = WingTime,
                    ["wing_time_max"] = WingTimeMax
                },
                ["weapon"] = weapon,
                ["use_state"] = new JObject {
                    ["channel"] = UChannel,
                    ["item_animation"] = UItemAnim,
                    ["item_time"] = UItemTime,
                    ["held_proj"] = UHeldProj
                }
            };
        }
    }
}