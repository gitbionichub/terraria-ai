using System;
using System.IO;
using System.Linq;
using System.Net.Sockets;
using System.Text;
using System.Threading;
using Newtonsoft.Json;
using Newtonsoft.Json.Linq;
using Terraria;
using Terraria.ModLoader;
using AIBridge.Content;

namespace AIBridge.Bridge
{
    public class TcpBridge : ModSystem
    {
        private static Thread _worker;
        private static volatile bool _run;
        private static Mod _mod;

        private static int _controls;
        private static long _commandTick;
        private static bool _hasCommand;
        private static StateSnapshot _snap;

        public static float AimX, AimY;
        public static bool HasAim;

        public override void OnWorldLoad()
        {
            _mod = Mod;
            _run = true;
            _hasCommand = false;
            HasAim = false;
            _worker = new Thread(Loop) { IsBackground = true, Name = "AIBridge" };
            _worker.Start();
        }

        public override void OnWorldUnload() { _run = false; }

        public static void SetSnapshot(StateSnapshot s) { _snap = s; }

        public static void Pump()
        {
            long age = (long)Main.GameUpdateCount - _commandTick;
            if (_hasCommand && age <= 15) {
                AIBridgePlayer.Controls = _controls;
                AIBridgePlayer.Override = true;
            } else {
                AIBridgePlayer.Controls = 0;
                AIBridgePlayer.Override = false;
                HasAim = false;
            }
        }

        private static void Merge(JObject target, JObject extra)
        {
            if (extra == null) return;
            foreach (var p in extra.Properties().ToList()) {
                p.Remove();
                if (p.Name == "truncated" && p.Value is JObject et) {
                    var tt = target["truncated"] as JObject;
                    if (tt == null) { target.Add(p); continue; }
                    foreach (var q in et.Properties().ToList()) {
                        q.Remove();
                        tt.Remove(q.Name);
                        tt.Add(q);
                    }
                } else {
                    target.Remove(p.Name);
                    target.Add(p);
                }
            }
        }

        private static string Compose(StateSnapshot s)
        {
            var jo = s.ToJson();
            Merge(jo, ProjectileSnapshot.Latest?.ToJson());
            Merge(jo, PickupSnapshot.Latest?.ToJson());
            jo["aim_active"] = HasAim;
            if (HasAim) jo["aim_tile"] = new JArray(AimX, AimY);

            string body = jo.ToString(Formatting.None);
            string extra = AgentSnapshot.JsonText;
            if (!string.IsNullOrEmpty(extra) && extra.Length >= 3 && extra[0] == '{' && body.Length >= 2)
                body = body.Substring(0, body.Length - 1) + "," + extra.Substring(1);
            return body;
        }

        private static void Loop()
        {
            bool warned = false;
            while (_run)
            {
                try
                {
                    using var client = new TcpClient();
                    client.Connect("127.0.0.1", 8765);
                    client.NoDelay = true;
                    using var stream = client.GetStream();
                    using var reader = new StreamReader(stream, Encoding.UTF8);
                    using var writer = new StreamWriter(stream, new UTF8Encoding(false)) { AutoFlush = true };
                    _mod.Logger.Info("AIBridge: подключено");
                    warned = false;

                    long lastSend = -100;
                    while (_run)
                    {
                        long tick = (long)Main.GameUpdateCount;
                        var s = _snap;
                        if (s != null && tick - lastSend >= 3)
                        {
                            lastSend = tick;
                            writer.WriteLine(Compose(s));
                        }

                        if (stream.DataAvailable)
                        {
                            string line = reader.ReadLine();
                            if (line == null) break;
                            var j = JObject.Parse(line);
                            string type = (string)j["type"];
                            if (type == "controls" && tick - (long)(j["based_on_tick"] ?? 0) <= 9)
                            {
                                _controls = (int)(j["controls"] ?? 0);
                                var aim = j["aim_tile"] as JArray;
                                if (aim != null && aim.Count == 2) {
                                    AimX = (float)aim[0];
                                    AimY = (float)aim[1];
                                    HasAim = true;
                                } else HasAim = false;
                                _commandTick = tick;
                                _hasCommand = true;
                            }
                            else if (type == "release_all")
                            {
                                _controls = 0;
                                HasAim = false;
                                _commandTick = tick;
                                _hasCommand = true;
                            }
                        }
                        else Thread.Sleep(10);
                    }
                }
                catch (Exception e)
                {
                    if (!warned) { _mod?.Logger.Info("AIBridge: связь — " + e.Message); warned = true; }
                }

                _hasCommand = false;
                _controls = 0;
                HasAim = false;
                if (_run) Thread.Sleep(1000);
            }
        }
    }
}