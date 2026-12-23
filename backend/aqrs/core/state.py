"""Stockage d'etat partage (kill-switch, compteurs) : Redis si configure, sinon fichier JSON local.

Le repli fichier permet au kill-switch de fonctionner meme si Redis est arrete (mode degrade).
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from .logs import get_logger
from .settings import get_settings

log = get_logger("core.state")


class StateUnreadable(RuntimeError):
    """Le fichier d'etat existe mais ne peut pas etre lu."""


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
            except Exception as exc:
                log.warning("Redis injoignable (%s) : etat garde dans %s", type(exc).__name__, self._path)
                self._redis = None

    @property
    def backend(self) -> str:
        return "redis" if self._redis is not None else "file"

    def _read_file(self) -> dict[str, Any]:
        if self._path.exists():
            try:
                data = json.loads(self._path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return data
            except ValueError:  # JSON ou encodage invalide
                pass
            raise StateUnreadable(f"Fichier d'etat illisible : {self._path}")
        return {}

    def get(self, key: str, default: Any = None) -> Any:
        """Valeur la plus recente (champ "at") entre Redis et le fichier.

        Redis peut etre en retard : une ecriture faite pendant qu'il etait arrete n'existe que dans le fichier.
        Leve StateUnreadable si le fichier est abime.
        """
        remote = None
        if self._redis is not None:
            try:
                raw = self._redis.get(f"aqrs:{key}")
                remote = json.loads(raw) if raw is not None else None
            except Exception as exc:
                log.warning("Lecture Redis impossible (%s) : etat lu dans le fichier", type(exc).__name__)
        with self._lock:
            local = self._read_file().get(key)
        if remote is None or local is None:
            return next((v for v in (remote, local) if v is not None), default)
        if isinstance(remote, dict) and isinstance(local, dict):
            return max(remote, local, key=lambda v: str(v.get("at") or ""))
        return remote

    def set(self, key: str, value: Any) -> None:
        if self._redis is not None:
            try:
                self._redis.set(f"aqrs:{key}", json.dumps(value, default=str))
            except Exception as exc:
                log.warning("Ecriture Redis impossible (%s) : etat garde dans le fichier", type(exc).__name__)
        # Toujours ecrire aussi dans le fichier : si Redis tombe, l'etat reste connu.
        with self._lock:
            try:
                data = self._read_file()
            except StateUnreadable:
                damaged = self._path.with_name(f"state.damaged-{time.time_ns()}.json")
                self._path.replace(damaged)
                log.error("Fichier d'etat illisible mis de cote : %s", damaged)
                data = {}
            data[key] = value
            self._write_file(data)

    def _write_file(self, data: dict[str, Any]) -> None:
        """Remplacement atomique : une coupure au milieu laisse l'ancien fichier intact."""
        tmp = self._path.with_name(f"{self._path.name}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, default=str, indent=1), encoding="utf-8")
        for attempt in range(20):
            try:
                os.replace(tmp, self._path)
                return
            except PermissionError:  # Windows : un autre processus lit le fichier
                if attempt == 19:
                    raise
                time.sleep(0.05)


_store: StateStore | None = None


def get_store() -> StateStore:
    global _store
    if _store is None:
        _store = StateStore()
    return _store


def reset_store() -> None:
    global _store
    _store = None
