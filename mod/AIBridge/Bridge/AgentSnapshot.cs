using System;
using System.Collections.Generic;
using System.Reflection;
using Newtonsoft.Json.Linq;
using Terraria;
using Terraria.ModLoader;

namespace AIBridge.Bridge
{
    // Инвентарь, экипировка, баффы, мир. Раз в 12 тиков, готовый JSON кэшируется.
    public class AgentSnapshot : ModPlayer
    {
        private const int Every = 12;
        public static string JsonText;

        private int _t;
        private static bool _resolved;
        private static MemberInfo[] _zones;
        private static MethodInfo _buffName;
        private static MemberInfo _underworld;
        private static MemberInfo _defense;

        private static object Read(MemberInfo m, object obj)
        {
            try {
                if (m is FieldInfo f) return f.GetValue(obj);
                if (m is PropertyInfo p) return p.GetValue(obj);
            } catch { }
            return null;
        }

        private static MemberInfo Find(Type t, string name)
        {
            const BindingFlags F = BindingFlags.Public | BindingFlags.Instance | BindingFlags.Static;
            return (MemberInfo)t.GetField(name, F) ?? t.GetProperty(name, F);
        }

        // Часть статов tML — не числа, а обёртки (DefenseStat и подобные).
        // Пробуем привести, потом достать Base, потом разобрать строку.
        private static int ReadStat(object v, out string how)
        {
            how = "нет";
            if (v == null) return 0;
            try { int r = Convert.ToInt32(v); how = "convert"; return r; } catch { }

            var m = Find(v.GetType(), "Base");
            if (m != null) {
                var bv = Read(m, v);
                if (bv != null) {
                    try { int r = Convert.ToInt32(bv); how = "Base"; return r; } catch { }
                }
            }

            string s = v.ToString() ?? "";
            if (int.TryParse(s, out int p)) { how = "toString"; return p; }
            return 0;
        }

        private static void Resolve()
        {
            _resolved = true;
            var pt = typeof(Player);

            var list = new List<MemberInfo>();
            foreach (var m in pt.GetMembers(BindingFlags.Public | BindingFlags.Instance)) {
                if (!m.Name.StartsWith("Zone", StringComparison.Ordinal)) continue;
                string low = m.Name.ToLowerInvariant();
                if (low.Contains("height") || low.Contains("layer")) continue;
                if (m is FieldInfo f && f.FieldType == typeof(bool)) list.Add(f);
                else if (m is PropertyInfo p && p.PropertyType == typeof(bool)
                         && p.CanRead && p.GetIndexParameters().Length == 0) list.Add(p);
            }
            _zones = list.ToArray();

            foreach (var name in new[] { "statDefense", "Defense", "defense" }) {
                var m = Find(pt, name);
                if (m == null) continue;
                _defense = m;
                break;
            }

            var lang = pt.Assembly.GetType("Terraria.Lang");
            _buffName = lang?.GetMethod("GetBuffName", new[] { typeof(int) });
            _underworld = Find(typeof(Main), "UnderworldLayer");
        }

        public override void PostUpdate()
        {
            if (Player.whoAmI != Main.myPlayer) return;
            if (!_resolved) Resolve();
            _t++;
            if (JsonText != null && _t % Every != 0) return;

            var inv = new JArray();
            for (int i = 0; i < Player.inventory.Length; i++) {
                var it = Player.inventory[i];
                if (it == null || it.IsAir) continue;
                inv.Add(new JObject { ["slot"] = i, ["id"] = it.type,
                                      ["name"] = it.Name ?? "", ["stack"] = it.stack });
            }

            var eq = new JArray();
            for (int i = 0; i < Player.armor.Length; i++) {
                var it = Player.armor[i];
                if (it == null || it.IsAir) continue;
                eq.Add(new JObject { ["slot"] = i, ["id"] = it.type, ["name"] = it.Name ?? "" });
            }

            var buffs = new JArray();
            int n = Math.Min(Player.buffType.Length, Player.buffTime.Length);
            for (int i = 0; i < n; i++) {
                int id = Player.buffType[i];
                if (id <= 0 || Player.buffTime[i] <= 0) continue;
                string nm = "";
                try { nm = _buffName?.Invoke(null, new object[] { id }) as string ?? ""; } catch { }
                buffs.Add(new JObject { ["id"] = id, ["name"] = nm,
                                        ["ticks_left"] = Player.buffTime[i] });
            }

            var biomes = new JArray();
            foreach (var m in _zones)
                if (Read(m, Player) is bool b && b)
                    biomes.Add(m.Name.Substring(4).ToLowerInvariant());

            double y = Player.position.Y / 16.0;
            int uw = Main.maxTilesY - 200;
            var uwv = _underworld != null ? Read(_underworld, null) : null;
            if (uwv != null) { try { uw = Convert.ToInt32(uwv); } catch { } }
            string depth = y >= uw ? "underworld"
                         : y >= Main.rockLayer ? "cavern"
                         : y >= Main.worldSurface ? "underground" : "surface";

            double len = Main.dayTime ? Main.dayLength : Main.nightLength;
            double frac = len > 0 ? Main.time / len : 0;

            string how;
            int def = ReadStat(_defense != null ? Read(_defense, Player) : null, out how);

            var jo = new JObject {
                ["mana"] = Player.statMana,
                ["max_mana"] = Player.statManaMax2,
                ["dead"] = Player.dead,
                ["respawn_timer"] = Player.respawnTimer,
                ["wet"] = Player.wet,
                ["lava_wet"] = Player.lavaWet,
                ["breath"] = Player.breath,
                ["defense"] = def,
                ["defense_source"] = how,
                ["inventory"] = inv,
                ["equipment"] = eq,
                ["buffs"] = buffs,
                ["world"] = new JObject {
                    ["time_of_day"] = Main.dayTime ? "day" : "night",
                    ["time_fraction"] = Math.Round(frac, 4),
                    ["biome"] = biomes,
                    ["depth"] = depth,
                    ["raining"] = Main.raining,
                    ["moon_phase"] = Main.moonPhase,
                    ["hardmode"] = Main.hardMode,
                    ["blood_moon"] = Main.bloodMoon
                }
            };

            JsonText = jo.ToString(Newtonsoft.Json.Formatting.None);
        }
    }
}