"""Fournisseur Ollama (API native /api/chat).

Points d'attention constates sur ce PC (Ollama 0.40, Qwen 3.5) :
  * il faut couper la reflexion (`think: false`), sinon Qwen peut reflechir plusieurs minutes sans repondre ;
  * `format` accepte un schema JSON -> sortie structuree contrainte ;
  * `keep_alive` court pour liberer la RAM entre deux usages (un seul modele charge a la fois).
"""
from __future__ import annotations

import time

import httpx

from .base import LLMProvider, LLMResponse, ProviderError


class OllamaProvider(LLMProvider):
    kind = "ollama"

    def list_models(self) -> list[dict]:
        try:
            r = httpx.get(f"{self.base_url}/api/tags", timeout=5)
            r.raise_for_status()
        except Exception as exc:
            raise ProviderError(f"Ollama injoignable sur {self.base_url} : {exc}") from exc
        return [{"name": m["name"], "size_gb": round(m.get("size", 0) / 1e9, 2),
                 "parameter_size": m.get("details", {}).get("parameter_size"),
                 "quantization": m.get("details", {}).get("quantization_level"),
                 "family": m.get("details", {}).get("family")} for m in r.json().get("models", [])]

    def loaded_models(self) -> list[dict]:
        try:
            r = httpx.get(f"{self.base_url}/api/ps", timeout=5)
            return [{"name": m["name"], "size_vram_gb": round(m.get("size_vram", 0) / 1e9, 2),
                     "expires_at": m.get("expires_at")} for m in r.json().get("models", [])]
        except Exception:
            return []

    def version(self) -> str | None:
        try:
            return httpx.get(f"{self.base_url}/api/version", timeout=5).json().get("version")
        except Exception:
            return None

    def chat(self, model, messages, json_schema=None, temperature=0.2, max_tokens=800, think=False, timeout_s=None):
        payload = {"model": model, "messages": messages, "stream": False, "keep_alive": "5m",
                   "options": {"temperature": temperature, "num_predict": max_tokens, "num_ctx": 8192}}
        if think is not None:
            payload["think"] = think
        if json_schema is not None:
            payload["format"] = json_schema
        t0 = time.perf_counter()
        try:
            r = httpx.post(f"{self.base_url}/api/chat", json=payload, timeout=timeout_s or self.timeout_s)
            r.raise_for_status()
        except httpx.TimeoutException as exc:
            raise ProviderError(f"Delai depasse ({timeout_s or self.timeout_s}s) pour {model}") from exc
        except Exception as exc:
            raise ProviderError(f"Erreur Ollama ({model}) : {exc}") from exc
        data = r.json()
        return LLMResponse(text=data.get("message", {}).get("content", ""), model=model, provider=self.name,
                           tokens_in=int(data.get("prompt_eval_count", 0) or 0),
                           tokens_out=int(data.get("eval_count", 0) or 0),
                           latency_ms=(time.perf_counter() - t0) * 1000,
                           raw={"total_duration_ms": (data.get("total_duration", 0) or 0) / 1e6,
                                "load_duration_ms": (data.get("load_duration", 0) or 0) / 1e6})
