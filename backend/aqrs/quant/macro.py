"""Analyse macroeconomique deterministe : tendances, regimes de cycle, correlations avec les marches."""
from __future__ import annotations

import numpy as np
import pandas as pd


def macro_regime(macro: pd.DataFrame, growth_col: str, inflation_col: str, window: int = 6) -> pd.DataFrame:
    """Quadrants croissance/inflation (classification type 'Investment Clock').

    Croissance et inflation sont comparees a leur moyenne mobile `window` mois :
      croissance en hausse + inflation en baisse  -> 'reprise'
      croissance en hausse + inflation en hausse  -> 'surchauffe'
      croissance en baisse + inflation en hausse  -> 'stagflation'
      croissance en baisse + inflation en baisse  -> 'ralentissement'
    """
    g = macro[growth_col] - macro[growth_col].rolling(window).mean()
    i = macro[inflation_col] - macro[inflation_col].rolling(window).mean()
    lab = np.select([(g > 0) & (i <= 0), (g > 0) & (i > 0), (g <= 0) & (i > 0), (g <= 0) & (i <= 0)],
                    ["reprise", "surchauffe", "stagflation", "ralentissement"], default="indetermine")
    out = pd.DataFrame({"growth_dev": g, "inflation_dev": i, "regime": lab}, index=macro.index)
    out.loc[g.isna() | i.isna(), "regime"] = "indetermine"
    return out


def leading_indicator_score(macro: pd.DataFrame, cols: dict[str, int]) -> pd.Series:
    """Score composite d'indicateurs avances (z-scores signes, moyenne). cols = {colonne: signe (+1/-1)}."""
    z = []
    for c, sign in cols.items():
        s = macro[c]
        z.append(sign * (s - s.rolling(36, min_periods=12).mean()) / s.rolling(36, min_periods=12).std())
    return pd.concat(z, axis=1).mean(axis=1).rename("leading_score")


def macro_market_correlations(macro: pd.DataFrame, monthly_returns: pd.DataFrame, lag: int = 1) -> pd.DataFrame:
    """Correlation entre variations macro (connues en t) et rendements de marche du mois t+lag."""
    dm = macro.diff()
    fwd = monthly_returns.shift(-lag)
    idx = dm.index.intersection(fwd.index)
    return pd.DataFrame({m: fwd.loc[idx].corrwith(dm.loc[idx, m]) for m in macro.columns})


def macro_summary(macro: pd.DataFrame) -> dict:
    last = macro.dropna(how="all").iloc[-1]
    chg = macro.diff(12).dropna(how="all").iloc[-1]
    return {c: {"last": float(last[c]), "chg_12m": float(chg[c])} for c in macro.columns if pd.notna(last[c])}
