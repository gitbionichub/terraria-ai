"""Транспорт, показ, диагностика. Проверки — в protocol, запись — в recorder."""
import ctypes, json, math, os, socket, threading, time
from collections import deque

from protocol import Protocol
from recorder import Recorder

HOST, PORT = "127.0.0.1", 8765
ROOT = os.path.dirname(os.path.abspath(__file__))
MAP_DIR = os.path.join(ROOT, "maps")
KEYS_SHOT = (0x2C, 0x7B)      # PrintScreen, F12
KEY_AIM = 0x78                # F9
SHAPE_EVERY = 20              # полная проверка схемы раз в 20 кадров (1 Гц)
KIN_TAGS = ("plr", "ent", "proj", "pick")

OBJ_SYM = {"chest": "C", "workbench": "W", "furnace": "F", "anvil": "A", "table": "T",
           "door": "D", "door_open": "O", "loom": "L", "sawmill": "S", "keg": "K",
           "bottle": "b", "tinkerer": "R"}

pending_shot = False
pending_aim = False


def watch_keys():
    global pending_shot, pending_aim
    u = ctypes.windll.user32
    last = 0.0
    while True:
        now = time.time()
        for vk in KEYS_SHOT:
            if u.GetAsyncKeyState(vk) & 0x8000 and now - last > 1.0:
                last = now; pending_shot = True
        if u.GetAsyncKeyState(KEY_AIM) & 0x8000 and now - last > 1.0:
            last = now; pending_aim = True
        time.sleep(0.02)


threading.Thread(target=watch_keys, daemon=True).start()
os.makedirs(MAP_DIR, exist_ok=True)


def mark(e):
    if e.get("boss"): return 'B'
    if e.get("town_npc"): return 'n'
    if e.get("friendly"): return 'f'
    if e.get("contact_damage", 0) <= 0: return 'c'
    return 'e'


def kind(e):
    return {'B': "босс", 'n': "горожанин", 'f': "мирный", 'c': "зверушка", 'e': "враг"}[mark(e)]


def pick_sym(p):
    if p.get("heal_life", 0) > 0 or p.get("heal_mana", 0) > 0: return 'P'
    if p.get("coin_value", 0) > 0: return '$'
    return 'p'


