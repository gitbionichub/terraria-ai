using System;
using System.IO;
using System.Linq;
using System.Reflection;
using Terraria;
using Terraria.ModLoader;

namespace AIBridge.Bridge
{
    // ВРЕМЕННЫЙ зонд. Пишет в logs/probe.log, файл перезаписывается при входе в мир.
    // Перечитывает при смене оружия и при изменении параметров движения.
    public class BodyProbe : ModPlayer
    {
        private const string OutPath = @"D:\генерация\terraria-ai\logs\probe.log";

        private int _t;
        private int _lastHeld = -1;
        private string _lastBody = "";
        private bool _fresh = true;

        private static readonly string[] BodyKeys =
            { "jump", "run", "speed", "wing", "ice", "slip", "sticky",
              "carpet", "sand", "mount", "fall" };

        private static readonly string[] ItemKeys =
            { "damage", "use", "shoot", "ammo", "mana", "channel", "auto", "crit",
              "knock", "rare", "pick", "axe", "hammer", "tile" };

        private static readonly string[] Extras = { "jumpHeight", "jumpSpeed", "DamageType" };

        public override void PostUpdate()
        {
            if (Player.whoAmI != Main.myPlayer) return;
            _t++;

            var held = Player.HeldItem;
            int type = held?.type ?? -1;
            if (type != _lastHeld) {
                _lastHeld = type;
                Emit($"=== HELD: {held?.Name ?? "empty"}  (tick {_t}) ===");
                if (held != null) Dump("HELD", typeof(Item), held, ItemKeys);
            }

            if (_t < 60) return;

            string sig = string.Join("|", new object[] {
                Player.maxRunSpeed, Player.accRunSpeed, Player.moveSpeed,
                Player.runSlowdown, Player.runAcceleration, Player.iceSkate,
                Player.slippy, Player.slippy2, Player.sticky, Player.powerrun,
                Player.runningOnSand, Player.wingsLogic, Player.wingTimeMax
            });

            if (sig != _lastBody) {
                _lastBody = sig;
                Emit($"=== BODY  (tick {_t}) ===");
                Dump("BODY", typeof(Player), Player, BodyKeys);
            }
        }

        private void Emit(string line)
        {
            try {
                Directory.CreateDirectory(Path.GetDirectoryName(OutPath));
                if (_fresh) { File.WriteAllText(OutPath, line + Environment.NewLine); _fresh = false; }
                else File.AppendAllText(OutPath, line + Environment.NewLine);
            }
            catch (Exception e) { Mod.Logger.Info("PROBE write: " + e.Message); }
        }

        private void Dump(string tag, Type type, object obj, string[] keys)
        {
            var members = type.GetMembers(BindingFlags.Public | BindingFlags.Instance)
                .Where(m => m.MemberType == MemberTypes.Field || m.MemberType == MemberTypes.Property)
                .OrderBy(m => m.Name);

            int n = 0;
            foreach (var m in members) {
                string name = m.Name;
                string low = name.ToLowerInvariant();
                bool extra = Extras.Contains(name);
                if (!extra && !keys.Any(k => low.Contains(k))) continue;

                Type mt; object val;
                try {
                    if (m is FieldInfo f) { mt = f.FieldType; val = f.GetValue(obj); }
                    else {
                        var p = (PropertyInfo)m;
                        if (!p.CanRead || p.GetIndexParameters().Length > 0) continue;
                        mt = p.PropertyType; val = p.GetValue(obj);
                    }
                }
                catch { continue; }

                if (!IsSimple(mt) && !extra) continue;
                if (++n > 160) break;

                string s = val is float fl ? fl.ToString("F3")
                         : val is double db ? db.ToString("F3")
                         : val?.ToString() ?? "null";
                if (s.Length > 60) s = s.Substring(0, 60);
                Emit($"{tag} {name} : {mt.Name} = {s}");
            }
        }

        private static bool IsSimple(Type t)
        {
            return t == typeof(float) || t == typeof(double) || t == typeof(int)
                || t == typeof(bool) || t == typeof(byte) || t == typeof(sbyte)
                || t == typeof(short) || t == typeof(ushort) || t == typeof(uint)
                || t == typeof(long) || t == typeof(string);
        }
    }
}