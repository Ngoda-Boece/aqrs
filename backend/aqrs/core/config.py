"""Chargement des fichiers YAML de config/ avec substitution ${VAR:-defaut}."""
from __future__ import annotations

import os
import re
from functools import lru_cache
from typing import Any

import yaml

from .settings import CONFIG_DIR

_VAR = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")


def _expand(value: Any) -> Any:
    if isinstance(value, str):
        return _VAR.sub(lambda m: os.environ.get(m.group(1), m.group(2) or ""), value)
    if isinstance(value, dict):
        return {k: _expand(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_expand(v) for v in value]
    return value


@lru_cache
def load_yaml(name: str) -> dict[str, Any]:
    with open(CONFIG_DIR / name, encoding="utf-8") as fh:
        return _expand(yaml.safe_load(fh) or {})


def reload_all() -> None:
    load_yaml.cache_clear()
