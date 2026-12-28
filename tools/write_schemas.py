"""Записывает schemas/state.schema.json и action.schema.json.
Запускать из корня: python tools/write_schemas.py
JSON формируется программно — побиться при копировании не может."""
import json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "schemas")

POINT = {"$ref": "#/$defs/point"}
VEC = {"$ref": "#/$defs/vec2"}
SIZE = {"$ref": "#/$defs/size"}
B64 = {"$ref": "#/$defs/b64"}
BOOL = {"type": "boolean"}
STR = {"type": "string"}


def I(lo=None, hi=None):
    d = {"type": "integer"}
    if lo is not None: d["minimum"] = lo
    if hi is not None: d["maximum"] = hi
    return d


def N(lo=None, hi=None):
    d = {"type": "number"}
    if lo is not None: d["minimum"] = lo
    if hi is not None: d["maximum"] = hi
    return d


def OBJ(required, props):
    return {"type": "object", "additionalProperties": False,
            "required": required, "properties": props}


def ARR(items, cap=None):
    d = {"type": "array", "items": items}
    if cap is not None: d["maxItems"] = cap
    return d


DEFS = {
    "point": {"type": "array", "minItems": 2, "maxItems": 2,
              "items": {"type": "number", "minimum": 0}},
    "vec2": {"type": "array", "minItems": 2, "maxItems": 2,
             "items": {"type": "number"}},
    "size": {"type": "array", "minItems": 2, "maxItems": 2,
             "items": {"type": "number", "exclusiveMinimum": 0}},
    "b64": {"type": "string", "contentEncoding": "base64",
            "pattern": "^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$"},
}

BODY_FIELDS = ["max_run_speed", "acc_run_speed", "move_speed", "run_accel", "run_slowdown",
               "max_fall_speed", "jump", "jump_speed_boost", "jump_boost", "auto_jump",
               "ice_skate", "slippy", "slippy2", "sticky", "powerrun", "running_on_sand",
               "wings_logic", "wing_time", "wing_time_max"]
BODY_INT = {"jump", "wings_logic", "wing_time_max"}
BODY_BOOL = {"jump_boost", "auto_jump", "ice_skate", "slippy", "slippy2",
             "sticky", "powerrun", "running_on_sand"}
body_props = {}
for f in BODY_FIELDS:
    if f in BODY_INT: body_props[f] = I()
    elif f in BODY_BOOL: body_props[f] = BOOL
    else: body_props[f] = N(0)

WEAPON_INT = ["damage", "original_damage", "use_time", "use_animation", "reuse_delay",
              "use_style", "shoot", "use_ammo", "ammo", "mana", "crit",
              "pick", "axe", "hammer", "create_tile"]
WEAPON_BOOL = ["use_turn", "auto_reuse", "channel", "no_use_graphic"]
WEAPON_NUM = ["shoot_speed", "knockback"]
weapon_props = {"name": STR, "damage_type": STR}
for f in WEAPON_INT: weapon_props[f] = I()
for f in WEAPON_BOOL: weapon_props[f] = BOOL
for f in WEAPON_NUM: weapon_props[f] = N()
WEAPON_FIELDS = ["name", "damage_type"] + WEAPON_INT + WEAPON_BOOL + WEAPON_NUM

ENTITY_FIELDS = ["id", "type_id", "name", "hp", "hp_max", "pos_tile", "vel_tps", "size_tile",
                 "contact_damage", "defense", "ai_style", "no_gravity", "no_tile_collide",
                 "friendly", "town_npc", "boss"]
entity_props = {
    "id": I(0), "type_id": I(0), "name": STR, "hp": I(), "hp_max": I(1),
    "pos_tile": POINT, "vel_tps": VEC, "size_tile": SIZE,
    "contact_damage": I(), "defense": I(), "ai_style": I(),
    "no_gravity": BOOL, "no_tile_collide": BOOL,
    "friendly": BOOL, "town_npc": BOOL, "boss": BOOL,
}

PICKUP_FIELDS = ["id", "item_id", "name", "stack", "pos_tile", "vel_tps",
                 "heal_life", "heal_mana", "rare", "coin_value"]
