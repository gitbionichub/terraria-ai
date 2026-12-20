# State Contract v1

Статус: кандидат на заморозку. Версия: 1.
Источник: мод `AIBridge` (tModLoader). Потребитель: `orchestrator` (Python).

## 0. Принципы

1. **Мод — тупой сенсор.** Никакой стратегии, семантики и решений в C#. Только снятие,
   фильтрация по правилам восприятия, применение команд.
2. **Состояние — частичное наблюдение, а не истина о мире.** Отсутствие объекта в
   состоянии означает «не наблюдался», а не «не существует».
3. **Никаких производных полей в проводе.** Координаты абсолютные; относительные,
   дистанции, сводки и текстовые описания вычисляются в проекциях.
4. **Один источник — три проекции:** числовая (мотор), текстовая (LLM), сырая (архив/реплей).
5. **Версия пинуется.** Обученные политики привязаны к `schema_version`; смена версии
   мажорно = переобучение.

## 1. Транспорт

- TCP `127.0.0.1:8765`. Мод — клиент, Python — сервер. NDJSON, UTF-8, один объект на строку.
- Частоты: состояние 20 Гц; команды по событию + keepalive 10 Гц; heartbeat 1 Гц.
- В моде сетевой обмен **в фоновом потоке**, связь с игровым потоком через очередь.
  Игровой тик никогда не блокируется на I/O.
- Fail-safe мода: нет валидной команды дольше 250 мс → снять все флаги управления.
- Команда старше 150 мс (по `tick`) отбрасывается как устаревшая.
- Реконнект с backoff; `run_id` сохраняется, `seq` продолжается.

## 2. Идентификация и время

| Поле | Тип | Смысл |
|---|---|---|
| `schema_version` | int | всегда `1` |
| `run_id` | string | идентификатор сессии записи |
| `seq` | int | монотонный счётчик сообщений |
| `tick` | uint64 | `Main.GameUpdateCount` |
| `time_ms` | int64 | wall clock UTC, мс — синхронизация с видео |
| `world_id` | string | имя мира + хэш; привязка памяти к миру |
| `player_name` | string | имя персонажа |

## 3. Координаты и единицы

- 1 тайл = 16 пикселей. `pos_tile = position / 16`, float, **Y растёт вниз**.
- На проводе только **абсолютные** мировые координаты в тайлах.
- Скорость: `vel_tps = velocity / 16 * 60`, тайлов/сек. (В игре velocity в px/тик.)
- Дистанции — тайлы. HP/мана — целые. Освещённость — 0..255 (квант 0..1).
- Все абсолютные координаты ≥ 0. `aim_tile` клампится в границы мира: курсор за
  пределами мира не должен порождать отрицательные координаты.
- `size_tile` строго > 0 по обеим осям.

## 4. Правила восприятия

- **Viewport**: прямоугольник из `Main.screenPosition` / `screenWidth` / `screenHeight`,
  переведённый в тайлы.
- **Тайлы**: внутри viewport **и** яркость ≥ `light_threshold` (по умолчанию 0.15) →
  известны; иначе флаг `UNKNOWN`.
- **Сущности, дропы, снаряды**: центр внутри viewport, расширенного на 2 тайла.
- **Инвентарь, экипировка, баффы, статы игрока**: известны всегда.
- **Карта**: отдельный канал памяти, в состояние не входит.
- **Запрещено**: offscreen-сущности, полная карта мира, содержимое неоткрытых сундуков,
  предсказание спавна, таблицы дропа, скрытые рецепты.
- При обрезке списка выставляется соответствующий флаг в корневом объекте
  `truncated` (см. 5.8), а не один общий флаг.

## 5. Поля

### 5.0 `perception`

| Поле | Тип | Смысл |
|---|---|---|
| `viewport_tile` | [f,f,f,f] | `[x0, y0, x1, y1]` в тайлах; из `Main.screenPosition` / `screenWidth` / `screenHeight` |
| `light_threshold` | float 0..1 | порог яркости, ниже которого тайл не считается наблюдаемым |

