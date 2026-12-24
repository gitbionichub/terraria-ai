using System;
using System.Collections.Generic;
using System.Reflection;
using Newtonsoft.Json.Linq;
using Terraria;

namespace AIBridge.Bridge
{
    // Снимок врагов. Создаётся ТОЛЬКО в игровом потоке.
    public sealed class EntitySnapshot
    {
        public const int Cap = 12;
        private const float TPS = 60f / 16f;

        private static PropertyInfo _nameProp;
        private static bool _nameResolved;

        public sealed class Row
        {
            public int Id, TypeId, Hp, HpMax, ContactDamage, Defense, AiStyle, Rank;
            public float X, Y, Vx, Vy, W, H, Dist;
            public bool NoGravity, NoTileCollide, Friendly, TownNpc, Boss;
            public string Name = "";
        }

        public List<Row> Rows = new List<Row>();
        public bool Truncated;

        private static string NameOf(NPC n)
        {
            if (!_nameResolved) {
                _nameResolved = true;
                var t = typeof(NPC);
                _nameProp = t.GetProperty("FullName") ?? t.GetProperty("TypeName");
            }
            if (_nameProp == null) return "";
            try { return _nameProp.GetValue(n)?.ToString() ?? ""; }
            catch { return ""; }
        }

        private static int RankOf(NPC n)
        {
            if (n.boss) return 0;
            if (!n.friendly && !n.townNPC && n.damage > 0) return 1;
            if (n.townNPC || n.friendly) return 2;
            return 3;
        }

        public static EntitySnapshot Capture(Player p)
        {
            var s = new EntitySnapshot();
            float px = p.position.X / 16f, py = p.position.Y / 16f;

            float vx0 = Main.screenPosition.X / 16f - 2f;
            float vy0 = Main.screenPosition.Y / 16f - 2f;
            float vx1 = (Main.screenPosition.X + Main.screenWidth) / 16f + 2f;
            float vy1 = (Main.screenPosition.Y + Main.screenHeight) / 16f + 2f;

            var list = new List<Row>();
            for (int i = 0; i < Main.npc.Length; i++) {
                var n = Main.npc[i];
                if (n == null || !n.active || n.life <= 0) continue;

                float cx = (n.position.X + n.width * 0.5f) / 16f;
                float cy = (n.position.Y + n.height * 0.5f) / 16f;
                if (cx < vx0 || cx > vx1 || cy < vy0 || cy > vy1) continue;

                float dx = cx - px, dy = cy - py;
                list.Add(new Row {
                    Id = n.whoAmI, TypeId = n.type, Name = NameOf(n),
                    Hp = n.life, HpMax = n.lifeMax,
                    X = Math.Max(0f, cx), Y = Math.Max(0f, cy),
                    Vx = n.velocity.X * TPS, Vy = n.velocity.Y * TPS,
                    W = Math.Max(0.01f, n.width / 16f), H = Math.Max(0.01f, n.height / 16f),
                    ContactDamage = n.damage, Defense = n.defense, AiStyle = n.aiStyle,
                    NoGravity = n.noGravity, NoTileCollide = n.noTileCollide,
                    Friendly = n.friendly, TownNpc = n.townNPC, Boss = n.boss,
                    Rank = RankOf(n),
                    Dist = dx * dx + dy * dy
                });
            }

            list.Sort((a, b) => {
                if (a.Rank != b.Rank) return a.Rank.CompareTo(b.Rank);
                if (a.Dist != b.Dist) return a.Dist.CompareTo(b.Dist);
                return a.Id.CompareTo(b.Id);
            });
            s.Truncated = list.Count > Cap;
            if (s.Truncated) list.RemoveRange(Cap, list.Count - Cap);
            s.Rows = list;
            return s;
        }

        public JArray ToJson()
        {
            var arr = new JArray();
            foreach (var r in Rows) {
                arr.Add(new JObject {
                    ["id"] = r.Id, ["type_id"] = r.TypeId, ["name"] = r.Name,
                    ["hp"] = r.Hp, ["hp_max"] = r.HpMax,
                    ["pos_tile"] = new JArray(r.X, r.Y),
                    ["vel_tps"] = new JArray(r.Vx, r.Vy),
                    ["size_tile"] = new JArray(r.W, r.H),
                    ["contact_damage"] = r.ContactDamage, ["defense"] = r.Defense,
                    ["ai_style"] = r.AiStyle,
                    ["no_gravity"] = r.NoGravity, ["no_tile_collide"] = r.NoTileCollide,
                    ["friendly"] = r.Friendly, ["town_npc"] = r.TownNpc, ["boss"] = r.Boss
                });
            }
            return arr;
        }
    }
}