pickup_props = {
    "id": I(0), "item_id": I(0), "name": STR, "stack": I(1),
    "pos_tile": POINT, "vel_tps": VEC,
    "heal_life": I(0), "heal_mana": I(0), "rare": I(), "coin_value": I(0),
}

PROJ_REQUIRED = ["id", "type_id", "name", "pos_tile", "vel_tps", "size_tile",
                 "damage", "hostile", "friendly", "owner"]
proj_props = {
    "id": I(0), "type_id": I(0), "name": STR,
    "pos_tile": POINT, "vel_tps": VEC, "size_tile": SIZE,
    "damage": I(0), "hostile": BOOL, "friendly": BOOL, "owner": I(0),
    "ai_style": I(), "no_gravity": {"type": ["boolean", "null"]},
    "tile_collide": BOOL, "penetrate": I(), "is_hook": BOOL,
}

OBJ_KINDS = ["chest", "workbench", "furnace", "anvil", "table", "door",
             "door_open", "loom", "sawmill", "keg", "bottle", "tinkerer"]

TILE_FIELDS = ["origin_tile", "w", "h", "cells_b64", "light_b64", "unknown_b64",
               "mat_b64", "objects", "objects_truncated", "kinds_resolved"]

WORLD_FIELDS = ["time_of_day", "time_fraction", "biome", "depth",
                "raining", "moon_phase", "hardmode", "blood_moon"]

STATE = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "urn:terraria-ai:state:1",
    "title": "Terraria AI Bridge State v1 (state_lite)",
    "description": "Фактический формат сообщения мода. Частичное наблюдение. "
                   "Координаты абсолютные в тайлах (1 тайл = 16 px), Y вниз. Скорость в тайлах/сек.",
    "type": "object",
    "additionalProperties": False,
    "required": ["schema_version", "type", "tick", "pos_tile", "vel_tps",
                 "hp", "max_hp", "held", "mana", "max_mana", "dead", "respawn_timer",
                 "wet", "lava_wet", "breath", "defense",
                 "perception", "body", "weapon", "use_state",
                 "entities", "bosses", "pickups", "projectiles",
                 "tiles", "world", "inventory", "equipment", "buffs", "truncated"],
    "properties": {
        "schema_version": {"const": 1},
        "type": {"const": "state_lite"},
        "tick": I(0),
        "pos_tile": POINT, "vel_tps": VEC,
        "hp": I(0), "max_hp": I(1), "held": STR,
        "mana": I(0), "max_mana": I(1),
        "dead": BOOL, "respawn_timer": I(0),
        "wet": BOOL, "lava_wet": BOOL, "breath": I(0), "defense": I(0),
        "defense_source": STR,
        "aim_active": BOOL,
        "aim_tile": POINT,
        "applied": OBJ(
            ["action_id", "based_on_tick", "applied_at_tick",
             "controls_requested", "controls_applied", "override_active"],
            {"action_id": I(), "based_on_tick": I(), "applied_at_tick": I(0),
             "controls_requested": I(0, 4095), "controls_applied": I(0, 4095),
             "override_active": BOOL}),
        "perception": OBJ(["viewport_tile", "light_threshold"], {
            "viewport_tile": {"type": "array", "minItems": 4, "maxItems": 4,
                              "items": {"type": "number", "minimum": 0}},
            "light_threshold": N(0, 1)}),
        "body": OBJ(BODY_FIELDS, body_props),
        "weapon": {"type": ["object", "null"], "additionalProperties": False,
                   "required": WEAPON_FIELDS, "properties": weapon_props},
        "use_state": OBJ(["channel", "item_animation", "item_time", "held_proj"], {
            "channel": BOOL, "item_animation": I(), "item_time": I(), "held_proj": I()}),
        "entities": ARR(OBJ(ENTITY_FIELDS, entity_props), 12),
        "bosses": ARR(OBJ(["name", "hp", "hp_max", "on_screen"], {
            "name": STR, "hp": I(), "hp_max": I(1), "on_screen": BOOL}), 4),
        "pickups": ARR(OBJ(PICKUP_FIELDS, pickup_props), 16),
        "projectiles": ARR(OBJ(PROJ_REQUIRED, proj_props), 10),
        "hooks": ARR(OBJ(["id", "state", "pos_tile", "rope_tile"], {
            "id": I(0), "state": I(), "pos_tile": POINT, "rope_tile": N(0)}), 10),
        "gravity_field": STR,
        "tiles": {"type": ["object", "null"], "additionalProperties": False,
                  "required": TILE_FIELDS,
                  "properties": {
                      "origin_tile": {"type": "array", "minItems": 2, "maxItems": 2,
                                      "items": I(0)},
                      "w": I(1, 256), "h": I(1, 256),
                      "cells_b64": B64, "light_b64": B64,
                      "unknown_b64": B64, "mat_b64": B64,
                      "objects": ARR(OBJ(["kind", "pos_tile"], {
                          "kind": {"enum": OBJ_KINDS}, "pos_tile": POINT}), 32),
                      "objects_truncated": BOOL,
                      "kinds_resolved": ARR(STR)}},
        "world": OBJ(WORLD_FIELDS, {
            "time_of_day": {"enum": ["day", "night"]},
            "time_fraction": N(0, 1),
            "biome": {"type": "array", "items": STR, "uniqueItems": True},
            "depth": {"enum": ["surface", "underground", "cavern", "underworld"]},
            "raining": BOOL, "moon_phase": I(0, 7),
            "hardmode": BOOL, "blood_moon": BOOL}),
        "inventory": ARR(OBJ(["slot", "id", "name", "stack"], {
            "slot": I(0), "id": I(0), "name": STR, "stack": I(1)})),
        "equipment": ARR(OBJ(["slot", "id", "name"], {
            "slot": I(0), "id": I(0), "name": STR})),
        "buffs": ARR(OBJ(["id", "name", "ticks_left"], {
            "id": I(0), "name": STR, "ticks_left": I(0)})),
        "truncated": OBJ(["entities", "objects", "projectiles", "pickups"], {
            "entities": BOOL, "objects": BOOL, "projectiles": BOOL, "pickups": BOOL}),
    },
    "$defs": DEFS,
}

