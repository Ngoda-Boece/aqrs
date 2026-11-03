"""Socle commun des agents : permissions par outil, journal d'activite, tableau d'etat, appel LLM route."""
from __future__ import annotations

import fnmatch
import threading
import time
import traceback
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, TypeVar

from pydantic import BaseModel

from ..ai.router import RoutedResult, get_router
from ..core.audit import audit
from ..core.config import load_yaml
from ..core.killswitch import guard
from ..core.logs import get_logger

T = TypeVar("T", bound=BaseModel)
log = get_logger("agents")

AGENT_INFO: dict[str, dict[str, str]] = {
    "orchestrator": {"title": "Central Orchestrator", "role": "Coordonne le workflow de recherche, verifie la coherence, relance ou arrete."},
    "market_data": {"title": "Market Data Agent", "role": "Collecte, nettoie, valide et stocke les donnees de marche."},
    "macro": {"title": "Macroeconomic Research Agent", "role": "Analyse inflation, taux, croissance, emploi ; regimes macro."},
    "fundamental": {"title": "Fundamental Analyst", "role": "Ratios, DCF, comparables, qualite des resultats."},
    "technical": {"title": "Technical Research Agent", "role": "Indicateurs techniques et caracteristiques statistiques."},
    "quant": {"title": "Quantitative Research Agent", "role": "Hypotheses, tests statistiques, strategies, backtests."},
    "ml": {"title": "Machine Learning Researcher", "role": "Features, entrainement walk-forward, surapprentissage, derive."},
    "portfolio": {"title": "Portfolio Manager", "role": "Allocation simulee, optimisation, attribution."},
    "risk": {"title": "Risk Manager", "role": "Agent independant : mesures de risque, stress tests, VETO."},
    "compliance": {"title": "Compliance & Audit Agent", "role": "Biais, tracabilite, reproductibilite, couts."},
}


class PermissionDenied(PermissionError):
    pass


class StatusBoard:
    """Etat en memoire des agents (lu par l'API / l'UI)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.state: dict[str, dict] = {a: {"agent": a, **AGENT_INFO[a], "status": "idle", "task": None, "model": None,
                                           "last_result": None, "last_error": None, "runs": 0, "errors": 0,
                                           "updated_at": None} for a in AGENT_INFO}
        self.events: list[dict] = []

    def update(self, agent: str, **kw) -> None:
        with self._lock:
            self.state[agent].update(kw, updated_at=datetime.now(UTC).isoformat(timespec="seconds"))
            ev = {"ts": self.state[agent]["updated_at"], "agent": agent, **{k: v for k, v in kw.items() if k != "last_result"}}
            self.events.append(ev)
            self.events = self.events[-500:]

    def snapshot(self) -> list[dict]:
        with self._lock:
            return [dict(v) for v in self.state.values()]


BOARD = StatusBoard()


class Agent:
    name: str = "base"

    def __init__(self) -> None:
        self.permissions: list[str] = load_yaml("agents.yaml").get(self.name, [])
        self.router = get_router()

    # ----- permissions & outils -----
    def allowed(self, tool: str) -> bool:
        return any(fnmatch.fnmatch(tool, p) for p in self.permissions)

    def tool(self, tool: str, fn: Callable[..., Any], *args, **kwargs) -> Any:
        guard(f"{self.name}:{tool}")
        if not self.allowed(tool):
            audit("agent.permission_denied", actor=self.name, details={"tool": tool})
            raise PermissionDenied(f"L'agent {self.name} n'a pas la permission d'utiliser '{tool}'")
        t0 = time.perf_counter()
        BOARD.update(self.name, status="running", task=tool)
        try:
            out = fn(*args, **kwargs)
        except Exception as exc:
            BOARD.update(self.name, status="error", last_error=f"{tool}: {exc}", errors=BOARD.state[self.name]["errors"] + 1)
            log.error("outil %s/%s en erreur : %s", self.name, tool, traceback.format_exc())
            raise
        dt = (time.perf_counter() - t0) * 1000
        BOARD.update(self.name, status="idle", task=None, runs=BOARD.state[self.name]["runs"] + 1,
                     last_result=f"{tool} ({dt:.0f} ms)")
        audit("agent.tool", actor=self.name, details={"tool": tool, "ms": round(dt, 1)})
        return out

    # ----- LLM -----
    def think(self, system: str, prompt: str, schema: type[T], fallback: Callable[[], T],
              timeout_s: float | None = None, use_llm: bool = True) -> RoutedResult:
        guard(f"{self.name}:llm")
        if not use_llm:
            out = fallback()
            return RoutedResult(out, "none", "none", False, [{"model": "none", "ok": True, "reason": "LLM desactive"}])
        BOARD.update(self.name, status="thinking", task="appel LLM")
        res = self.router.structured(self.name, system, prompt, schema, fallback, timeout_s=timeout_s)
        BOARD.update(self.name, status="idle", task=None, model=res.model)
        audit("agent.llm", actor=self.name, details={"model": res.model, "used_llm": res.used_llm, "attempts": res.attempts})
        return res
