"""Что реально запущено: приёмник, копии мода, поля в последнем кадре."""
import hashlib, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODSRC = r"C:\Users\lacmu\Documents\My Games\Terraria\tModLoader\ModSources\AIBridge"
REPO_MOD = os.path.join(ROOT, "mod", "AIBridge")


def sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()[:12]
    except OSError:
        return None


print("=== ПРИЁМНИК ===")
rp = os.path.join(ROOT, "orchestrator", "receiver.py")
try:
    src = open(rp, encoding="utf-8").read()
    for marker in ("from recorder import Recorder", "SHAPE_EVERY", "pending_aim", "rec.fixture"):
        print(f"  {marker}: {'есть' if marker in src else 'НЕТ'}")
except OSError as e:
    print("  не читается:", e)

print("\n=== КОПИИ МОДА (repo против ModSources) ===")
for sub in ("Bridge", "Content"):
    d = os.path.join(REPO_MOD, sub)
    if not os.path.isdir(d):
        print(f"  {sub}: папки нет в репозитории")
        continue
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".cs"):
            continue
        a = sha(os.path.join(REPO_MOD, sub, fn))
        b = sha(os.path.join(MODSRC, sub, fn))
        mark = "совпадает" if a == b else "РАЗНЫЕ"
        if a is None or b is None:
            mark = "нет одной из копий"
        print(f"  {sub}/{fn}: {mark}  repo={a} mod={b}")

tp = os.path.join(MODSRC, "Bridge", "TcpBridge.cs")
try:
    t = open(tp, encoding="utf-8").read()
    print(f"  TcpBridge: class Applied={'есть' if 'class Applied' in t else 'НЕТ'}, "
          f"ToList={'есть' if '.ToList()' in t else 'нет'}")
except OSError as e:
    print("  TcpBridge не читается:", e)

print("\n=== ПОСЛЕДНИЙ КАДР ЗАПИСИ ===")
base = os.path.join(ROOT, "logs", "runs")
runs = sorted(d for d in os.listdir(base)) if os.path.isdir(base) else []
if not runs:
    print("  записей нет")
else:
    run = os.path.join(base, runs[-1])
    print("  папка:", runs[-1])
    last = None
    n = 0
    with open(os.path.join(run, "state.jsonl"), encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                last = line
                n += 1
    print("  кадров:", n)
    if last:
        m = json.loads(last)
        print("  ключи:", ", ".join(sorted(m.keys())))
        for k in ("applied", "hooks", "gravity_field", "defense_source", "aim_active"):
            print(f"  {k}: {'есть' if k in m else 'НЕТ'}")
        pr = (m.get("projectiles") or [])
        if pr:
            print("  примитивы снаряда:", ", ".join(sorted(pr[0].keys())))
        else:
            print("  снарядов в кадре нет — примитивы не проверить")
        if "applied" in m:
            print("  applied =", m["applied"])