Передаётся в каждом сообщении, чтобы приёмник мог **независимо** проверить правила
восприятия (тесты 4 и 5), не доверяя моду на слово.

### 5.1 `player`

| Поле | Тип | Источник / смысл |
|---|---|---|
| `pos_tile` | [f,f] | позиция |
| `vel_tps` | [f,f] | скорость |
| `hp`, `max_hp` | int | `statLife`, `statLifeMax2` |
| `mana`, `max_mana` | int | `statMana`, `statManaMax2` |
| `dead`, `respawn_timer` | bool,int | смерть и таймер возрождения |
| `wet`, `lava_wet`, `breath` | bool,bool,int | утопление/лава — критично для безопасности |
| `held_item` | object\|null | `{id, name, damage, use_time, pick, axe, hammer}`; `null` если рука пуста |
| `inventory` | array | компактно: `{slot, id, name, stack}` по непустым слотам |
| `equipment` | object | `{armor: [...], accessories: [...]}` — id+name |
| `buffs` | array | `{id, name, ticks_left}` |
| `controls_applied` | int | битовая маска реально применённых флагов (эхо для отладки) |
| `aim_tile` | [f,f] | куда наведён курсор, мировые тайлы |

### 5.2 `entities[]` — NPC

Механические примитивы **и** семантика одновременно: мотор читает первое, LLM второе.

`{id, type_id, name, hp, hp_max, pos_tile, vel_tps, size_tile, contact_damage,
  defense, ai_style, no_gravity, no_tile_collide, friendly, town_npc, boss}`

- `id` = `whoAmI`, стабилен в пределах жизни NPC.
- `ai_style`, `no_gravity`, `no_tile_collide` — основа для вывода «летит / ползёт /
  прыгает / бурит» в проекции. Политике **не** давать `type_id` на вход.

### 5.3 `pickups[]` — предметы на земле

`{id, item_id, name, stack, pos_tile, vel_tps, heal_life, heal_mana, rare, coin_value}`

`heal_life` / `heal_mana` / `coin_value` / `rare` дают функциональную ценность без
опоры на ID. Тег (`heal`, `mana`, `coin`, `material`, `upgrade`) выводится в проекции.

### 5.4 `projectiles[]`

`{id, type_id, pos_tile, vel_tps, size_tile, damage, hostile, friendly, owner}`

Только hostile + свои. Сортировка: hostile первыми, по дистанции.

### 5.5 `tiles`

```json
{
  "origin_tile": [1200, 860],
  "w": 80, "h": 50,
  "cells_b64": "<base64 uint8, row-major>",
  "light_b64": "<base64 uint8, row-major>",
  "unknown_b64": "<base64 битовая маска, row-major>"
}
```

Биты `cells`: `0 SOLID`, `1 PLATFORM`, `2 LAVA`, `3 WATER`, `4 WALL`, `5 ACTUATED`,
`6-7` резерв. Наклоны/полублоки — v2.

Окно центрируется на игроке, обрезается по viewport. Все сводки («провал 7 тайлов»,
«лава в 3 справа») строятся **в Python**, не в моде.

### 5.6 `world`

`{time_of_day: "day"|"night", time_fraction: f, biome: [...], depth: "surface"|
"underground"|"cavern"|"underworld", weather, moon_phase, hardmode, blood_moon}`

Биомы — из флагов `Player.Zone*`; глубина — из позиции относительно
`worldSurface` / `rockLayer` / `UnderworldLayer`.

### 5.7 `events[]`

Кольцевой буфер последних 16 событий: `{tick, type, data}`.

v1 только то, что снимается с хуков однозначно:

| type | data | хук |
|---|---|---|
| `damage_taken` | `{amount, source_name?, source_type_id?}` | `OnHurt(Player.HurtInfo)` |
| `death` | `{damage, source}` | `Kill(...)` |
| `respawn` | `{}` | `OnRespawn()` |
| `biome_changed` | `{entered, left}` | дельта `Zone*` |
| `time_changed` | `{to}` | дельта `Main.dayTime` |

