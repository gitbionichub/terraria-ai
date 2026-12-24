using System;
using System.Collections.Generic;
using System.Reflection;
using Newtonsoft.Json.Linq;
using Terraria;
using Terraria.ID;

namespace AIBridge.Bridge
{
    public sealed class TileSnapshot
    {
        public const int W = 80, H = 50;
        public const float LightThreshold = 0.15f;
        public const int ObjCap = 32;
        private const int RebuildTicks = 6;
        private const int Recentre = 8;
        private const int MaxTileType = 2048;

        public int OriginX, OriginY;
        public float Vx0, Vy0, Vx1, Vy1;
        public byte[] Cells = new byte[W * H];
        public byte[] Light = new byte[W * H];
        public byte[] Unknown = new byte[(W * H + 7) / 8];
        public byte[] Mat = new byte[W * H];

        public sealed class ObjRow
        {
            public string Kind = "";
            public float X, Y, Dist;
        }
        public List<ObjRow> Objects = new List<ObjRow>();
        public bool ObjTruncated;

        private string _cellsB64, _lightB64, _unkB64, _matB64;
        private static TileSnapshot _cached;
        private static long _lastBuild = -1000;

        // Словарь мебели. Имена ищем в TileID во время работы — сборка не зависит от них.
        private static readonly string[] KindNames = {
            "workbench", "furnace", "anvil", "table", "door", "door_open",
            "loom", "sawmill", "keg", "bottle", "tinkerer"
        };
        private static readonly string[][] KindCandidates = {
            new[] { "WorkBenches", "WorkBench" },
            new[] { "Furnaces", "Furnace" },
            new[] { "Anvils", "Anvil" },
            new[] { "Tables", "Table" },
            new[] { "ClosedDoor", "DoorClosed" },
            new[] { "OpenDoor", "DoorOpen" },
            new[] { "Loom" },
            new[] { "Sawmill" },
            new[] { "Kegs", "Keg" },
            new[] { "Bottles", "Bottle" },
            new[] { "TinkerersWorkbench", "TinkerersWorkshop" }
        };
        private static ushort[] _kindOf;
        private static readonly List<string> Resolved = new List<string>();

        private static void BuildKinds()
        {
            _kindOf = new ushort[MaxTileType];
            var t = typeof(TileID);
            for (int i = 0; i < KindCandidates.Length; i++) {
                foreach (var name in KindCandidates[i]) {
                    var f = t.GetField(name, BindingFlags.Public | BindingFlags.Static);
                    if (f == null) continue;
                    int id;
                    try { id = Convert.ToInt32(f.GetValue(null)); }
                    catch { continue; }
                    if (id < 0 || id >= MaxTileType) continue;
                    _kindOf[id] = (ushort)(i + 1);
                    Resolved.Add($"{KindNames[i]}={name}({id})");
                    break;
                }
            }
        }

