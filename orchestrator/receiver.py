# Срезы по PrintScreen/F12. Тест прицела по F9.
import base64, ctypes, json, math, os, socket, threading, time
from collections import deque

HOST, PORT = "127.0.0.1", 8765
MAP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maps")
KEYS = (0x2C, 0x7B)
AIM_KEY = 0x78
CAP, OBJ_CAP, BOSS_CAP, PROJ_CAP, PICK_CAP = 12, 32, 4, 10, 16
VP_SLACK = 6
DEPTHS = {"surface", "underground", "cavern", "underworld"}
KIN_TAGS = ("plr", "ent", "proj", "pick")

OBJ_SYM = {"chest":"C","workbench":"W","furnace":"F","anvil":"A","table":"T",
           "door":"D","door_open":"O","loom":"L","sawmill":"S","keg":"K",
           "bottle":"b","tinkerer":"R"}

LEGEND = [
    "легенда: @ игрок B босс e враг c зверь n горожанин f мирный",
    "  # твердь = платформа ! лава ~ вода . стена ? темно | i лёд s песок a асфальт h мёд",
    "  * враж.снаряд + свой снаряд H крюк | p дроп P лечение $ монета",
    "  C сундук W верстак F печь A наковальня T стол D дверь O откр.дверь",
    "  L ткацк S пилорама K бочка b бутыль R мастерская",
]

pending = False
aim_req = False

def watch_keys():
    global pending, aim_req
    u = ctypes.windll.user32
    last = 0.0
    while True:
        for vk in KEYS:
            if u.GetAsyncKeyState(vk) & 0x8000:
                now = time.time()
                if now - last > 1.0:
                    last = now; pending = True
                break
        if u.GetAsyncKeyState(AIM_KEY) & 0x8000:
            now = time.time()
            if now - last > 1.0:
                last = now; aim_req = True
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
    return {'B':"босс",'n':"горожанин",'f':"мирный",'c':"зверушка",'e':"враг"}[mark(e)]

def pick_sym(p):
    if p.get("heal_life", 0) > 0 or p.get("heal_mana", 0) > 0: return 'P'
    if p.get("coin_value", 0) > 0: return '$'
    return 'p'

