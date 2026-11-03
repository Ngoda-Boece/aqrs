"""Gestionnaire de taches longues (recherches, ML, simulations) executees dans des threads.

L'API reste reactive : POST renvoie un identifiant de tache, GET /api/jobs/{id} donne l'avancement.
Le kill-switch empeche le demarrage de nouvelles taches et interrompt les workflows a l'etape suivante.
"""
from __future__ import annotations

import threading
import traceback
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from ..core.killswitch import guard

_pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="aqrs-job")
_lock = threading.Lock()
JOBS: dict[str, dict[str, Any]] = {}


def submit(kind: str, fn: Callable[..., Any], *args, label: str = "", **kwargs) -> str:
    guard(f"job:{kind}")
    jid = f"JOB-{uuid.uuid4().hex[:8]}"
    with _lock:
        JOBS[jid] = {"id": jid, "kind": kind, "label": label, "status": "queued", "result": None, "error": None,
                     "created_at": datetime.now(UTC).isoformat(timespec="seconds"), "finished_at": None}

    def run():
        with _lock:
            JOBS[jid]["status"] = "running"
        try:
            res = fn(*args, **kwargs)
            with _lock:
                JOBS[jid].update(status="done", result=res)
        except Exception as exc:
            with _lock:
                JOBS[jid].update(status="error", error=f"{type(exc).__name__}: {exc}", trace=traceback.format_exc()[-2000:])
        finally:
            with _lock:
                JOBS[jid]["finished_at"] = datetime.now(UTC).isoformat(timespec="seconds")

    _pool.submit(run)
    return jid


def get(jid: str) -> dict | None:
    with _lock:
        j = JOBS.get(jid)
        return dict(j) if j else None


def listing(limit: int = 50) -> list[dict]:
    with _lock:
        items = sorted(JOBS.values(), key=lambda j: j["created_at"], reverse=True)[:limit]
        return [{k: v for k, v in j.items() if k not in ("result", "trace")} for j in items]