Остальное (подбор, убийство, крафт, установка тайла) выводится в Python из дельт
состояния. Не тащить это в мод.

### 5.8 `truncated`

`{entities: bool, pickups: bool, projectiles: bool, events: bool}`

Флаг на список, а не один общий: важно знать, какой именно список обрезан.
Инвариант: список на лимите ⇒ `true`; ниже лимита ⇒ `false`.

### 5.9 `body` — ощущение тела

Имена проверены зондом на живой игре (logs/probe.log). Скорости в тайлах/сек,
замедления в тайлах/сек² (пересчёт из px/тик: /16*60 и /16*3600).

| Поле | Тип | Источник |
|---|---|---|
| `max_run_speed`, `acc_run_speed`, `move_speed` | f | одноимённые поля Player |
| `run_accel`, `run_slowdown` | f | `runAcceleration`, `runSlowdown` |
| `max_fall_speed` | f | `maxFallSpeed` |
| `jump` | int | `Player.jump` — счётчик тиков, НЕ высота |
| `jump_speed_boost`, `jump_boost`, `auto_jump` | f, bool, bool | |
| `ice_skate`, `slippy`, `slippy2`, `sticky`, `powerrun`, `running_on_sand` | bool | |
| `wings_logic`, `wing_time`, `wing_time_max` | int, f, int | |

TODO: определение езды на маунте не проверено, в v1 отсутствует.
Важно: флаг `slippy` может быть true при обычном трении. Истину дают числа.

### 5.10 `weapon` — свойства предмета в руке

| Поле | Тип | Источник |
|---|---|---|
| `damage_type` | string | `DamageType`, имя класса без namespace |
| `damage`, `original_damage` | int | `damage`, `OriginalDamage` |
| `use_time`, `use_animation`, `reuse_delay` | int | тики |
| `use_style`, `use_turn`, `auto_reuse`, `channel` | int, bool, bool, bool | |
| `shoot`, `shoot_speed`, `use_ammo`, `ammo`, `mana` | int, f, int, int, int | |
| `knockback`, `crit`, `no_use_graphic` | f, int, bool | |
| `pick`, `axe`, `hammer`, `create_tile` | int | |

**Класс урона НЕ выводится из `shoot`.** Измерено: бумеранг имеет `shoot=6`,
но класс melee. Признаки режима — совокупность `damage_type` + `use_style` + `channel`.

Замеренная база (без экипировки на скорость):
- Серебряный меч: Melee, useStyle 1, shoot 0, useTime 20, damage 14
- Зачарованный бумеранг: MeleeNoSpeed, useStyle 1, shoot 6, shootSpeed 10, damage 17
- Жезл: MeleeNoSpeed, useStyle 5, channel true, shoot 947, useTime 45, damage 9
- Булава на цепи (в логе имя «Жезл»): MeleeNoSpeed, useStyle 5, channel true,
  shoot 947, shootSpeed 11, useTime 45, damage 9, noUseGraphic true

### 5.11 `use_state` — что персонаж делает сейчас

| Поле | Тип | Источник |
|---|---|---|
| `channel` | bool | `Player.channel` — удерживает канал |
| `item_animation` | int | `Player.itemAnimation` — тиков до конца использования |
| `item_time` | int | `Player.itemTime` — задержка перед следующим |
| `held_proj` | int | `Player.heldProj` — индекс снаряда в руке, -1 = нет |

Зачем: свойства предмета задают, **как** им надо пользоваться, а эти поля —
**чем занят персонаж в данный момент**. Для цепного оружия обязательно:
держать кнопку — крутится, отпустить — летит. Без `channel` политика будет
кликать по булаве как по мечу и не поймёт, почему не работает.

## 6. Unknown vs absent

- `UNKNOWN` в тайлах = не наблюдался (темно / вне экрана).
- Отсутствие сущности в списке = не наблюдалась.
- Память агента хранит наблюдавшееся ранее отдельно, с `age_ticks`. Проекция обязана
  помечать такие данные как `remembered`, чтобы LLM не путала память с текущим кадром.

## 7. Лимиты и порядок

