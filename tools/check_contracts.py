import json, pathlib, re, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
errors = []

def collect_props(node, out):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "properties" and isinstance(v, dict):
                for name, sub in v.items():
                    out.add(name)
                    collect_props(sub, out)
            elif k == "$defs" and isinstance(v, dict):
                for sub in v.values():
                    collect_props(sub, out)
            elif k in ("items", "if", "then", "else", "not"):
                collect_props(v, out)
            elif k in ("oneOf", "anyOf", "allOf") and isinstance(v, list):
                for sub in v:
                    collect_props(sub, out)
    elif isinstance(node, list):
        for it in node:
            collect_props(it, out)

def check_required(node, path):
    if isinstance(node, dict):
        req, props = node.get("required"), node.get("properties")
        if isinstance(req, list) and isinstance(props, dict):
            for r in req:
                if r not in props:
                    errors.append(f"{path}: required '{r}' нет в properties")
        for k, v in node.items():
            check_required(v, f"{path}/{k}")
    elif isinstance(node, list):
        for i, it in enumerate(node):
            check_required(it, f"{path}[{i}]")

for sp in sorted((ROOT / "schemas").glob("*.json")):
    try:
        schema = json.loads(sp.read_text(encoding="utf-8"))
    except Exception as e:
        errors.append(f"{sp.name}: невалидный JSON — {e}")
        continue
    check_required(schema, sp.name)
    names = set()
    collect_props(schema, names)
    doc = ROOT / "docs" / f"{sp.name.split('.')[0]}_contract_v1.md"
    if not doc.exists():
        errors.append(f"{sp.name}: нет парного документа {doc.name}")
        continue
    text = doc.read_text(encoding="utf-8")
    missing = sorted(n for n in names if n not in text)
    if missing:
        errors.append(f"{sp.name} <-> {doc.name}: поля не упомянуты в документе: {', '.join(missing)}")

for mp in sorted(ROOT.rglob("*.md")):
    if ".git" in mp.parts:
        continue
    bad = re.findall(r"\\[#\-*_`]", mp.read_text(encoding="utf-8"))
    if bad:
        errors.append(f"{mp.relative_to(ROOT)}: экранированный markdown, {len(bad)} шт.")

if errors:
    print("ПРОВАЛ:")
    for e in errors:
        print("  -", e)
    sys.exit(1)
print("Контракты согласованы.")