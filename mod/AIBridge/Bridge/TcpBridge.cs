using System;
using System.Collections.Generic;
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
    public sealed class Command
    {
        public readonly int ActionId;
        public readonly long BasedOnTick;
        public readonly int Controls;
        public readonly bool HasAim;
        public readonly float AimX, AimY;
        public Command(int actionId, long basedOnTick, int controls, bool hasAim, float aimX, float aimY)
        {
            ActionId = actionId; BasedOnTick = basedOnTick; Controls = controls;
            HasAim = hasAim; AimX = aimX; AimY = aimY;
        }
    }

    public sealed class Applied
    {
        public readonly int ActionId;
        public readonly long BasedOnTick;
        public readonly long AppliedAtTick;
        public readonly int ControlsRequested;
        public readonly int ControlsApplied;
        public readonly bool OverrideActive;
        public Applied(int actionId, long basedOnTick, long appliedAtTick,
                       int controlsRequested, int controlsApplied, bool overrideActive)
        {
            ActionId = actionId; BasedOnTick = basedOnTick; AppliedAtTick = appliedAtTick;
            ControlsRequested = controlsRequested; ControlsApplied = controlsApplied;
            OverrideActive = overrideActive;
        }
    }

    public class TcpBridge : ModSystem
    {
        private static Thread _worker;
        private static volatile bool _run;
        private static Mod _mod;

        private static Command _command;
        private static Applied _applied;
        private static StateSnapshot _snap;

        public static Command CurrentCommand => Volatile.Read(ref _command);
        public static Applied LastApplied => Volatile.Read(ref _applied);
        public static void PublishApplied(Applied a) => Volatile.Write(ref _applied, a);

        public override void OnWorldLoad()
        {
            _mod = Mod;
            _run = true;
            Volatile.Write(ref _command, null);
            Volatile.Write(ref _applied, null);
            _worker = new Thread(Loop) { IsBackground = true, Name = "AIBridge" };
            _worker.Start();
        }

        public override void OnWorldUnload() { _run = false; }

        public static void SetSnapshot(StateSnapshot s) { Volatile.Write(ref _snap, s); }

        public static void Pump()
        {
            var cmd = CurrentCommand;
            long now = (long)Main.GameUpdateCount;
            bool active = cmd != null && now - cmd.BasedOnTick <= 15;
            AIBridgePlayer.Controls = active ? cmd.Controls : 0;
            AIBridgePlayer.Override = active;
            AIBridgePlayer.HasAim = active && cmd.HasAim;
            AIBridgePlayer.AimX = cmd != null ? cmd.AimX : 0f;
            AIBridgePlayer.AimY = cmd != null ? cmd.AimY : 0f;
            AIBridgePlayer.CurrentActionId = active ? cmd.ActionId : -1;
            AIBridgePlayer.CurrentBasedOnTick = cmd != null ? cmd.BasedOnTick : -1;
        }

        // Слияние без LINQ: свойства собираются в список вручную, затем отцепляются и переезжают.
        private static void Merge(JObject target, JObject extra)
        {
            if (extra == null) return;
            var props = new List<JProperty>();
            foreach (var p in extra.Properties()) props.Add(p);
            foreach (var p in props)
            {
                p.Remove();
                if (p.Name == "truncated" && p.Value is JObject et)
                {
                    var tt = target["truncated"] as JObject;
                    if (tt == null) { target.Add(p); continue; }
                    var subs = new List<JProperty>();
                    foreach (var q in et.Properties()) subs.Add(q);
                    foreach (var q in subs)
                    {
                        q.Remove();
                        tt.Remove(q.Name);
                        tt.Add(q);
                    }
                }
                else
                {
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

            var a = LastApplied;
            if (a != null)
            {
                jo["applied"] = new JObject
                {
                    ["action_id"] = a.ActionId,
                    ["based_on_tick"] = a.BasedOnTick,
                    ["applied_at_tick"] = a.AppliedAtTick,
                    ["controls_requested"] = a.ControlsRequested,
                    ["controls_applied"] = a.ControlsApplied,
                    ["override_active"] = a.OverrideActive
                };
            }

            string body = jo.ToString(Formatting.None);
            string extra = AgentSnapshot.JsonText;
            if (!string.IsNullOrEmpty(extra) && extra.Length >= 3 && extra[0] == '{' && body.Length >= 2)
                body = body.Substring(0, body.Length - 1) + "," + extra.Substring(1);
            return body;
        }

        private static void HandleLine(string line, long tick)
        {
            var j = JObject.Parse(line);
            string type = (string)j["type"];
            if (type == "controls" && tick - (long)(j["based_on_tick"] ?? 0) <= 9)
            {
                var aim = j["aim_tile"] as JArray;
                bool hasAim = aim != null && aim.Count == 2;
                var cmd = new Command(
                    (int)(j["action_id"] ?? 0),
                    (long)(j["based_on_tick"] ?? 0),
                    (int)(j["controls"] ?? 0),
                    hasAim,
                    hasAim ? (float)aim[0] : 0f,
                    hasAim ? (float)aim[1] : 0f);
                Volatile.Write(ref _command, cmd);
            }
            else if (type == "release_all")
            {
                Volatile.Write(ref _command, null);
            }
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
                    stream.ReadTimeout = 10;
                    using var reader = new StreamReader(stream, Encoding.UTF8);
                    using var writer = new StreamWriter(stream, new UTF8Encoding(false)) { AutoFlush = true };
                    _mod.Logger.Info("AIBridge: подключено");
                    warned = false;

                    long lastSend = -100;
                    while (_run)
                    {
                        long tick = (long)Main.GameUpdateCount;
                        var s = Volatile.Read(ref _snap);
                        if (s != null && tick - lastSend >= 3)
                        {
                            lastSend = tick;
                            writer.WriteLine(Compose(s));
                        }

                        // ReadLine вычитывает все строки из буфера StreamReader,
                        // не полагаясь на DataAvailable. Таймаут 10 мс не даёт заблокировать отправку.
                        try
                        {
                            string line = reader.ReadLine();
                            if (line == null) break;
                            HandleLine(line, tick);
                        }
                        catch (TimeoutException) { }
                        catch (IOException) { }
                    }
                }
                catch (Exception e)
                {
                    if (!warned) { _mod?.Logger.Info("AIBridge: связь — " + e.Message); warned = true; }
                }

                Volatile.Write(ref _command, null);
                if (_run) Thread.Sleep(1000);
            }
        }
    }
}