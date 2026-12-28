"""Проверка состояния: форма (JSON Schema) + смысл (инварианты)."""
import base64, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA_PATH = os.path.join(ROOT, "schemas", "state.schema.json")

CAPS = {"entities": 12, "objects": 32, "projectiles": 10, "pickups": 16}
VP_SLACK = 6
DEPTHS = {"surface", "underground", "cavern", "underworld"}
OBJ_KINDS = {"chest", "workbench", "furnace", "anvil", "table", "door",
             "door_open", "loom", "sawmill", "keg", "bottle", "tinkerer"}


class Protocol:
    def __init__(self, schema_path=SCHEMA_PATH):
        with open(schema_path, encoding="utf-8") as f:
            self.schema = json.load(f)
        self._v = None
        self._no_lib = False
        try:
            import jsonschema
            self._v = jsonschema.Draft202012Validator(self.schema)
        except ImportError:
            self._no_lib = True

    def shape(self, msg, limit=5):
        """Полная проверка против схемы. Дорогая — вызывать редко."""
        if self._v is None:
            return ["jsonschema не установлен: pip install jsonschema"] if self._no_lib else []
        out = []
        for e in self._v.iter_errors(msg):
            path = "/".join(str(p) for p in e.absolute_path) or "(корень)"
            out.append(f"{path}: {e.message[:160]}")
            if len(out) >= limit:
                break
        return out

    def meaning(self, msg, heavy=False):
        """Инварианты, которые схема не выражает. Дёшево, кроме heavy."""
        bad = []
        add = bad.append

        if msg.get("hp", 0) > msg.get("max_hp", 0):
            add("hp больше max_hp")
        if msg.get("mana", 0) > msg.get("max_mana", 0):
            add("mana больше max_mana")

        ents = msg.get("entities") or []
        projs = msg.get("projectiles") or []
        picks = msg.get("pickups") or []
        tl = msg.get("tiles") or {}
        objs = tl.get("objects") or []
        trunc = msg.get("truncated") or {}

        for key, lst in (("entities", ents), ("objects", objs),
                         ("projectiles", projs), ("pickups", picks)):
            cap = CAPS[key]
            if len(lst) > cap:
                add(f"{key}: больше лимита {cap}")
            if key not in trunc:
                add(f"нет флага truncated.{key}")
            elif trunc[key] and len(lst) != cap:
                add(f"truncated.{key}=true, но список не на лимите")

        for key, lst in (("entities", ents), ("projectiles", projs), ("pickups", picks)):
            ids = [r["id"] for r in lst]
            if len(ids) != len(set(ids)):
                add(f"{key}: повторяющиеся id")

        inv = msg.get("inventory") or []
        eq = msg.get("equipment") or []
        if len({i["slot"] for i in inv}) != len(inv):
            add("инвентарь: повтор слотов")
        if len({i["slot"] for i in eq}) != len(eq):
            add("экипировка: повтор слотов")
        for i in inv:
            if i["stack"] <= 0:
                add("инвентарь: нулевой стек")
            if not i["name"]:
                add("инвентарь: пустое имя")
        for b in (msg.get("buffs") or []):
            if b["ticks_left"] <= 0:
                add("бафф с нулевым временем")

        world = msg.get("world") or {}
        if world:
            if world.get("time_of_day") not in ("day", "night"):
                add("world.time_of_day неверен")
            if not (0 <= world.get("time_fraction", -1) <= 1):
                add("world.time_fraction вне 0..1")
            if world.get("depth") not in DEPTHS:
                add("world.depth неверен")
            if not isinstance(world.get("biome"), list):
                add("world.biome не список")

        vp = (msg.get("perception") or {}).get("viewport_tile")
        if vp:
            for r in ents + projs + picks:
                x, y = r["pos_tile"]
                if not (vp[0] - VP_SLACK <= x <= vp[2] + VP_SLACK
                        and vp[1] - VP_SLACK <= y <= vp[3] + VP_SLACK):
                    add(f"{r.get('name', '?')} вне поля зрения")
        else:
            add("нет perception.viewport_tile")

        bosses = msg.get("bosses") or []
        vis = any(b["on_screen"] for b in bosses)
        eb = any(e.get("boss") for e in ents)
        if vis and not eb:
            add("босс видим, но не в entities")
        if eb and not vis:
            add("босс в entities, но не видим")
        for hk in (msg.get("hooks") or []):
            if hk["state"] not in (0, 1, 2):
                add("крюк: неизвестное состояние")
            if hk["rope_tile"] < 0:
                add("крюк: отрицательный трос")

        if not heavy:
            return bad

        for o in objs:
            if o["kind"] not in OBJ_KINDS:
                add(f"неизвестный вид объекта {o['kind']}")
        for p in projs:
            for f in ("ai_style", "no_gravity", "tile_collide", "penetrate"):
                if f not in p:
                    add(f"снаряд без примитива {f}")
            if not p.get("name"):
                add("пустое имя снаряда")

        if tl:
            w, h = tl["w"], tl["h"]
            try:
                cells = base64.b64decode(tl["cells_b64"])
                light = base64.b64decode(tl["light_b64"])
                unk = base64.b64decode(tl["unknown_b64"])
                mat = base64.b64decode(tl["mat_b64"]) if tl.get("mat_b64") else b""
            except Exception:
                add("тайлы: base64 не декодируется")
                return bad
            if len(cells) != w * h:
                add("cells длина не w*h")
            if len(light) != w * h:
                add("light длина не w*h")
            if len(unk) != (w * h + 7) // 8:
                add("unknown длина не ceil(w*h/8)")
            if mat and len(mat) != w * h:
                add("mat длина не w*h")
            if len(cells) == w * h:
                for k in range(w * h):
                    if (unk[k >> 3] >> (k & 7)) & 1 and cells[k] != 0:
                        add("неизвестная клетка имеет биты")
                        break
        return bad