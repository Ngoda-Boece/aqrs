"""Arret d'urgence global. Une fois active, aucun workflow ni ordre simule ne peut demarrer."""
from __future__ import annotations

from datetime import UTC, datetime

from .audit import audit
from .state import StateUnreadable, get_store


class KillSwitchEngaged(RuntimeError):
    """Levee quand une action est tentee alors que l'arret d'urgence est actif."""


def is_engaged() -> bool:
    return bool(status().get("engaged", False))


def engage(reason: str, actor: str = "human") -> dict:
    state = {"engaged": True, "reason": reason, "actor": actor, "at": datetime.now(UTC).isoformat()}
    get_store().set("killswitch", state)
    audit("killswitch.engage", actor=actor, details=state)
    return state


def release(actor: str = "human") -> dict:
    if actor != "human":
        # Un agent ne peut jamais relacher l'arret d'urgence.
        audit("killswitch.release_denied", actor=actor, details={})
        raise PermissionError("Seul un humain peut desactiver l'arret d'urgence.")
    state = {"engaged": False, "reason": None, "actor": actor, "at": datetime.now(UTC).isoformat()}
    get_store().set("killswitch", state)
    audit("killswitch.release", actor=actor, details=state)
    return state


def status() -> dict:
    try:
        return get_store().get("killswitch", {"engaged": False})
    except StateUnreadable as exc:
        # Dans le doute, l'arret reste actif : c'est a un humain de le relacher.
        return {"engaged": True, "reason": str(exc), "actor": "system", "at": None}


def guard(action: str) -> None:
    if is_engaged():
        audit("killswitch.blocked", actor="system", details={"action": action})
        raise KillSwitchEngaged(f"Arret d'urgence actif : action '{action}' refusee.")
