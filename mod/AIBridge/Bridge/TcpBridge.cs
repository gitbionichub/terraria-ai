using System;
using System.IO;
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
    // Вся работа с сетью — в фоновом потоке. Игровой тик не блокируется.
    public class TcpBridge : ModSystem
    {
        private static Thread _worker;
        private static volatile bool _run;
        private static Mod _mod;

        private static int _controls;
        private static long _commandTick;

        public override void OnWorldLoad()
        {
            _mod = Mod;
            _run = true;
            _worker = new Thread(Loop) { IsBackground = true, Name = "AIBridge" };
            _worker.Start();
        }

        public override void OnWorldUnload() { _run = false; }

        // Вызывается из игрового потока. Нет свежей команды — управление у человека.
        public static void Pump()
        {
            long age = (long)Main.GameUpdateCount - _commandTick;
            if (_commandTick != 0 && age <= 15) {
                AIBridgePlayer.Controls = _controls;
                AIBridgePlayer.Override = true;
            } else {
                AIBridgePlayer.Controls = 0;
                AIBridgePlayer.Override = false;
            }
        }

        private static void Loop()
        {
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

                    long lastSend = -100;
                    while (_run)
                    {
                        long tick = (long)Main.GameUpdateCount;
                        if (tick - lastSend >= 3)
                        {
                            lastSend = tick;
                            writer.WriteLine(new JObject {
                                ["schema_version"] = 1, ["type"] = "hello", ["tick"] = tick
                            }.ToString(Formatting.None));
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
                                _commandTick = tick;
                            }
                            else if (type == "release_all")
                            {
                                _controls = 0;
                                _commandTick = tick;
                            }
                        }
                        else Thread.Sleep(2);
                    }
                }
                catch (Exception e) { _mod?.Logger.Info("AIBridge: связь — " + e.Message); }

                _controls = 0;
                _commandTick = 0;
                if (_run) Thread.Sleep(1000);
            }
        }
    }
}