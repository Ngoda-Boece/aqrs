"""Piste d'audit append-only (JSONL) avec chainage par hash : toute modification a posteriori est detectable."""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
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


@contextmanager
def _process_lock(path: Path, timeout_s: float = 10.0) -> Iterator[None]:
    """Un seul processus ecrit a la fois (API et ligne de commande), sinon deux maillons ont le meme parent."""
    with open(path.with_suffix(".lock"), "a+b") as fh:
        deadline = time.monotonic() + timeout_s
        while True:
            try:
                fh.seek(0)
                if os.name == "nt":
                    import msvcrt

                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.monotonic() > deadline:
                    raise TimeoutError(f"Piste d'audit occupee par un autre processus : {path}") from None
                time.sleep(0.01)
        try:
            yield
        finally:
            fh.seek(0)
            if os.name == "nt":
                msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fh, fcntl.LOCK_UN)


def _parse(line: bytes | str) -> dict[str, Any] | None:
    try:
        rec = json.loads(line)
    except ValueError:
        return None
    return rec if isinstance(rec, dict) and "hash" in rec else None


def _lines_from_end(path: Path, chunk: int = 65536) -> Iterator[bytes]:
    """Lignes de la derniere a la premiere, sans relire tout le fichier."""
    with open(path, "rb") as fh:
        pos = fh.seek(0, os.SEEK_END)
        rest = b""
        while pos > 0:
            size = min(chunk, pos)
            pos -= size
            fh.seek(pos)
            parts = (fh.read(size) + rest).split(b"\n")
            rest = parts[0]
            yield from reversed(parts[1:])
        yield rest


def _repair_tail(path: Path) -> str | None:
    """Une coupure pendant l'ecriture laisse une derniere ligne sans fin. Elle est mise de cote, pas effacee."""
    tail = next(_lines_from_end(path), b"")
    if not tail.strip():
        return None
    if _parse(tail) is not None:
        with open(path, "ab") as fh:
            fh.write(b"\n")
        return None
    aside = path.with_name("audit.damaged.txt")
    with open(aside, "ab") as fh:
        fh.write(tail + b"\n")
    os.truncate(path, path.stat().st_size - len(tail))
    return aside.name


def _last_hash(path: Path) -> str:
    if not path.exists():
        return _GENESIS
    for line in _lines_from_end(path):
        rec = _parse(line) if line.strip() else None
        if rec:
            return rec["hash"]
    return _GENESIS


def _digest(record: dict[str, Any]) -> str:
    body = json.dumps(record, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def audit(event: str, actor: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    path = _path()
    with _lock, _process_lock(path):
        damaged = _repair_tail(path) if path.exists() else None
        if damaged:
            _append(path, "audit.recovered", "system", {"incomplete_line_moved_to": damaged})
        return _append(path, event, actor, details or {})


def _append(path: Path, event: str, actor: str, details: dict[str, Any]) -> dict[str, Any]:
    record: dict[str, Any] = {
        "ts": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "event": event,
        "actor": actor,
        "details": json.loads(json.dumps(details, default=str)),
        "prev": _last_hash(path),
    }
    record["hash"] = _digest(record)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def read_audit(limit: int = 200) -> list[dict[str, Any]]:
    path = _path()
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [rec for x in lines[-limit:] if (rec := _parse(x))]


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
        rec = _parse(line)
        if rec is None:
            return False, n
        h = rec.pop("hash")
        if rec.get("prev") != prev or _digest(rec) != h:
            return False, n
        prev = h
        n += 1
    return True, n
