"""Etat du systeme, parametres non sensibles, arret d'urgence, audit."""
from __future__ import annotations

import httpx
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ... import __version__
from ...core import killswitch
from ...core.audit import read_audit, verify_chain
from ...core.config import load_yaml
from ...core.settings import get_settings
from ...core.state import get_store
from ...db.session import get_engine

router = APIRouter(prefix="/api/system", tags=["system"])


def _mlflow_ok(uri: str | None) -> bool | None:
    if not uri:
        return None
    try:
        return httpx.get(uri.rstrip("/") + "/health", timeout=1.5).status_code == 200
    except Exception:
        return False


@router.get("/status")
def status():
    s = get_settings()
    eng = get_engine()
    db_ok = True
    try:
        with eng.connect() as c:
            c.exec_driver_sql("SELECT 1")
    except Exception:
        db_ok = False
    chain_ok, n = verify_chain()
    return {"version": __version__, "env": s.env, "database": {"dialect": eng.dialect.name, "ok": db_ok},
            "state_backend": get_store().backend, "mlflow": {"uri": s.mlflow_uri or "local", "ok": _mlflow_ok(s.mlflow_uri)},
            "ai_mode": s.ai_mode, "killswitch": killswitch.status(), "audit": {"intact": chain_ok, "records": n},
            "live_trading": False, "network_allowed": s.allow_network}


@router.get("/settings")
def settings():
    s = get_settings()
    return {"env": s.env, "ai_mode": s.ai_mode, "api_port": s.api_port, "allow_network": s.allow_network,
            "risk_limits": load_yaml("risk_limits.yaml"), "agents_permissions": load_yaml("agents.yaml"),
            "data_sources": load_yaml("data_sources.yaml"),
            "note": "Les limites de risque se modifient dans config/risk_limits.yaml (action humaine, journalisee au demarrage)."}


class KillRequest(BaseModel):
    reason: str = "Arret manuel depuis l'interface"


@router.post("/killswitch/engage")
def engage(body: KillRequest):
    return killswitch.engage(body.reason, actor="human")


class ReleaseRequest(BaseModel):
    # Corps JSON obligatoire : un formulaire HTML poste depuis un autre site (requete "simple", sans
    # pre-verification CORS) ne peut pas envoyer de JSON, donc ne peut plus relacher l'arret d'urgence.
    confirm: bool


@router.post("/killswitch/release")
def release(body: ReleaseRequest):
    if not body.confirm:
        raise HTTPException(422, "Confirmation requise : envoyer {\"confirm\": true}.")
    try:
        return killswitch.release(actor="human")
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc


@router.get("/audit")
def audit_log(limit: int = 200):
    ok, n = verify_chain()
    return {"intact": ok, "records": n, "events": list(reversed(read_audit(limit)))}
