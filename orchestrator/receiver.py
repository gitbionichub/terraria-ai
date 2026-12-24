# Один скрин = один срез. Ловит PrintScreen и F12 глобально.
import base64, ctypes, json, os, socket, threading, time

HOST, PORT = "127.0.0.1", 8765
MAP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "maps")
KEYS = (0x2C, 0x7B)
CAP, OBJ_CAP, BOSS_CAP = 12, 32, 4
VP_SLACK = 6
DEPTHS = {"surface", "underground", "cavern", "underworld"}

OBJ_SYM = {"chest":"C","workbench":"W","furnace":"F","anvil":"A","table":"T",
           "door":"D","door_open":"O","loom":"L","sawmill":"S","keg":"K",
           "bottle":"b","tinkerer":"R"}

pending = False

def watch_keys():
    global pending
    u = ctypes.windll.user32
    last = 0.0
    while True:
        for vk in KEYS:
            if u.GetAsyncKeyState(vk) & 0x8000:
                now = time.time()
                if now - last > 1.0:
                    last = now; pending = True
                break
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

srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
srv.bind((HOST, PORT)); srv.listen(1)
print(f"Жду мод на {HOST}:{PORT}")
print(f"Жми PrintScreen (или F12) — срезы в {MAP_DIR}")

while True:
    conn, addr = srv.accept()
    conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    print("Мод подключился:", addr)
    buf = b""; last_tick = -1; last_report = -999
    frames = shots = 0; fails = []

    def bad(msg):
        if msg not in fails:
            fails.append(msg); print("  ПРОВАЛ:", msg)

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
                if tick < last_tick: print(f"  мир перезапущен {last_tick}->{tick}")
                last_tick = tick; frames += 1

                ents = m.get("entities") or []
                if m["hp"] > m["max_hp"]: bad("hp>max_hp")
                if m.get("mana", 0) > m.get("max_mana", 0): bad("mana>max_mana")
                if len(ents) > CAP: bad("сущностей>лимита")
                if len({e["id"] for e in ents}) != len(ents): bad("повтор id")

                if tick - last_report >= 60:
                    last_report = tick
                    x, y = m["pos_tile"]
                    g = {}
                    for e in ents: g.setdefault(kind(e), []).append(e)
                    s = " ".join(f"{k}={len(v)}" for k, v in sorted(g.items()))
                    wd = m.get("world") or {}
                    print(f"t={tick} x={x:.1f} y={y:.1f} hp={m['hp']}/{m['max_hp']} "
                          f"{wd.get('time_of_day','?')}/{wd.get('depth','?')} {s or 'пусто'}")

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
                if tl.get("objects_truncated") and len(objs) != OBJ_CAP:
                    bad("objects_truncated=true, но список не на лимите")
                for o in objs:
                    if o["kind"] not in OBJ_SYM: bad(f"неизвестный вид {o['kind']}")
                    if min(o["pos_tile"]) < 0: bad("отрицательные координаты объекта")

                for f in ("mana","max_mana","breath","defense","dead","wet",
                          "lava_wet","respawn_timer","inventory","equipment","buffs","world"):
                    if f not in m: bad(f"нет поля {f}")

                world = m.get("world") or {}
                if world:
                    if world.get("time_of_day") not in ("day","night"): bad("time_of_day неверен")
                    tf = world.get("time_fraction", -1)
                    if not (0 <= tf <= 1): bad("time_fraction вне 0..1")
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
                    for e in ents:
                        ex, ey = e["pos_tile"]
                        if not (vp[0]-VP_SLACK <= ex <= vp[2]+VP_SLACK
                                and vp[1]-VP_SLACK <= ey <= vp[3]+VP_SLACK):
                            bad(f"{e['name']} вне поля зрения")
                vis = any(b["on_screen"] for b in bosses)
                eb = any(e.get("boss") for e in ents)
                if vis and not eb: bad("босс видим, но не в entities")
                if eb and not vis: bad("босс в entities, но не видим")

                x, y = m["pos_tile"]; px, py = int(x), int(y)
                wp = m.get("weapon") or {}
                marks = {}
                for o in objs:
                    marks[(int(o["pos_tile"][0]), int(o["pos_tile"][1]))] = OBJ_SYM.get(o["kind"], '?')
                for e in ents:
                    marks[(int(e["pos_tile"][0]), int(e["pos_tile"][1]))] = mark(e)

                ruler = "".join('+' if (ox+i) % 10 == 0 else '-' for i in range(w))
                lines = [
                    f"СРЕЗ {shots+1} tick={tick} pos=({x:.2f},{y:.2f})",
                    f"hp={m['hp']}/{m['max_hp']} мана={m.get('mana')}/{m.get('max_mana')} "
                    f"дыхание={m.get('breath')} защита={m.get('defense')}",
                    f"мокрый={m.get('wet')} в_лаве={m.get('lava_wet')} мёртв={m.get('dead')} "
                    f"возрождение={m.get('respawn_timer')}",
                    f"МИР: {world.get('time_of_day')} доля={world.get('time_fraction')} "
                    f"глубина={world.get('depth')} биомы={world.get('biome')} "
                    f"хардмод={world.get('hardmode')} кровавая_луна={world.get('blood_moon')} "
                    f"дождь={world.get('raining')} фаза_луны={world.get('moon_phase')}",
                    f"окно origin=({ox},{oy}) {w}x{h} экран={vp}",
                    f"ОРУЖИЕ: {m.get('held')} | {wp.get('damage_type')} урон={wp.get('damage')} "
                    f"use_time={wp.get('use_time')} channel={wp.get('channel')} shoot={wp.get('shoot')}",
                    "легенда: @ игрок B босс e враг c зверь n горожанин f мирный",
                    "  # твердь = платформа ! лава ~ вода . стена ? темно | i лёд s песок a асфальт h мёд",
                    "  C сундук W верстак F печь A наковальня T стол D дверь O откр.дверь",
                    "  L ткацк S пилорама K бочка b бутыль R мастерская",
                    f"виды: {', '.join(kinds) if kinds else '(пусто)'}",
                    "",
                    "     " + ruler,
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
                for i in eq:
                    lines.append(f"  слот {i['slot']}: {i['name']}")
                lines.append(f"БАФФЫ ({len(buffs)}):")
                for b in buffs:
                    lines.append(f"  {b['name'] or b['id']} — {b['ticks_left']} тиков")
                agg = {}
                for i in inv: agg[i["name"]] = agg.get(i["name"], 0) + i["stack"]
                lines.append(f"ИНВЕНТАРЬ ({len(inv)} слотов, {len(agg)} видов):")
                for nm in sorted(agg):
                    lines.append(f"  {nm} x{agg[nm]}")

                shots += 1
                name = f"shot_{shots:02d}_t{tick}_x{x:.0f}_y{y:.0f}.txt"
                with open(os.path.join(MAP_DIR, name), "w", encoding="utf-8") as f:
                    f.write("\n".join(lines))
                print(f"  >>> СРЕЗ {shots}: {name}")
    except OSError as e:
        print("Связь прервана:", e)
    finally:
        conn.close()
        print(f"ИТОГ: кадров {frames}, срезов {shots}, нарушений {len(fails)}")
        if not fails: print("Все проверки пройдены.")
        print("Жду новое подключение...")