ACTION = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "$id": "urn:terraria-ai:action:1",
    "title": "Terraria AI Bridge Action v1",
    "description": "Фактический формат команды. Полное состояние флагов, не дельта. "
                   "Реализованы биты 0-7; select_slot и биты 8-11 не реализованы.",
    "type": "object",
    "additionalProperties": False,
    "required": ["type", "based_on_tick"],
    "properties": {
        "type": {"enum": ["controls", "release_all"]},
        "based_on_tick": I(0),
        "controls": I(0, 255),
        "aim_tile": POINT,
        "action_id": I(0),
    },
    "allOf": [
        {"if": {"properties": {"type": {"const": "controls"}}},
         "then": {"required": ["controls"]}},
        {"if": {"properties": {"type": {"const": "release_all"}}},
         "then": {"not": {"anyOf": [{"required": ["controls"]},
                                    {"required": ["aim_tile"]}]}}},
    ],
    "$defs": {"point": DEFS["point"]},
    "examples": [
        {"type": "controls", "based_on_tick": 2519, "controls": 32,
         "aim_tile": [1945.0, 250.4]},
        {"type": "release_all", "based_on_tick": 2555},
    ],
}


def write(name, obj):
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    with open(path, encoding="utf-8") as f:
        back = json.load(f)
    assert back == obj, name + ": перечитанное не совпадает"
    print(f"OK {name}: {os.path.getsize(path)} байт, JSON валиден")
    return path


def main():
    os.makedirs(OUT, exist_ok=True)
    write("state.schema.json", STATE)
    write("action.schema.json", ACTION)
    try:
        import jsonschema
        jsonschema.Draft202012Validator.check_schema(STATE)
        jsonschema.Draft202012Validator.check_schema(ACTION)
        print("OK обе схемы прошли check_schema")
    except ImportError:
        print("ВНИМАНИЕ: jsonschema не установлен. pip install jsonschema")
    except Exception as e:
        print("ПРОВАЛ схема невалидна как схема:", e)
        sys.exit(1)


if __name__ == "__main__":
    main()