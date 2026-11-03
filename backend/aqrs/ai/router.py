"""Model Router + Fallback Manager.

Pour un agent, on essaie les modeles de sa chaine dans l'ordre : modele disponible, non en quarantaine,
reponse JSON valide selon le schema Pydantic. En cas d'echec (indisponible, delai, JSON invalide),
le modele est mis en quarantaine quelques minutes et on passe au suivant. Le dernier maillon est
toujours le mode sans IA (gabarit deterministe fourni par l'agent) : le workflow ne s'arrete jamais
a cause d'un LLM.
"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from ..core.config import load_yaml
from ..core.logs import get_logger
from ..core.settings import get_settings
from . import usage
from .providers import ProviderError
from .registry import ModelRegistry, get_registry

log = get_logger("ai.router")
T = TypeVar("T", bound=BaseModel)


@dataclass
class RoutedResult:
    output: BaseModel
    model: str
    provider: str
    used_llm: bool
    attempts: list[dict]
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: float = 0.0


class ModelRouter:
    def __init__(self, registry: ModelRegistry | None = None) -> None:
        self.registry = registry or get_registry()
        self.quarantine: dict[str, float] = {}
        self.quarantine_s = float(load_yaml("models.yaml").get("quarantine_minutes", 5)) * 60

    def _in_quarantine(self, key: str) -> bool:
        until = self.quarantine.get(key, 0)
        return time.time() < until

    def chain_for(self, agent: str) -> list[str]:
        if get_settings().ai_mode == "none":
            return ["none"]
        return self.registry.agent_chains.get(agent, ["none"])

    @staticmethod
    def _extract_json(text: str) -> str:
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
        m = re.search(r"\{.*\}", text, flags=re.S)
        return m.group(0) if m else text

    def structured(self, agent: str, system: str, prompt: str, schema: type[T], fallback: Callable[[], T],
                   timeout_s: float | None = None, max_tokens: int = 700) -> RoutedResult:
        attempts: list[dict] = []
        self.registry.probe()
        prev_failed: str | None = None
        for key in self.chain_for(agent):
            entry = self.registry.models.get(key)
            if entry is None:
                continue
            if entry.provider == "none":
                out = fallback()
                usage.record(agent, "none", "none", True, fallback_from=prev_failed)
                attempts.append({"model": "none", "ok": True})
                return RoutedResult(out, "none", "none", False, attempts)
            if not entry.available or self._in_quarantine(key) or entry.on_demand:
                reason = "indisponible" if not entry.available else "quarantaine" if self._in_quarantine(key) else "a la demande"
                attempts.append({"model": key, "ok": False, "skipped": reason})
                continue
            provider = self.registry.providers[entry.provider]
            messages = [{"role": "system", "content": system + "\nReponds uniquement par un objet JSON valide."},
                        {"role": "user", "content": prompt}]
            try:
                resp = provider.chat(entry.name, messages, json_schema=schema.model_json_schema(), max_tokens=max_tokens,
                                     think=False if entry.think_param else None, timeout_s=timeout_s)
                parsed = schema.model_validate(json.loads(self._extract_json(resp.text)))
                usage.record(agent, key, entry.provider, True, resp.tokens_in, resp.tokens_out, resp.latency_ms,
                             fallback_from=prev_failed)
                attempts.append({"model": key, "ok": True, "latency_s": round(resp.latency_ms / 1000, 1)})
                return RoutedResult(parsed, key, entry.provider, True, attempts, resp.tokens_in, resp.tokens_out,
                                    resp.latency_ms)
            except (ProviderError, ValidationError, json.JSONDecodeError, KeyError) as exc:
                err = f"{type(exc).__name__}: {str(exc)[:200]}"
                log.warning("echec modele %s pour %s : %s", key, agent, err)
                usage.record(agent, key, entry.provider, False, error=err, fallback_from=prev_failed)
                attempts.append({"model": key, "ok": False, "error": err})
                self.quarantine[key] = time.time() + self.quarantine_s
                prev_failed = key
        out = fallback()
        return RoutedResult(out, "none", "none", False, attempts)


_router: ModelRouter | None = None


def get_router() -> ModelRouter:
    global _router
    if _router is None:
        _router = ModelRouter()
    return _router


def reset_router() -> None:
    global _router
    _router = None
