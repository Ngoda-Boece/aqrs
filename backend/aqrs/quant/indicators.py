"""Indicateurs techniques. Toutes les fonctions sont CAUSALES : la valeur en t n'utilise que des donnees <= t.

Les indicateurs decrivent l'etat passe du marche ; ce ne sont pas des predictions garanties.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def sma(x: pd.Series, n: int) -> pd.Series:
    return x.rolling(n, min_periods=n).mean()


def ema(x: pd.Series, n: int) -> pd.Series:
    return x.ewm(span=n, adjust=False, min_periods=n).mean()


def rsi(close: pd.Series, n: int = 14) -> pd.Series:
    """RSI de Wilder : 100 - 100 / (1 + RS), RS = moyenne lissee des hausses / des baisses."""
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    down = (-d.clip(upper=0)).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()
    rs = up / down.replace(0, np.nan)
    out = 100 - 100 / (1 + rs)
    return out.where(down != 0, 100.0).where(up.notna())


def macd(close: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> pd.DataFrame:
    line = ema(close, fast) - ema(close, slow)
    sig = line.ewm(span=signal, adjust=False, min_periods=signal).mean()
    return pd.DataFrame({"macd": line, "signal": sig, "hist": line - sig})


def bollinger(close: pd.Series, n: int = 20, k: float = 2.0) -> pd.DataFrame:
    mid = sma(close, n)
    sd = close.rolling(n, min_periods=n).std(ddof=0)
    up, lo = mid + k * sd, mid - k * sd
    return pd.DataFrame({"mid": mid, "upper": up, "lower": lo, "pct_b": (close - lo) / (up - lo), "width": (up - lo) / mid})


def true_range(df: pd.DataFrame) -> pd.Series:
    prev = df["close"].shift(1)
    return pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1).max(axis=1)


def atr(df: pd.DataFrame, n: int = 14) -> pd.Series:
    return true_range(df).ewm(alpha=1 / n, adjust=False, min_periods=n).mean()


def momentum(close: pd.Series, lookback: int = 252, skip: int = 21) -> pd.Series:
    """Momentum 12-1 classique : rendement de t-lookback a t-skip (on saute le dernier mois, sujet au retournement)."""
    return close.shift(skip) / close.shift(lookback) - 1


def realized_vol(close: pd.Series, n: int = 21, periods: int = 252) -> pd.Series:
    return np.log(close).diff().rolling(n, min_periods=n).std() * np.sqrt(periods)


def obv(df: pd.DataFrame) -> pd.Series:
    return (np.sign(df["close"].diff()).fillna(0) * df["volume"]).cumsum()


def volume_zscore(df: pd.DataFrame, n: int = 20) -> pd.Series:
    v = df["volume"]
    return (v - v.rolling(n).mean()) / v.rolling(n).std()


def rolling_vwap(df: pd.DataFrame, n: int = 20) -> pd.Series:
    typical = (df["high"] + df["low"] + df["close"]) / 3
    return (typical * df["volume"]).rolling(n).sum() / df["volume"].rolling(n).sum()


def compute_all(df: pd.DataFrame) -> pd.DataFrame:
    c = df["adj_close"] if "adj_close" in df else df["close"]
    out = pd.DataFrame(index=df.index)
    out["sma_50"], out["sma_200"] = sma(c, 50), sma(c, 200)
    out["ema_20"] = ema(c, 20)
    out["rsi_14"] = rsi(c, 14)
    out = out.join(macd(c))
    out = out.join(bollinger(c).add_prefix("bb_"))
    out["atr_14"] = atr(df, 14)
    out["mom_12_1"] = momentum(c)
    out["vol_21"] = realized_vol(c)
    out["obv"] = obv(df)
    out["vol_z"] = volume_zscore(df)
    return out


def describe_state(df: pd.DataFrame) -> dict:
    """Resume chiffre du dernier etat technique (utilise par l'agent Technical, sans interpretation predictive)."""
    ind = compute_all(df).iloc[-1]
    c = float((df["adj_close"] if "adj_close" in df else df["close"]).iloc[-1])
    return {
        "close": c,
        "above_sma200": bool(c > ind["sma_200"]) if pd.notna(ind["sma_200"]) else None,
        "rsi_14": float(ind["rsi_14"]),
        "macd_hist": float(ind["hist"]),
        "bb_pct_b": float(ind["bb_pct_b"]),
        "atr_pct": float(ind["atr_14"] / c),
        "mom_12_1": float(ind["mom_12_1"]) if pd.notna(ind["mom_12_1"]) else None,
        "vol_21_ann": float(ind["vol_21"]),
    }
