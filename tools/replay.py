"""Офлайн-проверка записи и эталонов. Игру запускать не нужно."""
import argparse, json, math, os, sys
from collections import defaultdict, deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "orchestrator"))
from protocol import Protocol


def latest_run():
    base = os.path.join(ROOT, "logs", "runs")
    if not os.path.isdir(base):
        return None
    dirs = sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)))
    return os.path.join(base, dirs[-1]) if dirs else None


def frames_from(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                yield json.loads(line)


def med(xs):
    s = sorted(xs)
    return s[len(s) // 2]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default=None, help="папка runs/run_...; по умолчанию последняя")
    ap.add_argument("--full", action="store_true", help="проверять схему у каждого кадра")
    args = ap.parse_args()

    run = args.run or latest_run()
    proto = Protocol()
    shape_every = 1 if args.full else 20

    shape_err = defaultdict(int)
    mean_err = defaultdict(int)

    # --- эталоны ---
    fdir = os.path.join(ROOT, "tests", "fixtures")
    print("=== ЭТАЛОНЫ ===")
    if not os.path.isdir(fdir):
        print("папки tests/fixtures нет")
    else:
        for fn in sorted(os.listdir(fdir)):
            if not fn.endswith(".json"):
                continue
            with open(os.path.join(fdir, fn), encoding="utf-8") as f:
                m = json.load(f)
            errs = proto.shape(m, limit=50) + proto.meaning(m, heavy=True)
            print(f"{fn}: {'OK' if not errs else str(len(errs)) + ' ошибок'}")
            for e in errs[:5]:
                print("   ", e)

    if not run or not os.path.isfile(os.path.join(run, "state.jsonl")):
        print("\nзапись не найдена, дальше нечего разбирать")
        return

    print(f"\n=== ЗАПИСЬ {os.path.basename(run)} ===")
    prev = {}
    prev_tick = None
    n = 0
    per_name = defaultdict(lambda: {"all": [], "stable": [], "blocked": 0})
    worst = []
    roll = deque(maxlen=2000)
    dip = (2.0, None)

    for m in frames_from(os.path.join(run, "state.jsonl")):
        n += 1
        if n % shape_every == 0:
            for e in proto.shape(m, limit=3):
                shape_err[e] += 1
        for e in proto.meaning(m, heavy=(n % shape_every == 0)):
            mean_err[e] += 1

        tick = int(m["tick"])
        cur = {}
        for r in (m.get("entities") or []):
            cur[(r["id"], r["type_id"])] = (r["name"], r["pos_tile"], r["vel_tps"])

        if prev_tick is not None:
            dt = (tick - prev_tick) / 60.0
            if 0 < dt <= 0.5:
                for k, (name, (cx, cy), (cvx, cvy)) in cur.items():
                    p = prev.get(k)
                    if p is None:
                        continue
                    _, (px, py), (pvx, pvy) = p
                    dx, dy = cx - px, cy - py
                    ex, ey = (pvx + cvx) * 0.5 * dt, (pvy + cvy) * 0.5 * dt
                    den = math.hypot(ex, ey)
                    if den <= 0.15:
                        continue
                    ratio = math.hypot(dx, dy) / den
                    if ratio > 4.0:
                        continue
                    sp, sc = math.hypot(pvx, pvy), math.hypot(cvx, cvy)
                    stable = False
                    if sp > 1 and sc > 1:
                        cos = (pvx * cvx + pvy * cvy) / (sp * sc)
                        dv = math.hypot(cvx - pvx, cvy - pvy)
                        stable = cos > 0.98 and dv < 0.25 * max(sp, sc)
                    d = per_name[name]
                    d["all"].append(ratio)
                    if stable:
                        d["stable"].append(ratio)
                    if ratio < 0.25:
                        d["blocked"] += 1
                    roll.append(ratio)
                    worst.append((ratio, tick, name, k[0], dx, dy, pvx, pvy, cvx, cvy, stable))
        prev, prev_tick = cur, tick

        if n % 60 == 0 and len(roll) >= 300:
            v = med(roll)
            if v < dip[0]:
                dip = (v, tick)

    print(f"кадров: {n}")
    print(f"ошибок формы: {sum(shape_err.values())}, смысла: {sum(mean_err.values())}")
    for e, c in sorted(shape_err.items(), key=lambda x: -x[1])[:8]:
        print(f"  форма x{c}: {e}")
    for e, c in sorted(mean_err.items(), key=lambda x: -x[1])[:8]:
        print(f"  смысл x{c}: {e}")

    print("\n=== КИНЕМАТИКА ВРАГОВ ПО ИМЕНАМ ===")
    print("имя | проб | медиана_всех | медиана_устойчивых | упёрлись%")
    for name, d in sorted(per_name.items(), key=lambda x: -len(x[1]["all"])):
        a = d["all"]
        if len(a) < 20:
            continue
        st = med(d["stable"]) if len(d["stable"]) >= 10 else float("nan")
        print(f"{name} | {len(a)} | {med(a):.2f} | {st:.2f} | {d['blocked']*100//len(a)}%")

    print(f"\nхудшее окно: медиана {dip[0]:.2f} около tick={dip[1]}")
    print("\n=== 10 ХУДШИХ ПРОБ ===")
    worst.sort(key=lambda x: x[0])
    for r, tick, name, i, dx, dy, pvx, pvy, cvx, cvy, stable in worst[:10]:
        print(f"t={tick} {name} id={i} ratio={r:.2f} устойч={stable} "
              f"смещ=({dx:+.2f},{dy:+.2f}) v0=({pvx:+.1f},{pvy:+.1f}) v1=({cvx:+.1f},{cvy:+.1f})")


if __name__ == "__main__":
    main()