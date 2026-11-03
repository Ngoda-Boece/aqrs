"""Feature engineering causal pour la prediction de rendements.

Regle d'or : la feature en t n'utilise que des informations disponibles a la cloture de t.
La cible (label) est le rendement FUTUR de t+1 a t+h : elle chevauche les h barres suivantes,
d'ou la purge et l'embargo dans la validation (voir validation.py).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..quant import indicators as ind


def make_features(df: pd.DataFrame, market: pd.Series | None = None) -> pd.DataFrame:
    c = df["adj_close"] if "adj_close" in df else df["close"]
    r = np.log(c).diff()
    f = pd.DataFrame(index=df.index)
    for k in (1, 2, 5, 10, 21):
        f[f"ret_{k}"] = np.log(c).diff(k)
    f["vol_10"] = r.rolling(10).std()
    f["vol_63"] = r.rolling(63).std()
    f["vol_ratio"] = f["vol_10"] / f["vol_63"]
    f["rsi_14"] = ind.rsi(c, 14) / 100
    m = ind.macd(c)
    f["macd_hist_norm"] = m["hist"] / c
    f["bb_pct_b"] = ind.bollinger(c)["pct_b"]
    f["dist_sma50"] = c / ind.sma(c, 50) - 1
    f["dist_sma200"] = c / ind.sma(c, 200) - 1
    f["mom_12_1"] = ind.momentum(c, 252, 21)
    f["atr_pct"] = ind.atr(df, 14) / df["close"]
    if df["volume"].abs().sum() > 0:
        f["volume_z"] = ind.volume_zscore(df)
    f["skew_63"] = r.rolling(63).skew()
    if market is not None:
        mr = np.log(market).diff().reindex(df.index)
        f["mkt_ret_5"] = mr.rolling(5).sum()
        f["mkt_vol_21"] = mr.rolling(21).std()
        f["beta_63"] = r.rolling(63).cov(mr) / mr.rolling(63).var()
    return f.replace([np.inf, -np.inf], np.nan)


def make_target(df: pd.DataFrame, horizon: int = 5, kind: str = "direction", lag: int = 1) -> pd.Series:
    """Rendement de t+lag a t+lag+horizon (aligne sur l'execution du backtest : decision en t, execution en t+lag)."""
    c = df["adj_close"] if "adj_close" in df else df["close"]
    fwd = np.log(c.shift(-(lag + horizon)) / c.shift(-lag))
    if kind == "direction":
        return (fwd > 0).astype(float).where(fwd.notna()).rename("target")
    return fwd.rename("target")


def dataset(df: pd.DataFrame, horizon: int = 5, market: pd.Series | None = None, kind: str = "direction"):
    X = make_features(df, market)
    y = make_target(df, horizon, kind)
    data = pd.concat([X, y], axis=1).dropna()
    return data[X.columns], data["target"], y  # y_full conserve les NaN de fin (labels inconnus)
