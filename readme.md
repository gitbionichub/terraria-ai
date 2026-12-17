terraria-ai/
├── README.md
├── docs/
│   ├── architecture.md          # слои, контракты, потоки данных
│   ├── state_contract_v1.md     # что видит агент, правила восприятия
│   ├── action_contract_v1.md    # что агент может сделать
│   └── decisions.md             # журнал решений: почему так, а не иначе
│
├── schemas/                     # единый источник истины для форматов
│   ├── state.schema.json
│   ├── action.schema.json
│   └── report.schema.json       # рапорт о застревании/провале
│
├── mod/                         # C# tModLoader, источник данных + применение команд
│   └── AIBridge/
│       ├── AIBridge.cs
│       ├── build.txt
│       ├── AIBridge.csproj
│       ├── Bridge/
│       │   ├── TcpBridge.cs
│       │   ├── StateSerializer.cs
│       │   ├── CommandApplier.cs
│       │   └── PerceptionFilter.cs
│       └── Content/
│           ├── AIBridgePlayer.cs
│           └── AIBridgeSystem.cs
│
├── orchestrator/                # Python: мозг, память, навыки, LLM
│   ├── pyproject.toml
│   ├── src/terraria_ai/
│   │   ├── main.py
│   │   ├── transport/           # приём состояния, отправка команд
│   │   ├── perception/          # проекции: числовая для мотора, текст для LLM
│   │   ├── memory/              # карта, вехи, дневник, БД
│   │   ├── planner/             # граф рецептов, маршрут, стоимость
│   │   ├── skills/              # ремонты, крафт, добыча, строительство
│   │   ├── motor/               # политики/скрипты траверса
│   │   ├── llm/                 # промпты, грамматика, клиент llama-server
│   │   ├── safety/              # watchdog, abort, гистерезис
│   │   └── recording/           # JSONL, оверлей, TTS
│   └── tests/
│
├── configs/
│   ├── runtime.yaml             # порты, частоты, пути
│   ├── model.yaml               # модель, контекст, грамматика
│   └── perception.yaml          # пороги света, радиусы, фильтры
│
├── logs/
│   └── runs/<run_id>/           # state.jsonl, action.jsonl, llm.jsonl, diary.md
│
├── worlds/                      # тестовые/тренировочные миры + бэкапы
├── scripts/                     # запуск llama-server, оркестратора, бэкап мира
└── reference/                   # исходники tML / ExampleMod для скармливания ИИ