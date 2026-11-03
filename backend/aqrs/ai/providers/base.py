"""Interface des fournisseurs de modeles de langage."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class LLMResponse:
    text: str
    model: str
    provider: str
    tokens_in: int = 0
    tokens_out: int = 0
    latency_ms: float = 0.0
    raw: dict[str, Any] = field(default_factory=dict)


class ProviderError(RuntimeError):
    pass


class LLMProvider(ABC):
    kind: str = "base"

    def __init__(self, name: str, base_url: str = "", timeout_s: float = 120.0) -> None:
        self.name, self.base_url, self.timeout_s = name, base_url.rstrip("/"), timeout_s

    @abstractmethod
    def list_models(self) -> list[dict]:
        """Modeles reellement presents chez le fournisseur (sonde)."""

    @abstractmethod
    def chat(self, model: str, messages: list[dict], json_schema: dict | None = None, temperature: float = 0.2,
             max_tokens: int = 800, think: bool | None = False, timeout_s: float | None = None) -> LLMResponse:
        """Appel de chat. json_schema : sortie structuree demandee (si supportee)."""
