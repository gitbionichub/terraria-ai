using System;
using System.Collections.Generic;
using System.Reflection;
using Newtonsoft.Json.Linq;
using Terraria;
using Terraria.ModLoader;

namespace AIBridge.Bridge
{
    // Снаряды: все свои + враждебные с уроном. Крюки видны всегда.
    public class ProjectileSnapshot : ModPlayer
    {
        public const int Cap = 10;
        private const float TPS = 60f / 16f;
        private const int HookAiStyle = 7;

        public sealed class Row
        {
            public int Id, TypeId, Damage, Owner, AiStyle, Penetrate;
            public float X, Y, Vx, Vy, W, H, Dist;
            public bool Hostile, Friendly, TileCollide, IsHook;
            public bool? NoGravity;
            public string Name = "";
        }

        public sealed class HookRow
        {
            public int Id, State;
            public float X, Y, Rope;
        }

        public List<Row> Rows = new List<Row>();
        public List<HookRow> Hooks = new List<HookRow>();
        public bool Truncated;
        public static ProjectileSnapshot Latest;

        private static PropertyInfo _nameProp;
        private static MethodInfo _langGet;
        private static PropertyInfo _locValue;
        private static bool _resolved;
        private static readonly Dictionary<int, string> _cache = new Dictionary<int, string>();

        private static MemberInfo _gravity;
        private static bool _gravityResolved;
        private static string _gravityName = "(не найдено)";

        private static object Read(MemberInfo m, object obj)
        {
            try {
                if (m is FieldInfo f) return f.GetValue(obj);
                if (m is PropertyInfo p) return p.GetValue(obj);
            } catch { }
            return null;
        }

        private static void ResolveGravity()
        {
            _gravityResolved = true;
            foreach (var m in typeof(Projectile).GetMembers(BindingFlags.Public | BindingFlags.Instance)) {
                if (!m.Name.ToLowerInvariant().Contains("gravity")) continue;
                if (m is FieldInfo f && f.FieldType == typeof(bool)) {
                    _gravity = f; _gravityName = f.Name; break;
                }
                if (m is PropertyInfo p && p.PropertyType == typeof(bool) && p.CanRead) {
                    _gravity = p; _gravityName = p.Name; break;
                }
            }
        }

        private static void Resolve()
        {
            _resolved = true;
            var t = typeof(Projectile);
            const BindingFlags F = BindingFlags.Public | BindingFlags.Instance;
            foreach (var n in new[] { "Name", "FullName", "TypeName" }) {
                var p = t.GetProperty(n, F);
                if (p != null && p.CanRead && p.PropertyType == typeof(string)) { _nameProp = p; break; }
            }
            var lang = t.Assembly.GetType("Terraria.Lang");
            _langGet = lang?.GetMethod("GetProjectileName", new[] { typeof(int) });
            if (_langGet != null) _locValue = _langGet.ReturnType.GetProperty("Value");
        }

        private static string NameOf(Projectile p)
        {
            if (_cache.TryGetValue(p.type, out var c)) return c;
            if (!_resolved) Resolve();
            string name = "";
            try { if (_nameProp != null) name = _nameProp.GetValue(p) as string ?? ""; } catch { }
            if (string.IsNullOrEmpty(name) && _langGet != null) {
                try {
                    var lt = _langGet.Invoke(null, new object[] { p.type });
                    if (lt != null)
                        name = _locValue != null ? (_locValue.GetValue(lt) as string ?? "") : (lt.ToString() ?? "");
                } catch { }
            }
            _cache[p.type] = name;
            return name;
        }

