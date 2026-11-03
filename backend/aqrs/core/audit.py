"""Piste d'audit append-only (JSONL) avec chainage par hash : toute modification a posteriori est detectable."""
from __future__ import annotations

import hashlib
import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .settings import get_settings

_lock = threading.Lock()
_GENESIS = "0" * 64


def _path() -> Path:
    p = get_settings().data_dir / "audit"
    p.mkdir(parents=True, exist_ok=True)
    return p / "audit.jsonl"


def _last_hash(path: Path) -> str:
    if not path.exists():
        return _GENESIS
    last = ""
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                last = line
    return json.loads(last)["hash"] if last else _GENESIS


def _digest(record: dict[str, Any]) -> str:
    body = json.dumps(record, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def audit(event: str, actor: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    with _lock:
        path = _path()
        record: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
            "event": event,
            "actor": actor,
            "details": json.loads(json.dumps(details or {}, default=str)),
            "prev": _last_hash(path),
        }
        record["hash"] = _digest(record)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record


def read_audit(limit: int = 200) -> list[dict[str, Any]]:
    path = _path()
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(x) for x in lines[-limit:] if x.strip()]


def verify_chain() -> tuple[bool, int]:
    """Recalcule la chaine. Retourne (intacte, nombre d'enregistrements verifies)."""
    path = _path()
    if not path.exists():
        return True, 0
    prev = _GENESIS
    n = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        rec = json.loads(line)
        h = rec.pop("hash")
        if rec["prev"] != prev or _digest(rec) != h:
            return False, n
        prev = h
        n += 1
    return True, n
