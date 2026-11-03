"""Univers point-in-time : quels titres etaient reellement investissables a une date donnee.

Utiliser l'univers d'aujourd'hui pour un backtest passe introduit le biais du survivant
(on oublie les titres radies, souvent apres une forte baisse).
"""
from __future__ import annotations

import pandas as pd


def tradable_mask(prices: pd.DataFrame) -> pd.DataFrame:
    """True la ou le titre cote (prix observe). Un titre radie devient False apres sa derniere cotation."""
    return prices.notna()


def survivorship_free_panel(prices: dict[str, pd.DataFrame], column: str = "adj_close") -> pd.DataFrame:
    """Panel aligne SANS remplir les titres radies : ils restent NaN apres radiation (pas de prix invente)."""
    return pd.DataFrame({s: df[column] for s, df in prices.items()})


def survivors_only(prices: dict[str, pd.DataFrame], end: str) -> list[str]:
    """Liste BIAISEE (a eviter) : uniquement les titres encore cotes a la date de fin. Sert aux tests de biais."""
    t = pd.Timestamp(end, tz="UTC") - pd.Timedelta(days=7)
    return [s for s, df in prices.items() if len(df) and df.index.max() >= t]