        public override void PostUpdate()
        {
            if (Player.whoAmI != Main.myPlayer) return;
            if (!_gravityResolved) ResolveGravity();

            float px = (Player.position.X + Player.width * 0.5f) / 16f;
            float py = (Player.position.Y + Player.height * 0.5f) / 16f;
            float vx0 = Main.screenPosition.X / 16f - 2f;
            float vy0 = Main.screenPosition.Y / 16f - 2f;
            float vx1 = (Main.screenPosition.X + Main.screenWidth) / 16f + 2f;
            float vy1 = (Main.screenPosition.Y + Main.screenHeight) / 16f + 2f;

            var list = new List<Row>();
            var hooks = new List<HookRow>();

            for (int i = 0; i < Main.projectile.Length; i++) {
                var p = Main.projectile[i];
                if (p == null || !p.active) continue;
                bool mine = p.owner == Main.myPlayer;
                bool hook = mine && p.aiStyle == HookAiStyle;

                float cx = (p.position.X + p.width * 0.5f) / 16f;
                float cy = (p.position.Y + p.height * 0.5f) / 16f;

                if (hook) {
                    int st = (p.ai != null && p.ai.Length > 0) ? (int)p.ai[0] : 0;
                    float dxh = cx - px, dyh = cy - py;
                    hooks.Add(new HookRow {
                        Id = p.whoAmI, State = st, X = cx, Y = cy,
                        Rope = (float)Math.Sqrt(dxh * dxh + dyh * dyh)
                    });
                }

                if (!mine && !(p.hostile && p.damage > 0)) continue;
                if (cx < vx0 || cx > vx1 || cy < vy0 || cy > vy1) continue;

                bool? ng = null;
                if (_gravity != null && Read(_gravity, p) is bool gb) ng = gb;

                float dx = cx - px, dy = cy - py;
                list.Add(new Row {
                    Id = p.whoAmI, TypeId = p.type, Name = NameOf(p),
                    Damage = p.damage, Owner = p.owner,
                    Hostile = p.hostile, Friendly = p.friendly,
                    AiStyle = p.aiStyle, NoGravity = ng,
                    TileCollide = p.tileCollide, Penetrate = p.penetrate,
                    IsHook = hook,
                    X = Math.Max(0f, cx), Y = Math.Max(0f, cy),
                    Vx = p.velocity.X * TPS, Vy = p.velocity.Y * TPS,
                    W = Math.Max(0.01f, p.width / 16f), H = Math.Max(0.01f, p.height / 16f),
                    Dist = dx * dx + dy * dy
                });
            }

            list.Sort((a, b) => {
                if (a.Hostile != b.Hostile) return a.Hostile ? -1 : 1;
                if (a.Dist != b.Dist) return a.Dist.CompareTo(b.Dist);
                return a.Id.CompareTo(b.Id);
            });

            var s = new ProjectileSnapshot { Truncated = list.Count > Cap };
            if (s.Truncated) list.RemoveRange(Cap, list.Count - Cap);
            s.Rows = list;
            hooks.Sort((a, b) => a.Id.CompareTo(b.Id));
            s.Hooks = hooks;
            Latest = s;
        }

        public JObject ToJson()
        {
            var arr = new JArray();
            foreach (var r in Rows) {
                arr.Add(new JObject {
                    ["id"] = r.Id, ["type_id"] = r.TypeId, ["name"] = r.Name,
                    ["pos_tile"] = new JArray(r.X, r.Y),
                    ["vel_tps"] = new JArray(r.Vx, r.Vy),
                    ["size_tile"] = new JArray(r.W, r.H),
                    ["damage"] = r.Damage, ["hostile"] = r.Hostile,
                    ["friendly"] = r.Friendly, ["owner"] = r.Owner,
                    ["ai_style"] = r.AiStyle,
                    ["no_gravity"] = r.NoGravity.HasValue ? (JToken)r.NoGravity.Value : JValue.CreateNull(),
                    ["tile_collide"] = r.TileCollide, ["penetrate"] = r.Penetrate,
                    ["is_hook"] = r.IsHook
                });
            }
            var hs = new JArray();
            foreach (var h in Hooks) {
                hs.Add(new JObject {
                    ["id"] = h.Id, ["state"] = h.State,
                    ["pos_tile"] = new JArray(h.X, h.Y),
                    ["rope_tile"] = Math.Round(h.Rope, 2)
                });
            }
            return new JObject {
                ["projectiles"] = arr,
                ["hooks"] = hs,
                ["gravity_field"] = _gravityName,
                ["truncated"] = new JObject { ["projectiles"] = Truncated }
            };
        }
    }
}