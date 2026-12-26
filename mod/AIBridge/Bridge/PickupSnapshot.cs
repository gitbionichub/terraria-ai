using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using Terraria;
using Terraria.ModLoader;

namespace AIBridge.Bridge
{
    // Дропы: предметы на земле. Снимается в игровом потоке, JSON строится при отправке.
    public class PickupSnapshot : ModPlayer
    {
        public const int Cap = 16;
        private const float TPS = 60f / 16f;

        public sealed class Row
        {
            public int Id, ItemId, Stack, HealLife, HealMana, Rare, CoinValue, Rank;
            public float X, Y, Vx, Vy, Dist;
            public string Name = "";
        }

        public List<Row> Rows = new List<Row>();
        public bool Truncated;
        public static PickupSnapshot Latest;

        public override void PostUpdate()
        {
            if (Player.whoAmI != Main.myPlayer) return;

            float px = Player.position.X / 16f, py = Player.position.Y / 16f;
            float vx0 = Main.screenPosition.X / 16f - 2f;
            float vy0 = Main.screenPosition.Y / 16f - 2f;
            float vx1 = (Main.screenPosition.X + Main.screenWidth) / 16f + 2f;
            float vy1 = (Main.screenPosition.Y + Main.screenHeight) / 16f + 2f;

            var list = new List<Row>();
            for (int i = 0; i < Main.item.Length; i++) {
                var it = Main.item[i];
                if (it == null || !it.active || it.IsAir) continue;

                float cx = (it.position.X + it.width * 0.5f) / 16f;
                float cy = (it.position.Y + it.height * 0.5f) / 16f;
                if (cx < vx0 || cx > vx1 || cy < vy0 || cy > vy1) continue;

                float dx = cx - px, dy = cy - py;
                bool heal = it.healLife > 0 || it.healMana > 0;
                list.Add(new Row {
                    Id = i, ItemId = it.type, Name = it.Name ?? "", Stack = it.stack,
                    HealLife = it.healLife, HealMana = it.healMana,
                    Rare = it.rare, CoinValue = it.value,
                    X = Math.Max(0f, cx), Y = Math.Max(0f, cy),
                    Vx = it.velocity.X * TPS, Vy = it.velocity.Y * TPS,
                    Rank = heal ? 0 : 1,
                    Dist = dx * dx + dy * dy
                });
            }

            list.Sort((a, b) => {
                if (a.Rank != b.Rank) return a.Rank.CompareTo(b.Rank);
                if (a.Dist != b.Dist) return a.Dist.CompareTo(b.Dist);
                return a.Id.CompareTo(b.Id);
            });

            var s = new PickupSnapshot { Truncated = list.Count > Cap };
            if (s.Truncated) list.RemoveRange(Cap, list.Count - Cap);
            s.Rows = list;
            Latest = s;
        }

        public JObject ToJson()
        {
            var arr = new JArray();
            foreach (var r in Rows) {
                arr.Add(new JObject {
                    ["id"] = r.Id, ["item_id"] = r.ItemId, ["name"] = r.Name,
                    ["stack"] = r.Stack,
                    ["pos_tile"] = new JArray(r.X, r.Y),
                    ["vel_tps"] = new JArray(r.Vx, r.Vy),
                    ["heal_life"] = r.HealLife, ["heal_mana"] = r.HealMana,
                    ["rare"] = r.Rare, ["coin_value"] = r.CoinValue
                });
            }
            return new JObject {
                ["pickups"] = arr,
                ["truncated"] = new JObject { ["pickups"] = Truncated }
            };
        }
    }
}