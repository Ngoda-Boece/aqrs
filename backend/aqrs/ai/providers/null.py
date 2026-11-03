"""Mode SANS IA : fournisseur deterministe toujours disponible.

Il ne "genere" rien : l'appelant fournit une fonction de gabarit (template) qui construit la reponse
a partir des chiffres calcules par le moteur. Le systeme reste ainsi complet et reproductible sans LLM.
"""
from __future__ import annotations

from .base import LLMProvider, LLMResponse


class NullProvider(LLMProvider):
    kind = "null"

    def list_models(self) -> list[dict]:
        return [{"name": "deterministic-templates"}]

    def chat(self, model, messages, json_schema=None, temperature=0.2, max_tokens=800, think=False, timeout_s=None):
        return LLMResponse(text="", model="deterministic-templates", provider="none")