def med(dq):
    s = sorted(dq); return s[len(s)//2]

srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((HOST, PORT)); srv.listen(1)
print(f"Жду мод на {HOST}:{PORT}")
print("PrintScreen/F12 — срез. F9 — тест прицела (выстрел в точку выше-правее).")

while True:
    conn, addr = srv.accept()
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    print("Мод подключился:", addr)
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
        try: conn.sendall((json.dumps(obj) + "\n").encode("utf-8"))
        except OSError as e: print("  отправка не удалась:", e)

    def kin_line():
        out = []
        for t in KIN_TAGS:
            k = kin[t]
            if len(k["r"]) >= 50:
                out.append(f"{t}={med(k['r']):.2f} n={k['n']} блок={k['blocked']*100//max(1,k['n'])}%")
        return " | ".join(out) if out else "мало данных"

    try:
        while True:
            data = conn.recv(65536)
            if not data: break
            buf += data
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                raw = raw.strip()
                if not raw: continue
                try: m = json.loads(raw)
                except ValueError: bad("не JSON"); continue
                if m.get("type") != "state_lite": continue

                tick = int(m["tick"])
                if tick == last_tick: continue
                if tick < last_tick:
                    print(f"  мир перезапущен {last_tick}->{tick}")
                    prev = {}; prev_tick = None
                last_tick = tick; frames += 1

                ents = m.get("entities") or []
                projs = m.get("projectiles") or []
                picks = m.get("pickups") or []
                hooks = m.get("hooks") or []
                x, y = m["pos_tile"]

                if m["hp"] > m["max_hp"]: bad("hp>max_hp")
                if m.get("mana", 0) > m.get("max_mana", 0): bad("mana>max_mana")
                for nm, lst, cap in (("сущностей", ents, CAP), ("снарядов", projs, PROJ_CAP),
                                     ("дропов", picks, PICK_CAP)):
                    if len(lst) > cap: bad(f"{nm} больше лимита")
                    if len({r["id"] for r in lst}) != len(lst): bad(f"повтор id: {nm}")

                # тест прицела
                if aim_req:
                    aim_req = False
                    aim_target = (x + 10.0, y - 10.0)
                    aim_left = 12
                    aim_angles = []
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
                        dot = (vx*ex + vy*ey) / (math.hypot(vx,vy) * math.hypot(ex,ey))
                        ang = math.degrees(math.acos(max(-1.0, min(1.0, dot))))
                        aim_angles.append(ang)
                        print(f"    снаряд {p['name']} угол от прицела {ang:.1f}°")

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
                    if sx_ok + sx_bad >= 100 and sx_bad/(sx_ok+sx_bad) > 0.2: bad("kin_sign_x")
                    if sy_ok + sy_bad >= 100 and sy_bad/(sy_ok+sy_bad) > 0.2: bad("kin_sign_y")
                    if len(aim_angles) >= 3 and med(aim_angles) > 25:
                        bad("aim_dir", f"прицел: медианный угол {med(aim_angles):.1f}°")

                if tick - last_report >= 60:
                    last_report = tick
                    g = {}
                    for e in ents: g.setdefault(kind(e), []).append(e)
                    s = " ".join(f"{k}={len(v)}" for k, v in sorted(g.items()))
                    wd = m.get("world") or {}
                    print(f"t={tick} x={x:.1f} y={y:.1f} hp={m['hp']}/{m['max_hp']} "
                          f"{wd.get('time_of_day','?')}/{wd.get('depth','?')} "
                          f"снарядов={len(projs)} крюков={len(hooks)} дропов={len(picks)} {s or 'пусто'}")

                if not pending: continue
                pending = False

                tl = m.get("tiles")
                if not tl: bad("нет tiles"); continue
                w, h = tl["w"], tl["h"]; ox, oy = tl["origin_tile"]
                cells = base64.b64decode(tl["cells_b64"])
                light = base64.b64decode(tl["light_b64"])
                unk = base64.b64decode(tl["unknown_b64"])
                mat = base64.b64decode(tl["mat_b64"]) if tl.get("mat_b64") else b""
                objs = tl.get("objects") or []
                kinds = tl.get("kinds_resolved") or []
                if len(cells) != w*h: bad("cells длина")
                if len(light) != w*h: bad("light длина")
                if len(unk) != (w*h+7)//8: bad("unknown длина")
                if mat and len(mat) != w*h: bad("mat длина")
                if len(objs) > OBJ_CAP: bad("объектов больше лимита")
                for o in objs:
                    if o["kind"] not in OBJ_SYM: bad(f"неизвестный вид {o['kind']}")
                    if min(o["pos_tile"]) < 0: bad("отрицательные координаты объекта")

                trunc = m.get("truncated") or {}
                for key, lst, cap in (("entities", ents, CAP), ("objects", objs, OBJ_CAP),
                                      ("projectiles", projs, PROJ_CAP), ("pickups", picks, PICK_CAP)):
                    if key not in trunc: bad(f"нет флага truncated.{key}")
                    if trunc.get(key) and len(lst) != cap:
                        bad(f"truncated.{key}", f"truncated.{key}=true, но не на лимите")

                for f in ("mana","max_mana","breath","defense","dead","wet","lava_wet",
                          "respawn_timer","inventory","equipment","buffs","world",
                          "projectiles","pickups","hooks"):
                    if f not in m: bad(f"нет поля {f}")

                world = m.get("world") or {}
                if world:
                    if world.get("time_of_day") not in ("day","night"): bad("time_of_day неверен")
                    if not (0 <= world.get("time_fraction", -1) <= 1): bad("time_fraction вне 0..1")
                    if world.get("depth") not in DEPTHS: bad("depth неверен")
                    if not isinstance(world.get("biome"), list): bad("biome не список")

                inv = m.get("inventory") or []
                eq = m.get("equipment") or []
                buffs = m.get("buffs") or []
                if len({i["slot"] for i in inv}) != len(inv): bad("повтор слотов инвентаря")
                if len({i["slot"] for i in eq}) != len(eq): bad("повтор слотов экипировки")
                for i in inv:
                    if i["stack"] <= 0: bad("нулевой стек")
                    if not i["name"]: bad("пустое имя предмета")
                for b in buffs:
                    if b["ticks_left"] <= 0: bad("бафф с нулевым временем")

                bosses = m.get("bosses") or []
                if len(bosses) > BOSS_CAP: bad("боссов больше лимита")
                vp = (m.get("perception") or {}).get("viewport_tile")
                if vp:
                    for r in ents + projs + picks:
                        ex, ey = r["pos_tile"]
                        if not (vp[0]-VP_SLACK <= ex <= vp[2]+VP_SLACK
                                and vp[1]-VP_SLACK <= ey <= vp[3]+VP_SLACK):
                            bad("вне поля зрения", f"{r.get('name','?')} вне поля зрения")
                vis = any(b["on_screen"] for b in bosses)
                eb = any(e.get("boss") for e in ents)
                if vis and not eb: bad("босс видим, но не в entities")
                if eb and not vis: bad("босс в entities, но не видим")

                for p in projs:
                    if min(p["size_tile"]) <= 0: bad("нулевой габарит снаряда")
                    if not p["name"]: bad("пустое имя снаряда")
                    for f in ("ai_style","no_gravity","tile_collide","penetrate"):
                        if f not in p: bad(f"нет примитива {f}")
                    if p["hostile"] and p["damage"] <= 0: bad("враж.снаряд без урона")
                for hk in hooks:
                    if hk["state"] not in (0,1,2): bad("неизвестное состояние крюка")
                    if hk["rope_tile"] < 0: bad("отрицательная длина троса")
                for p in picks:
                    if p["stack"] <= 0: bad("дроп с нулевым стеком")
                    if not p["name"]: bad("пустое имя дропа")
                    if min(p["pos_tile"]) < 0: bad("отрицательные координаты дропа")
                    if p["heal_life"] < 0 or p["heal_mana"] < 0: bad("отрицательное лечение")
                    if p["coin_value"] < 0: bad("отрицательная стоимость")

                px, py = int(x), int(y)
                wp = m.get("weapon") or {}
                marks = {}
                for o in objs:
                    marks[(int(o["pos_tile"][0]), int(o["pos_tile"][1]))] = OBJ_SYM.get(o["kind"], '?')
                for p in picks:
                    marks[(int(p["pos_tile"][0]), int(p["pos_tile"][1]))] = pick_sym(p)
                for p in projs:
                    sym = 'H' if p.get("is_hook") else ('*' if p["hostile"] else '+')
                    marks[(int(p["pos_tile"][0]), int(p["pos_tile"][1]))] = sym
                for hk in hooks:
                    marks[(int(hk["pos_tile"][0]), int(hk["pos_tile"][1]))] = 'H'
                for e in ents:
                    marks[(int(e["pos_tile"][0]), int(e["pos_tile"][1]))] = mark(e)

                ruler = "".join('+' if (ox+i) % 10 == 0 else '-' for i in range(w))
                lines = [
                    f"СРЕЗ {shots+1} tick={tick} pos=({x:.2f},{y:.2f})",
                    f"hp={m['hp']}/{m['max_hp']} мана={m.get('mana')}/{m.get('max_mana')} "
                    f"дыхание={m.get('breath')} защита={m.get('defense')}",
                    f"мокрый={m.get('wet')} в_лаве={m.get('lava_wet')} мёртв={m.get('dead')}",
                    f"МИР: {world.get('time_of_day')} доля={world.get('time_fraction')} "
                    f"глубина={world.get('depth')} биомы={world.get('biome')}",
                    f"окно origin=({ox},{oy}) {w}x{h} экран={vp}",
                    f"ОРУЖИЕ: {m.get('held')} | {wp.get('damage_type')} урон={wp.get('damage')} "
                    f"use_time={wp.get('use_time')} shoot={wp.get('shoot')}",
                    f"прицел активен={m.get('aim_active')} точка={m.get('aim_tile')}",
                    f"обрезка: {trunc}",
                    f"кинематика: {kin_line()}",
                ] + LEGEND + [
                    f"виды: {', '.join(kinds) if kinds else '(пусто)'}",
                    "", "     " + ruler,
                ]
                for ty in range(oy, oy+h):
                    row = []
                    for tx in range(ox, ox+w):
                        if (tx, ty) == (px, py): row.append('@'); continue
                        if (tx, ty) in marks: row.append(marks[(tx, ty)]); continue
                        k = (ty-oy)*w + (tx-ox)
                        if (unk[k>>3] >> (k&7)) & 1: row.append('?'); continue
                        c = cells[k]
                        if c & 4: row.append('!')
                        elif c & 8: row.append('~')
                        elif c & 1:
                            mc = mat[k] if mat else 0
                            row.append({1:'i',2:'s',3:'a',4:'h'}.get(mc, '#'))
                        elif c & 2: row.append('=')
                        elif c & 16: row.append('.')
                        else: row.append(' ')
                    lines.append(f"{ty:4d} " + "".join(row))
                lines.append("     " + ruler)

                lines.append(f"КРЮКИ ({len(hooks)}):")
                for hk in hooks:
                    st = {0:"летит",1:"возвращается",2:"зацеплен"}.get(hk["state"], "?")
                    lines.append(f"  {st} at ({hk['pos_tile'][0]:.1f},{hk['pos_tile'][1]:.1f}) "
                                 f"трос={hk['rope_tile']}")
                lines.append(f"СНАРЯДЫ ({len(projs)}):")
                for p in projs:
                    tag = "враж" if p["hostile"] else "свой"
                    lines.append(f"  {tag} {p['name']} at ({p['pos_tile'][0]:.1f},{p['pos_tile'][1]:.1f}) "
                                 f"урон={p['damage']} v=({p['vel_tps'][0]:.1f},{p['vel_tps'][1]:.1f}) "
                                 f"ai={p['ai_style']} no_grav={p['no_gravity']} "
                                 f"tile_col={p['tile_collide']} pen={p['penetrate']}")
                lines.append(f"ДРОПЫ ({len(picks)}):")
                for p in picks:
                    lines.append(f"  {p['name']} x{p['stack']} at ({p['pos_tile'][0]:.1f},{p['pos_tile'][1]:.1f})")
                lines.append(f"ОБЪЕКТЫ ({len(objs)}):")
                for o in objs:
                    lines.append(f"  {o['kind']} at ({o['pos_tile'][0]:.1f},{o['pos_tile'][1]:.1f})")
                for b in bosses:
                    lines.append(f"БОСС {b['name']} hp={b['hp']}/{b['hp_max']} виден={b['on_screen']}")
                lines.append("СУЩНОСТИ:")
                for e in ents:
                    lines.append(f"  {mark(e)} {e['name']} at ({e['pos_tile'][0]:.1f},{e['pos_tile'][1]:.1f}) "
                                 f"hp={e['hp']}/{e['hp_max']} урон={e['contact_damage']}")
                lines.append(f"ЭКИПИРОВКА ({len(eq)}):")
                for i in eq: lines.append(f"  слот {i['slot']}: {i['name']}")
                lines.append(f"БАФФЫ ({len(buffs)}):")
                for b in buffs: lines.append(f"  {b['name'] or b['id']} — {b['ticks_left']} тиков")
                agg = {}
                for i in inv: agg[i["name"]] = agg.get(i["name"], 0) + i["stack"]
                lines.append(f"ИНВЕНТАРЬ ({len(inv)} слотов, {len(agg)} видов):")
                for nm in sorted(agg): lines.append(f"  {nm} x{agg[nm]}")

                shots += 1
                name = f"shot_{shots:02d}_t{tick}_x{x:.0f}_y{y:.0f}.txt"
                with open(os.path.join(MAP_DIR, name), "w", encoding="utf-8") as f:
                    f.write("\n".join(lines))
                print(f"  >>> СРЕЗ {shots}: {name}")
    except OSError as e:
        print("Связь прервана:", e)
    finally:
        conn.close()
        print(f"КИНЕМАТИКА: {kin_line()}")
        if aim_angles: print(f"ПРИЦЕЛ: проб {len(aim_angles)}, медианный угол {med(aim_angles):.1f}°")
        print(f"ИТОГ: кадров {frames}, срезов {shots}, нарушений {len(fails)}")
        if fails: print("нарушения:", ", ".join(fails))
        else: print("Все проверки пройдены.")
        print("Жду новое подключение...")