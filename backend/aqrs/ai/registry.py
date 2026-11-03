"""Model Registry + Capability Manager : modeles declares (config/models.yaml) et modeles detectes (sonde)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from ..core.config import load_yaml
from ..core.logs import get_logger
from .providers import LLMProvider, NullProvider, OllamaProvider, OpenAICompatProvider, ProviderError

log = get_logger("ai.registry")


@dataclass
class ModelEntry:
    key: str
    provider: str
    name: str
    params_b: float
    ram_gb: float
    context: int
    capabilities: list[str]
    on_demand: bool = False
    think_param: bool = False
    available: bool | None = None  # None = pas encore sonde
    detail: dict = field(default_factory=dict)


class ModelRegistry:
    def __init__(self, config: dict | None = None) -> None:
        cfg = config or load_yaml("models.yaml")
        self.config = cfg
        self.providers: dict[str, LLMProvider] = {}
        for pname, p in cfg["providers"].items():
            kind = p["kind"]
            if kind == "ollama":
                self.providers[pname] = OllamaProvider(pname, p["base_url"], p.get("timeout_s", 300))
            elif kind == "openai_compat":
                self.providers[pname] = OpenAICompatProvider(pname, p["base_url"], p.get("timeout_s", 240),
                                                             p.get("api_key_env"))
            else:
                self.providers[pname] = NullProvider(pname)
        self.models: dict[str, ModelEntry] = {
            k: ModelEntry(key=k, provider=v["provider"], name=v["name"], params_b=v.get("params_b", 0),
                          ram_gb=v.get("ram_gb", 0), context=v.get("context", 0), capabilities=v.get("capabilities", []),
                          on_demand=v.get("on_demand", False), think_param=v.get("think_param", False))
            for k, v in cfg["models"].items()
        }
        self.agent_chains: dict[str, list[str]] = dict(cfg.get("agents", {}))
        self.last_probe: dict = {}
        self._probe_ts = 0.0

    def probe(self, force: bool = False, ttl: float = 60.0) -> dict:
        """Interroge chaque fournisseur ; marque chaque modele declare disponible ou non. Aucun telechargement."""
        if not force and time.time() - self._probe_ts < ttl and self.last_probe:
            return self.last_probe
        out = {}
        for pname, prov in self.providers.items():
            entry = {"kind": prov.kind, "base_url": prov.base_url, "reachable": False, "models": [], "error": None}
            try:
                entry["models"] = prov.list_models()
                entry["reachable"] = True
                if isinstance(prov, OllamaProvider):
                    entry["version"] = prov.version()
                    entry["loaded"] = prov.loaded_models()
            except ProviderError as exc:
                entry["error"] = str(exc)
            out[pname] = entry
        for m in self.models.values():
            p = out.get(m.provider, {})
            names = {x["name"] for x in p.get("models", [])}
            m.available = m.provider == "none" or (p.get("reachable", False) and m.name in names)
        # Modeles presents mais non declares : signales pour que l'utilisateur puisse les ajouter.
        declared = {(m.provider, m.name) for m in self.models.values()}
        for pname, p in out.items():
            p["undeclared"] = [x["name"] for x in p.get("models", []) if (pname, x["name"]) not in declared]
        self.last_probe, self._probe_ts = out, time.time()
        log.info("sonde IA", extra={"data": {k: v["reachable"] for k, v in out.items()}})
        return out

    def capable(self, capability: str) -> list[ModelEntry]:
        return [m for m in self.models.values() if capability in m.capabilities and m.available]

    def set_agent_chain(self, agent: str, chain: list[str]) -> None:
        unknown = [c for c in chain if c not in self.models]
        if unknown:
            raise KeyError(f"Modeles inconnus : {unknown}")
        if "none" not in chain:
            chain = [*chain, "none"]  # le mode sans IA reste toujours le dernier recours
        self.agent_chains[agent] = chain

    def as_dict(self) -> dict:
        return {"models": [m.__dict__ for m in self.models.values()], "agents": self.agent_chains,
                "providers": {k: {"kind": v.kind, "base_url": v.base_url} for k, v in self.providers.items()}}


_registry: ModelRegistry | None = None


def get_registry() -> ModelRegistry:
    global _registry
    if _registry is None:
        _registry = ModelRegistry()
    return _registry


def reset_registry() -> None:
    global _registry
    _registry = None
