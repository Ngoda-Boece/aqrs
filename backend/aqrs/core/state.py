"""Stockage d'etat partage (kill-switch, compteurs) : Redis si configure, sinon fichier JSON local.

Le repli fichier permet au kill-switch de fonctionner meme si Redis est arrete (mode degrade).
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

from .settings import get_settings


class StateStore:
    def __init__(self) -> None:
        s = get_settings()
        self._lock = threading.Lock()
        self._path: Path = s.data_dir / "state.json"
        self._redis = None
        if s.redis_url:
            try:
                import redis

                client = redis.Redis.from_url(s.redis_url, socket_connect_timeout=1, socket_timeout=1)
                client.ping()
                self._redis = client
            except Exception:
                self._redis = None

    @property
    def backend(self) -> str:
        return "redis" if self._redis is not None else "file"

    def _read_file(self) -> dict[str, Any]:
        if self._path.exists():
            try:
                return json.loads(self._path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                return {}
        return {}

    def get(self, key: str, default: Any = None) -> Any:
        if self._redis is not None:
            try:
                raw = self._redis.get(f"aqrs:{key}")
                if raw is not None:
                    return json.loads(raw)
            except Exception:
                pass
        with self._lock:
            return self._read_file().get(key, default)

    def set(self, key: str, value: Any) -> None:
        if self._redis is not None:
            try:
                self._redis.set(f"aqrs:{key}", json.dumps(value, default=str))
            except Exception:
                pass
        # Toujours ecrire aussi dans le fichier : si Redis tombe, l'etat reste connu.
        with self._lock:
            data = self._read_file()
            data[key] = value
            self._path.write_text(json.dumps(data, default=str, indent=1), encoding="utf-8")


_store: StateStore | None = None


def get_store() -> StateStore:
    global _store
    if _store is None:
        _store = StateStore()
    return _store


def reset_store() -> None:
    global _store
    _store = None
