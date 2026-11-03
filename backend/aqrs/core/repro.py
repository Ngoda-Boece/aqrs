"""Outils de reproductibilite : graines, empreintes de donnees, version du code."""
from __future__ import annotations

import hashlib
import json
import random
import subprocess
from typing import Any

import numpy as np
import pandas as pd

from .settings import PROJECT_ROOT


def set_seed(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    try:
        import torch

        torch.manual_seed(seed)
    except Exception:
        pass


def hash_frame(df: pd.DataFrame | pd.Series) -> str:
    """Empreinte SHA-256 stable d'un DataFrame (valeurs arrondies a 10 decimales + index + colonnes)."""
    obj = df.to_frame() if isinstance(df, pd.Series) else df
    h = hashlib.sha256()
    h.update("|".join(map(str, obj.columns)).encode())
    h.update("|".join(map(str, obj.index)).encode())
    vals = obj.select_dtypes(include=[np.number]).to_numpy(dtype=float).round(10)
    h.update(np.ascontiguousarray(np.nan_to_num(vals, nan=-9.87654321e300)).tobytes())
    return h.hexdigest()


def hash_obj(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def code_version() -> str:
    try:
        sha = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=5
        ).stdout.strip()
        dirty = subprocess.run(
            ["git", "status", "--porcelain"], cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=5
        ).stdout.strip()
        return (sha or "nogit") + ("-dirty" if dirty else "")
    except Exception:
        return "unknown"
