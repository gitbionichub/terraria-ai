using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using Terraria;
using Terraria.ModLoader;

namespace AIBridge.Bridge
{
    // ВРЕМЕННЫЙ зонд: имена и типы членов для прицела (курсор) и крюка.
    public class MobilityProbe : ModPlayer
    {
        private const string OutPath = @"D:\генерация\terraria-ai\logs\mobility_probe.log";
        private const BindingFlags S = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static;
        private const BindingFlags I = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Instance;
        private const int MaxSamples = 40;

        private int _t, _samples;
        private bool _dumped;
        private readonly List<string> _lines = new List<string>();

        private static object Read(MemberInfo m, object obj)
        {
            try {
                if (m is FieldInfo f) return f.GetValue(obj);
                if (m is PropertyInfo p) return p.GetValue(obj);
            } catch { }
            return null;
        }

        private static object ByName(Type t, object obj, string name)
        {
            var m = (MemberInfo)t.GetField(name, S | I) ?? t.GetProperty(name, S | I);
            return m == null ? null : Read(m, obj);
        }

        private static string Fmt(object v)
        {
            if (v == null) return "null";
            if (v is Array a) {
                var parts = new List<string>();
                for (int i = 0; i < Math.Min(a.Length, 8); i++)
                    parts.Add(Convert.ToString(a.GetValue(i)));
                return "[" + string.Join(",", parts) + "]";
            }
            return Convert.ToString(v);
        }

        private static string Desc(MemberInfo m)
        {
            if (m is FieldInfo f) return $"Field {f.Name} : {f.FieldType.Name} write={!f.IsInitOnly}";
            if (m is PropertyInfo p) return $"Property {p.Name} : {p.PropertyType.Name} write={p.CanWrite}";
            return $"{m.MemberType} {m.Name}";
        }

        private void DumpMembers()
        {
            _lines.Add("=== Main: mouse / cursor / zoom ===");
            foreach (var m in typeof(Main).GetMembers(S).OrderBy(m => m.Name)) {
                string n = m.Name.ToLowerInvariant();
                if (n.Contains("mouse") || n.Contains("cursor") || n.Contains("zoom"))
                    _lines.Add("  " + Desc(m));
            }

            _lines.Add("=== Player: grap / hook / rope ===");
            foreach (var m in typeof(Player).GetMembers(I).OrderBy(m => m.Name)) {
                string n = m.Name.ToLowerInvariant();
                if (n.Contains("grap") || n.Contains("hook") || n.Contains("rope"))
                    _lines.Add("  " + Desc(m));
            }

            _lines.Add("=== PlayerInput: mouse / cursor ===");
            var pi = typeof(Player).Assembly.GetType("Terraria.GameInput.PlayerInput");
            if (pi != null)
                foreach (var m in pi.GetMembers(S).OrderBy(m => m.Name)) {
                    string n = m.Name.ToLowerInvariant();
                    if (n.Contains("mouse") || n.Contains("cursor"))
                        _lines.Add("  " + Desc(m));
                }
        }

        private void Sample()
        {
            if (_samples >= MaxSamples) return;

            bool any = false;
            for (int i = 0; i < Main.projectile.Length; i++) {
                var pr = Main.projectile[i];
                if (pr != null && pr.active && pr.owner == Main.myPlayer) { any = true; break; }
            }
            if (!any) return;

            _samples++;
            _lines.Add($"--- проба {_samples} tick={Main.GameUpdateCount} ---");

            foreach (var name in new[] { "mouseX", "mouseY", "MouseWorld", "mouseInterface", "MouseScreen" }) {
                var m = (MemberInfo)typeof(Main).GetField(name, S) ?? typeof(Main).GetProperty(name, S);
                if (m != null) _lines.Add($"  Main.{name} = {Fmt(Read(m, null))}");
            }

            foreach (var m in typeof(Player).GetMembers(I)) {
                if (!(m is FieldInfo) && !(m is PropertyInfo)) continue;
                string n = m.Name.ToLowerInvariant();
                if (!n.Contains("grap") && !n.Contains("hook")) continue;
                _lines.Add($"  Player.{m.Name} = {Fmt(Read(m, Player))}");
            }

            for (int i = 0; i < Main.projectile.Length; i++) {
                var pr = Main.projectile[i];
                if (pr == null || !pr.active || pr.owner != Main.myPlayer) continue;
                var pt = typeof(Projectile);
                _lines.Add($"  proj[{i}] type={pr.type} aiStyle={Fmt(ByName(pt, pr, "aiStyle"))} " +
                           $"ai={Fmt(ByName(pt, pr, "ai"))} " +
                           $"pos=({pr.position.X / 16f:F1},{pr.position.Y / 16f:F1}) " +
                           $"vel=({pr.velocity.X:F2},{pr.velocity.Y:F2})");
            }

            if (_samples >= MaxSamples) Flush();
        }

        private void Flush()
        {
            if (_lines.Count == 0) return;
            try {
                Directory.CreateDirectory(Path.GetDirectoryName(OutPath));
                File.AppendAllLines(OutPath, _lines);
                _lines.Clear();
            }
            catch (Exception e) { Mod.Logger.Info("MOBILITY probe: " + e.Message); }
        }

        public override void PostUpdate()
        {
            if (Player.whoAmI != Main.myPlayer) return;
            _t++;
            if (!_dumped) { _dumped = true; DumpMembers(); Flush(); }
            if (_t % 10 == 0) Sample();
        }
    }
}