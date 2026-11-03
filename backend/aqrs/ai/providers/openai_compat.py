"""Fournisseur compatible OpenAI (LM Studio, vLLM, llama.cpp server, Ollama /v1...).

Aucune cle n'est stockee dans le code : une cle eventuelle est lue dans la variable d'environnement
indiquee par `api_key_env` (vide pour LM Studio en local).
"""
from __future__ import annotations

import os
import time

import httpx

from .base import LLMProvider, LLMResponse, ProviderError


class OpenAICompatProvider(LLMProvider):
    kind = "openai_compat"

    def __init__(self, name: str, base_url: str, timeout_s: float = 120.0, api_key_env: str | None = None) -> None:
        super().__init__(name, base_url, timeout_s)
        self.api_key_env = api_key_env

    def _headers(self) -> dict:
        key = os.environ.get(self.api_key_env or "", "") if self.api_key_env else ""
        return {"Authorization": f"Bearer {key}"} if key else {}

    def list_models(self) -> list[dict]:
        try:
            r = httpx.get(f"{self.base_url}/models", headers=self._headers(), timeout=5)
            r.raise_for_status()
        except Exception as exc:
            raise ProviderError(f"{self.name} injoignable sur {self.base_url} : {exc}") from exc
        return [{"name": m["id"], "owned_by": m.get("owned_by")} for m in r.json().get("data", [])]

    def chat(self, model, messages, json_schema=None, temperature=0.2, max_tokens=800, think=False, timeout_s=None):
        payload = {"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens,
                   "stream": False}
        if json_schema is not None:
            payload["response_format"] = {"type": "json_schema",
                                          "json_schema": {"name": "output", "strict": True, "schema": json_schema}}
        t0 = time.perf_counter()
        try:
            r = httpx.post(f"{self.base_url}/chat/completions", json=payload, headers=self._headers(),
                           timeout=timeout_s or self.timeout_s)
            r.raise_for_status()
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Delai depasse ({timeout_s or self.timeout_s}s) pour {model}") from exc
        except Exception as exc:
            raise ProviderError(f"Erreur {self.name} ({model}) : {exc}") from exc
        data = r.json()
        usage = data.get("usage", {}) or {}
        msg = data["choices"][0]["message"]
        return LLMResponse(text=msg.get("content") or "", model=model, provider=self.name,
                           tokens_in=int(usage.get("prompt_tokens", 0) or 0),
                           tokens_out=int(usage.get("completion_tokens", 0) or 0),
                           latency_ms=(time.perf_counter() - t0) * 1000)
