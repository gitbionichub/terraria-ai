# Торможение считается из скорости и трения, а не подбирается константой.
import json, socket

HOST, PORT = "127.0.0.1", 8765
TARGET_TILES = 20.0
LATENCY_S = 0.12       # запас на задержку команды
MIN_DECEL = 0.5        # тайлов/сек², защита от деления на ноль
MAX_BRAKE = 40.0
STOP_V = 0.3           # считаем что встали, если скорость ниже
BRAKE_TIMEOUT = 300

srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((HOST, PORT))
srv.listen(1)
print(f"Жду мод на {HOST}:{PORT}. Запусти игру и войди в мир.")

while True:
    conn, addr = srv.accept()
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    print("Мод подключился:", addr)
    buf = b""
    start_x = start_tick = brake_tick = None
    seq = 0
    phase = "walk"
    last_report = -999
    shown = set()
    try:
        while True:
            data = conn.recv(65536)
            if not data:
                break
            buf += data
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    msg = json.loads(raw)
                except ValueError:
                    print("НЕ JSON:", raw[:120])
                    continue

                kind = msg.get("type")
                if kind not in shown:
                    shown.add(kind)
                    print(f"Первое сообщение типа '{kind}'")
                if kind != "state_lite":
                    continue

                tick = int(msg["tick"])
                x, y = msg["pos_tile"]
                vx = abs(msg["vel_tps"][0])
                body = msg.get("body") or {}
                decel = max(float(body.get("run_slowdown", 45.0)), MIN_DECEL)
                brake_dist = min(vx * vx / (2 * decel) + vx * LATENCY_S, MAX_BRAKE)

                if start_x is None:
                    start_x, start_tick = x, tick
                    w = msg.get("weapon") or {}
                    print(f"Старт: x={x:.1f}, hp={msg['hp']}/{msg['max_hp']}")
                    print(f"  оружие: {w.get('name')} / {w.get('damage_type')} / channel={w.get('channel')}")
                    print(f"  тело: max_run={body.get('max_run_speed', 0):.2f} т/с, трение={decel:.2f} т/с²")
                    print(f"  цель: пройти {TARGET_TILES:.0f} тайлов")

                passed = x - start_x
                remaining = TARGET_TILES - passed

                if tick - last_report >= 60:
                    print(f"  x={x:.1f} пройдено={passed:.1f} v={vx:.1f} трение={decel:.1f} "
                          f"торм.путь={brake_dist:.1f} фаза={phase}")
                    last_report = tick

                if phase == "idle":
                    continue

                if phase == "walk" and (remaining <= brake_dist
                                        or tick - start_tick > 900):
                    phase = "brake"
                    brake_tick = tick
                    if tick - start_tick > 900:
                        print(f"Таймаут: пройдено {passed:.1f}")
                    else:
                        print(f"Торможу: пройдено={passed:.1f} v={vx:.1f} "
                              f"трение={decel:.1f} расчётный путь={brake_dist:.1f}")

                if phase == "brake" and (vx < STOP_V or tick - brake_tick > BRAKE_TIMEOUT):
                    phase = "idle"
                    print(f"Остановился: пройдено {passed:.1f} "
                          f"(цель {TARGET_TILES:.0f}, ошибка {passed - TARGET_TILES:+.1f}). "
                          f"Управление у человека.")
                    continue

                mask = 2 if phase == "walk" else 0
                cmd = {"schema_version": 1, "run_id": "dev-001", "seq": seq,
                       "based_on_tick": tick, "type": "controls",
                       "controls": mask, "aim_tile": None, "select_slot": -1}
                seq += 1
                conn.sendall((json.dumps(cmd) + "\n").encode("utf-8"))
    except OSError as e:
        print("Связь прервана:", e)
    finally:
        conn.close()
        print("Жду новое подключение...")