- `entities` ≤ 12, `pickups` ≤ 8, `projectiles` ≤ 10, `events` ≤ 16.
- Сортировка детерминированная: по дистанции до игрока, при равенстве — по `id`.
- Обрезка помечается в `truncated.<list>`. Список на лимите ⇒ `true`, ниже лимита ⇒ `false`.

## 8. Бюджеты

- Сообщение состояния: типично ≤ 16 КБ, потолок 64 КБ.
- Текстовая проекция для LLM: ≤ 1200 токенов. Сырое состояние в LLM **не передаётся**.

## 9. Деградация и watchdog

- Нет состояния > 500 мс → оркестратор помечает `stale`, шлёт нейтральные команды, логирует.
- Нет состояния > 3 с → цель приостанавливается, переход в безопасное удержание.
- Мод при потере связи снимает флаги управления и продолжает пытаться подключиться.
- Все инциденты пишутся в `logs/runs/<run_id>/bridge.jsonl`.

## 10. Версионирование

- Добавление опционального поля — без смены версии.
- Удаление, переименование, смена семантики или единиц — **мажорный бамп**.
- Каждое сообщение и каждая строка лога несут `schema_version`.
- Политики и промпты пинуются к версии явно.

## 11. Отложено в v2

Быстрый поток 60 Гц для мотора; наклоны/полублоки в тайлах; изображение карты;
содержимое сундуков; дамп рецептов (отдельный одноразовый файл при загрузке мира,
не per-tick); housing-валидность; NPC-таксономия подробно.

## 12. Приёмочные тесты

1. Мод грузится, игра не падает, 5 минут стабильных 60 FPS.
2. 5 минут приёма: 0 разрывов, `seq` без пропусков, `tick` монотонен.
3. Валидация всех сообщений против `schemas/state.schema.json` — 0 ошибок формы;
   плюс семантический валидатор — 0 ошибок смысла (поперечные инварианты, которые
   JSON Schema не выражает: длины base64, попадание в viewport, монотонность tick/seq,
   согласованность truncated, unknown-маска, уникальность слотов и id, hp ≤ max_hp).4. В состоянии нет ни одной сущности за пределами viewport (+2 тайла).
5. В `tiles` все клетки вне viewport или ниже порога света помечены `UNKNOWN`.
6. Команда «вправо 3 с, прыжок» исполняется, задержка < 50 мс, `controls_applied` совпадает.
7. Обрыв связи: персонаж останавливается, лог фиксирует инцидент, реконнект проходит.
8. Реплей: по `state.jsonl` + `action.jsonl` сессия воспроизводится покадрово.
9. Длины base64: `cells_b64` и `light_b64` = `w*h` байт, `unknown_b64` = `ceil(w*h/8)`.
10. `inventory.slot` уникальны в кадре; `entities.id` уникальны в кадре.

## Приложение A. Проверенные факты tML

Ветка `stable`, репозиторий `tModLoader/tModLoader`. ExampleMod лежит **внутри** него:
`ExampleMod/`, не отдельный репозиторий.

- `public virtual void SetControls()` — вызывается после `PreUpdate`, только локальный
  клиент. Точка применения флагов управления.
- `ProcessTriggers(TriggersSet)` — хук кейбиндов, для наших задач не нужен.
- `OnHurt(Player.HurtInfo)` — перед снижением HP. `PostHurt` — только если выжил.
- `Kill(double damage, int hitDirection, bool pvp, PlayerDeathReason damageSource)`,
  `OnRespawn()`.
- `.csproj` импортирует `..\tModLoader.targets`; TargetFramework явно не задаётся.
- `build.txt`: `author`, `displayName`, `version`, `buildIgnore`, `includeSource`.

**Сверить по исходникам перед написанием мода:** точное имя метода яркости в `Lighting`,
структуру `Tile` (`HasTile`, `TileType`, `WallType`, `LiquidAmount`, `LiquidType`,
`HasActuator`, `IsActuated`), способ получения имени NPC (`TypeName` / `Lang`),
имена флагов `Player.Zone*`.