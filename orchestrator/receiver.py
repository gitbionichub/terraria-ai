# Замкнутый контур: идём вправо, пока не пройдём 20 тайлов от старта.
import json, socket

HOST, PORT = "127.0.0.1", 8765
TARGET_TILES = 20.0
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
    start_x = None
    target = None
    seq = 0
    done = False
    last_report = -999
    try:
        while True:
            data = conn.recv(65536)
            if not data:
                break
            buf += data
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if msg.get("type") != "state_lite":
                    continue

                tick = int(msg["tick"])
                x, y = msg["pos_tile"]
                if start_x is None:
                    start_x = x
                    target = x + TARGET_TILES
                    print(f"Старт: x={x:.1f}, hp={msg['hp']}/{msg['max_hp']}, в руке: {msg['held']}")
                    print(f"Цель: x={target:.1f}")

                passed = x - start_x
                if tick - last_report >= 60:
                    print(f"  x={x:.1f}  пройдено={passed:.1f}  hp={msg['hp']}")
                    last_report = tick

                if done:
                    continue
                if passed >= TARGET_TILES:
                    done = True
                    print(f"Цель достигнута: пройдено {passed:.1f} тайлов. Управление у человека.")
                    continue
                if tick - (target and 0 or 0) > 0 and passed < TARGET_TILES and (tick % 1) == 0:
                    pass
                cmd = {
                    "schema_version": 1, "run_id": "dev-001", "seq": seq,
                    "based_on_tick": tick, "type": "controls",
                    "controls": 2, "aim_tile": None, "select_slot": -1,
                }
                seq += 1
                conn.sendall((json.dumps(cmd) + "\n").encode("utf-8"))
    except OSError as e:
        print("Связь прервана:", e)
    finally:
        conn.close()
        print("Жду новое подключение...")