"""Usage Monitor + Token and Cost Tracker : chaque appel est journalise (JSONL) et agrege."""
from __future__ import annotations

import json
import threading
from collections import defaultdict
from datetime import UTC, datetime

from ..core.config import load_yaml
from ..core.settings import get_settings

_lock = threading.Lock()


def _path():
    p = get_settings().data_dir / "ai_usage.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def cost_eur(model_key: str, tokens: int) -> float:
    table = load_yaml("models.yaml").get("cost_per_1k_tokens_eur", {"default": 0.0})
    return tokens / 1000 * float(table.get(model_key, table.get("default", 0.0)))


def record(agent: str, model_key: str, provider: str, ok: bool, tokens_in: int = 0, tokens_out: int = 0,
           latency_ms: float = 0.0, error: str | None = None, fallback_from: str | None = None) -> dict:
    rec = {"ts": datetime.now(UTC).isoformat(timespec="seconds"), "agent": agent, "model": model_key,
           "provider": provider, "ok": ok, "tokens_in": tokens_in, "tokens_out": tokens_out,
           "latency_ms": round(latency_ms, 1), "cost_eur": cost_eur(model_key, tokens_in + tokens_out),
           "error": error, "fallback_from": fallback_from}
    with _lock, open(_path(), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read(limit: int = 500) -> list[dict]:
    p = _path()
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8").splitlines()[-limit:]:
        try:
            out.append(json.loads(line))
        except ValueError:  # ligne vide ou coupee par un arret brutal : le reste du suivi reste lisible
            continue
    return out


def summary() -> dict:
    by_model: dict[str, dict] = defaultdict(lambda: {"calls": 0, "ok": 0, "tokens_in": 0, "tokens_out": 0,
                                                     "latency_ms_total": 0.0, "cost_eur": 0.0})
    by_agent: dict[str, int] = defaultdict(int)
    for r in read(100000):
        m = by_model[r["model"]]
        m["calls"] += 1
        m["ok"] += int(r["ok"])
        m["tokens_in"] += r["tokens_in"]
        m["tokens_out"] += r["tokens_out"]
        m["latency_ms_total"] += r["latency_ms"]
        m["cost_eur"] += r["cost_eur"]
        by_agent[r["agent"]] += 1
    for m in by_model.values():
        m["avg_latency_s"] = round(m["latency_ms_total"] / max(m["calls"], 1) / 1000, 2)
        m["success_rate"] = round(m["ok"] / max(m["calls"], 1), 3)
    return {"by_model": dict(by_model), "by_agent": dict(by_agent)}
