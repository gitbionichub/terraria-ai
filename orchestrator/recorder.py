"""Запись сессии: state.jsonl, action.jsonl, эталонные кадры."""
import json, os, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Recorder:
    def __init__(self, run_id=None):
        self.run_id = run_id or time.strftime("run_%Y%m%d_%H%M%S")
        self.dir = os.path.join(ROOT, "logs", "runs", self.run_id)
        os.makedirs(self.dir, exist_ok=True)
        self.fixtures_dir = os.path.join(ROOT, "tests", "fixtures")
        os.makedirs(self.fixtures_dir, exist_ok=True)
        self._s = open(os.path.join(self.dir, "state.jsonl"), "w", encoding="utf-8")
        self._a = open(os.path.join(self.dir, "action.jsonl"), "w", encoding="utf-8")
        self.n_state = self.n_action = 0
        with open(os.path.join(self.dir, "meta.json"), "w", encoding="utf-8") as f:
            json.dump({
                "run_id": self.run_id,
                "schema_version": 1,
                "started_ms": int(time.time() * 1000),
                "note": "run_id выдан оркестратором: мод его пока не шлёт"
            }, f, ensure_ascii=False, indent=1)

    def state(self, msg):
        self._s.write(json.dumps(msg, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.n_state += 1
        if self.n_state % 200 == 0:
            self._s.flush()

    def action(self, obj):
        self._a.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.n_action += 1
        self._a.flush()

    def fixture(self, msg, name):
        path = os.path.join(self.fixtures_dir, name + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(msg, f, ensure_ascii=False, indent=1)
        return path

    def close(self):
        for f in (self._s, self._a):
            try:
                f.flush(); f.close()
            except Exception:
                pass