def med(dq):
    s = sorted(dq); return s[len(s) // 2]


def render(msg):
    import base64
    tl = msg.get("tiles") or {}
    if not tl:
        return ["нет тайлов"]
    w, h = tl["w"], tl["h"]; ox, oy = tl["origin_tile"]
    cells = base64.b64decode(tl["cells_b64"])
    unk = base64.b64decode(tl["unknown_b64"])
    mat = base64.b64decode(tl["mat_b64"]) if tl.get("mat_b64") else b""
    x, y = msg["pos_tile"]; px, py = int(x), int(y)
    marks = {}
    for o in (tl.get("objects") or []):
        marks[(int(o["pos_tile"][0]), int(o["pos_tile"][1]))] = OBJ_SYM.get(o["kind"], '?')
    for p in (msg.get("pickups") or []):
        marks[(int(p["pos_tile"][0]), int(p["pos_tile"][1]))] = pick_sym(p)
    for p in (msg.get("projectiles") or []):
        marks[(int(p["pos_tile"][0]), int(p["pos_tile"][1]))] = 'H' if p.get("is_hook") else ('*' if p["hostile"] else '+')
    for e in (msg.get("entities") or []):
        marks[(int(e["pos_tile"][0]), int(e["pos_tile"][1]))] = mark(e)
    ruler = "".join('+' if (ox + i) % 10 == 0 else '-' for i in range(w))
    out = ["     " + ruler]
    for ty in range(oy, oy + h):
        row = []
        for tx in range(ox, ox + w):
            if (tx, ty) == (px, py): row.append('@'); continue
            if (tx, ty) in marks: row.append(marks[(tx, ty)]); continue
            k = (ty - oy) * w + (tx - ox)
            if (unk[k >> 3] >> (k & 7)) & 1: row.append('?'); continue
            c = cells[k]
            if c & 4: row.append('!')
            elif c & 8: row.append('~')
            elif c & 1: row.append({1: 'i', 2: 's', 3: 'a', 4: 'h'}.get(mat[k] if mat else 0, '#'))
            elif c & 2: row.append('=')
            elif c & 16: row.append('.')
            else: row.append(' ')
        out.append(f"{ty:4d} " + "".join(row))
    out.append("     " + ruler)
    return out


proto = Protocol()
srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((HOST, PORT)); srv.listen(1)
print(f"Жду мод на {HOST}:{PORT}")
print("PrintScreen/F12 — эталонный кадр. F9 — тест прицела.")

while True:
    conn, addr = srv.accept()
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    rec = Recorder()
    print("Мод подключился:", addr, "| запись:", rec.dir)
    buf = b""; last_tick = -1; last_report = -999; last_kin = -999
    frames = shots = 0; fails = []
    prev = {}; prev_tick = None
    kin = {t: {"r": deque(maxlen=2000), "n": 0, "blocked": 0} for t in KIN_TAGS}
    sx_ok = sx_bad = sy_ok = sy_bad = 0
    aim_left = 0; aim_target = None; aim_angles = []

    def bad(key, msg=None):
        if key not in fails:
            fails.append(key); print("  ПРОВАЛ:", msg or key)

    def send(obj):
        rec.action(obj)
        try:
            conn.sendall((json.dumps(obj) + "\n").encode("utf-8"))
        except OSError as e:
            print("  отправка не удалась:", e)

    def kin_line():
        parts = []
        for t in KIN_TAGS:
            k = kin[t]
            if len(k["r"]) >= 50:
                parts.append(f"{t}={med(k['r']):.2f} n={k['n']} блок={k['blocked']*100//max(1,k['n'])}%")
        return " | ".join(parts) if parts else "мало данных"

    try:
        while True:
            data = conn.recv(65536)
            if not data: break
            buf += data
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                raw = raw.strip()
                if not raw: continue
                try:
                    m = json.loads(raw)
                except ValueError:
                    bad("не JSON"); continue
                if m.get("type") != "state_lite": continue

                tick = int(m["tick"])
                if tick == last_tick: continue
                if tick < last_tick:
                    print(f"  мир перезапущен {last_tick}->{tick}")
                    prev = {}; prev_tick = None
                last_tick = tick; frames += 1
                rec.state(m)

                for p in proto.meaning(m, heavy=(frames % SHAPE_EVERY == 0)):
                    bad(p)
                if frames % SHAPE_EVERY == 0:
                    for p in proto.shape(m):
                        bad("схема: " + p)

                ents = m.get("entities") or []
                projs = m.get("projectiles") or []
                picks = m.get("pickups") or []
                x, y = m["pos_tile"]

                cur = {("plr", -1): (-1, x, y, m["vel_tps"][0], m["vel_tps"][1])}
                for tag, lst in (("ent", ents), ("proj", projs), ("pick", picks)):
                    for r in lst:
                        tid = r.get("type_id", r.get("item_id", 0))
                        cur[(tag, r["id"])] = (tid, r["pos_tile"][0], r["pos_tile"][1],
                                               r["vel_tps"][0], r["vel_tps"][1])
                if prev_tick is not None:
                    dt = (tick - prev_tick) / 60.0
                    if 0 < dt <= 0.5:
                        for (tag, _id), (tid, cx, cy, cvx, cvy) in cur.items():
                            p = prev.get((tag, _id))
                            if p is None or p[0] != tid: continue
                            _, px_, py_, pvx, pvy = p
                            dx, dy = cx - px_, cy - py_
                            ex, ey = (pvx + cvx) * 0.5 * dt, (pvy + cvy) * 0.5 * dt
                            den = math.hypot(ex, ey)
                            if den > 0.15:
                                r = math.hypot(dx, dy) / den
                                if r <= 4.0:
                                    k = kin[tag]; k["n"] += 1; k["r"].append(r)
                                    if r < 0.25: k["blocked"] += 1
                            if abs(ex) > 0.2 and abs(dx) > 0.05:
                                if (ex > 0) == (dx > 0): sx_ok += 1
                                else: sx_bad += 1
                            if abs(ey) > 0.2 and abs(dy) > 0.05:
                                if (ey > 0) == (dy > 0): sy_ok += 1
                                else: sy_bad += 1
                prev, prev_tick = cur, tick

                if tick - last_kin >= 600:
                    last_kin = tick
                    print(f"  кинематика: {kin_line()}")
                    for t in KIN_TAGS:
                        k = kin[t]
                        if k["n"] >= 300 and len(k["r"]) >= 50:
                            v = med(k["r"])
                            if not (0.7 <= v <= 1.4):
                                bad(f"kin_scale_{t}", f"кинематика {t}: медиана {v:.2f}")

                if pending_aim:
                    pending_aim = False
                    aim_target = (x + 10.0, y - 10.0); aim_left = 12; aim_angles = []
                    print(f"  ТЕСТ ПРИЦЕЛА: цель ({aim_target[0]:.1f},{aim_target[1]:.1f})")
                if aim_left > 0 and aim_target:
                    send({"type": "controls", "based_on_tick": tick,
                          "controls": 32, "aim_tile": list(aim_target)})
                    aim_left -= 1
                    if aim_left == 0:
                        send({"type": "release_all", "based_on_tick": tick})
                    for p in projs:
                        if p.get("hostile") or p.get("is_hook"): continue
                        vx, vy = p["vel_tps"]
                        if math.hypot(vx, vy) < 3: continue
                        ex, ey = aim_target[0] - x, aim_target[1] - y
                        dot = (vx*ex + vy*ey) / (math.hypot(vx, vy) * math.hypot(ex, ey))
                        ang = math.degrees(math.acos(max(-1.0, min(1.0, dot))))
                        aim_angles.append(ang)
                        print(f"    {p['name']} угол от прицела {ang:.1f}°")

                if tick - last_report >= 60:
                    last_report = tick
                    g = {}
                    for e in ents: g.setdefault(kind(e), []).append(e)
                    s = " ".join(f"{k}={len(v)}" for k, v in sorted(g.items()))
                    wd = m.get("world") or {}
                    print(f"t={tick} x={x:.1f} y={y:.1f} hp={m['hp']}/{m['max_hp']} "
                          f"{wd.get('time_of_day','?')}/{wd.get('depth','?')} "
                          f"снарядов={len(projs)} дропов={len(picks)} {s or 'пусто'}")

                if not pending_shot: continue
                pending_shot = False
                shots += 1
                name = f"shot_{shots:02d}_t{tick}"
                path = rec.fixture(m, name)
                errs = proto.shape(m, limit=20) + proto.meaning(m, heavy=True)
                with open(os.path.join(MAP_DIR, name + ".txt"), "w", encoding="utf-8") as f:
                    f.write(f"СРЕЗ {shots} tick={tick} pos=({x:.2f},{y:.2f})\n")
                    f.write(f"hp={m['hp']}/{m['max_hp']} защита={m.get('defense')} "
                            f"оружие={m.get('held')}\n")
                    f.write(f"обрезка={m.get('truncated')}\n")
                    f.write("\n".join(render(m)) + "\n")
                    for e in ents:
                        f.write(f"{mark(e)} {e['name']} at {e['pos_tile']}\n")
                    for p in picks:
                        f.write(f"дроп {p['name']} x{p['stack']} at {p['pos_tile']}\n")
                print(f"  >>> КАДР {shots}: {os.path.basename(path)}")
                if errs:
                    for e in errs[:10]:
                        print("      НЕСООТВЕТСТВИЕ:", e)
                else:
                    print("      соответствует схеме и инвариантам")
    except OSError as e:
        print("Связь прервана:", e)
    finally:
        conn.close(); rec.close()
        print(f"КИНЕМАТИКА: {kin_line()}")
        if aim_angles:
            print(f"ПРИЦЕЛ: проб {len(aim_angles)}, медианный угол {med(aim_angles):.1f}°")
        print(f"ИТОГ: кадров {frames}, эталонов {shots}, нарушений {len(fails)}")
        print(f"ЗАПИСЬ: {rec.n_state} состояний, {rec.n_action} команд → {rec.dir}")
        if fails:
            print("нарушения:", "; ".join(fails[:15]))
        else:
            print("Все проверки пройдены.")
        print("Жду новое подключение...")