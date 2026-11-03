"""Conversion des objets pandas/numpy en JSON propre (NaN -> null, dates ISO)."""
from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel


def clean(obj: Any) -> Any:
    if isinstance(obj, BaseModel):
        return clean(obj.model_dump())
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [clean(v) for v in obj]
    if isinstance(obj, pd.Series):
        return series(obj)
    if isinstance(obj, pd.DataFrame):
        return records(obj)
    if isinstance(obj, (pd.Timestamp,)):
        return obj.isoformat()
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def series(s: pd.Series, decimals: int = 6, every: int = 1) -> list[list]:
    s = s.iloc[::every]
    out = []
    for k, v in s.items():
        key = k.isoformat()[:10] if isinstance(k, pd.Timestamp) else str(k)
        out.append([key, None if v is None or (isinstance(v, float) and not math.isfinite(v)) else round(float(v), decimals)])
    return out


def records(df: pd.DataFrame) -> list[dict]:
    df = df.reset_index() if not isinstance(df.index, pd.RangeIndex) else df
    return clean(df.replace([np.inf, -np.inf], np.nan).astype(object).where(df.notna(), None).to_dict(orient="records"))
