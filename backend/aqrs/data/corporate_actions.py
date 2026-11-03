"""Ajustement des prix pour dividendes et splits (methode retroactive type CRSP / Yahoo).

Pour chaque evenement au jour t, tous les prix ANTERIEURS a t sont multiplies par un facteur :
    dividende D :  f = 1 - D / Close(t-1)
    split k:1   :  f = 1 / k
Le prix ajuste du dernier jour est egal au prix brut. Les rendements calcules sur adj_close
sont donc des rendements totaux (dividendes reinvestis) et ne presentent pas de faux sauts lors des splits.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def adjustment_factors(df: pd.DataFrame) -> pd.Series:
    close = df["close"].to_numpy(dtype=float)
    div = df.get("dividend", pd.Series(0.0, index=df.index)).fillna(0.0).to_numpy(dtype=float)
    split = df.get("split", pd.Series(1.0, index=df.index)).fillna(1.0).replace(0, 1.0).to_numpy(dtype=float)
    n = len(close)
    event = np.ones(n)
    prev_close = np.concatenate([[np.nan], close[:-1]])
    with np.errstate(divide="ignore", invalid="ignore"):
        div_f = np.where((div > 0) & (prev_close > 0), 1.0 - div / prev_close, 1.0)
    event = div_f / split
    # Facteur cumule applique aux jours < t : produit des facteurs des evenements posterieurs.
    cum = np.ones(n)
    running = 1.0
    for t in range(n - 1, -1, -1):
        cum[t] = running
        running *= event[t]
    return pd.Series(cum, index=df.index, name="adj_factor")


def adjust_prices(df: pd.DataFrame) -> pd.Series:
    return (df["close"] * adjustment_factors(df)).rename("adj_close")


def detect_unrecorded_splits(df: pd.DataFrame, threshold: float = 0.45) -> list[dict]:
    """Repere des sauts de prix ressemblant a un split non declare (ex. -75 % en un jour avec volume x4)."""
    r = df["close"].pct_change()
    out = []
    candidates = r[(r < -threshold) | (r > 1.0)]
    for ts, val in candidates.items():
        ratio = 1.0 / (1.0 + val)
        nearest = min([2, 3, 4, 5, 10, 20, 0.5, 1 / 3, 0.25], key=lambda k: abs(k - ratio))
        declared = float(df.loc[ts, "split"]) if "split" in df else 1.0
        if abs(nearest - ratio) / nearest < 0.08 and declared == 1.0:
            out.append({"ts": str(ts), "return": float(val), "implied_ratio": float(ratio), "nearest": nearest})
    return out