        public static TileSnapshot Capture(Player p)
        {
            if (_kindOf == null) BuildKinds();

            long now = (long)Main.GameUpdateCount;
            int px = (int)(p.position.X / 16f), py = (int)(p.position.Y / 16f);

            if (_cached != null) {
                int cx = _cached.OriginX + W / 2, cy = _cached.OriginY + H / 2;
                bool near = Math.Abs(px - cx) <= Recentre && Math.Abs(py - cy) <= Recentre;
                if (near && now - _lastBuild < RebuildTicks) return _cached;
            }
            _lastBuild = now;

            var s = new TileSnapshot();
            s.Vx0 = Main.screenPosition.X / 16f;
            s.Vy0 = Main.screenPosition.Y / 16f;
            s.Vx1 = (Main.screenPosition.X + Main.screenWidth) / 16f;
            s.Vy1 = (Main.screenPosition.Y + Main.screenHeight) / 16f;

            int ox = Math.Max(0, Math.Min(px - W / 2, Main.maxTilesX - W));
            int oy = Math.Max(0, Math.Min(py - H / 2, Main.maxTilesY - H));
            s.OriginX = ox; s.OriginY = oy;

            var objs = new List<ObjRow>();

            for (int j = 0; j < H; j++) {
                int ty = oy + j;
                for (int i = 0; i < W; i++) {
                    int tx = ox + i;
                    int k = j * W + i;

                    float lum = Lighting.Brightness(tx, ty);
                    s.Light[k] = (byte)Math.Max(0, Math.Min(255, (int)(lum * 255f)));

                    bool onScreen = tx >= s.Vx0 && tx + 1 <= s.Vx1
                                 && ty >= s.Vy0 && ty + 1 <= s.Vy1;
                    if (!onScreen || lum < LightThreshold) {
                        s.Unknown[k >> 3] |= (byte)(1 << (k & 7));
                        continue;
                    }

                    var t = Main.tile[tx, ty];
                    int bits = 0;
                    byte mat = 0;
                    if (t.HasTile) {
                        ushort tt = t.TileType;
                        if (t.IsActuated) bits |= 1 << 5;
                        else if (TileID.Sets.Platforms[tt]) bits |= 1 << 1;
                        else if (Main.tileSolid[tt]) bits |= 1 << 0;

                        if (!t.IsActuated) {
                            if (TileID.Sets.IceSkateSlippery[tt]) mat = 1;
                            else if (tt == TileID.Sand) mat = 2;
                            else if (tt == TileID.Asphalt) mat = 3;
                            else if (tt == TileID.HoneyBlock) mat = 4;
                        }

                        ushort ki = tt < MaxTileType ? _kindOf[tt] : (ushort)0;
                        if (ki != 0) {
                            bool leftSame = tx > 0 && Main.tile[tx - 1, ty].HasTile
                                         && Main.tile[tx - 1, ty].TileType == tt;
                            bool upSame = ty > 0 && Main.tile[tx, ty - 1].HasTile
                                       && Main.tile[tx, ty - 1].TileType == tt;
                            if (!leftSame && !upSame) {
                                float cx2 = tx + 0.5f, cy2 = ty + 0.5f;
                                float dx = cx2 - px, dy = cy2 - py;
                                objs.Add(new ObjRow { Kind = KindNames[ki - 1], X = cx2, Y = cy2,
                                                      Dist = dx * dx + dy * dy });
                            }
                        }
                    }
                    if (t.WallType > 0) bits |= 1 << 4;
                    if (t.LiquidAmount > 0) {
                        if (t.LiquidType == LiquidID.Lava) bits |= 1 << 2;
                        else if (t.LiquidType == LiquidID.Water) bits |= 1 << 3;
                    }
                    s.Cells[k] = (byte)bits;
                    s.Mat[k] = mat;
                }
            }

            for (int i = 0; i < Main.chest.Length; i++) {
                var c = Main.chest[i];
                if (c == null || c.x < ox || c.x >= ox + W || c.y < oy || c.y >= oy + H) continue;
                float cx2 = c.x + 1f, cy2 = c.y + 1f;
                float dx = cx2 - px, dy = cy2 - py;
                objs.Add(new ObjRow { Kind = "chest", X = cx2, Y = cy2, Dist = dx * dx + dy * dy });
            }

            objs.Sort((a, b) => a.Dist != b.Dist ? a.Dist.CompareTo(b.Dist) : string.CompareOrdinal(a.Kind, b.Kind));
            s.ObjTruncated = objs.Count > ObjCap;
            if (s.ObjTruncated) objs.RemoveRange(ObjCap, objs.Count - ObjCap);
            s.Objects = objs;

            s._cellsB64 = Convert.ToBase64String(s.Cells);
            s._lightB64 = Convert.ToBase64String(s.Light);
            s._unkB64 = Convert.ToBase64String(s.Unknown);
            s._matB64 = Convert.ToBase64String(s.Mat);
            _cached = s;
            return s;
        }

        public JObject ToJson()
        {
            var objs = new JArray();
            foreach (var o in Objects)
                objs.Add(new JObject { ["kind"] = o.Kind, ["pos_tile"] = new JArray(o.X, o.Y) });

            var kinds = new JArray();
            foreach (var r in Resolved) kinds.Add(r);

            return new JObject {
                ["origin_tile"] = new JArray(OriginX, OriginY),
                ["w"] = W, ["h"] = H,
                ["cells_b64"] = _cellsB64,
                ["light_b64"] = _lightB64,
                ["unknown_b64"] = _unkB64,
                ["mat_b64"] = _matB64,
                ["objects"] = objs,
                ["objects_truncated"] = ObjTruncated,
                ["kinds_resolved"] = kinds
            };
        }
    }
}