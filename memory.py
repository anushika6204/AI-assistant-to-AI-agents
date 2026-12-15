"""Task 4 - long-term memory (JSON file) + per-run snapshots. Short-term memory = agent history."""
import json
import os
import pathlib
from typing import Any


def _store() -> pathlib.Path:
    return pathlib.Path(os.environ.get("AGENT_MEMORY_PATH", "memory.json"))


def _traces_dir() -> pathlib.Path:
    return pathlib.Path(os.environ.get("AGENT_TRACES_DIR", "traces"))


def _load() -> dict[str, str]:
    s = _store()
    return json.loads(s.read_text(encoding="utf-8")) if s.exists() else {}


def remember(key: str, value: str) -> str:
    if not key.strip():
        raise ValueError("key must be non-empty")
    data = _load()
    data[key] = value
    tmp = _store().with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
    tmp.replace(_store())  # atomic: a crash never leaves half-written memory
    return f"stored {key}"


def recall(key: str) -> str:
    return _load().get(key, "not found")


def snapshot(run_id: str, history: list[dict], trace: list[dict] | None = None,
             meta: dict[str, Any] | None = None) -> pathlib.Path:
    d = _traces_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"run_{run_id}.json"
    path.write_text(json.dumps({"run_id": run_id, "meta": meta or {}, "history": history,
                                "trace": trace or []}, indent=2), encoding="utf-8")
    return path
