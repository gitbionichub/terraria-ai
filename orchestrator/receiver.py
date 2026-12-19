# Замкнутый контур с явным торможением.
import json, socket

HOST, PORT = "127.0.0.1", 8765
TARGET_TILES = 20.0
BRAKE_TILES = 2.0     # начинаем тормозить до цели
STOP_TICKS = 45       # столько тиков шлём явный "стой"
TIMEOUT_TICKS = 900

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
                    print(f"Первое сообщение типа '{kind}': {raw[:160].decode('utf-8', 'replace')}")
                if kind != "state_lite":
                    continue

                tick = int(msg["tick"])
                x, y = msg["pos_tile"]
                if start_x is None:
                    start_x, start_tick = x, tick
                    print(f"Старт: x={x:.1f}, hp={msg['hp']}/{msg['max_hp']}, в руке: {msg['held']}")
                    print(f"Цель: {TARGET_TILES:.0f} тайлов, торможение с {TARGET_TILES - BRAKE_TILES:.0f}")

                passed = x - start_x
                if tick - last_report >= 60:
                    print(f"  x={x:.1f}  пройдено={passed:.1f}  hp={msg['hp']}  фаза={phase}")
                    last_report = tick

                if phase == "idle":
                    continue

                if phase == "walk" and (passed >= TARGET_TILES - BRAKE_TILES
                                        or tick - start_tick > TIMEOUT_TICKS):
                    phase = "brake"
                    brake_tick = tick
                    if tick - start_tick > TIMEOUT_TICKS:
                        print(f"Таймаут: пройдено {passed:.1f}")
                    else:
                        print(f"Торможу на {passed:.1f} тайлах")

                if phase == "brake" and tick - brake_tick > STOP_TICKS:
                    phase = "idle"
                    print(f"Остановился: пройдено {passed:.1f} тайлов. Управление у человека.")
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