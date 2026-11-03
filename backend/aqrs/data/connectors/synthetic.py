"""Connecteur vers le generateur synthetique (aucun reseau, donnees etiquetees SYNTHETIC)."""
from __future__ import annotations

from functools import lru_cache

import pandas as pd

from ..synthetic import SyntheticMarket, generate_market
from .base import DataConnector


@lru_cache(maxsize=4)
def cached_market(seed: int = 42, start: str = "2015-01-01", end: str = "2024-12-31") -> SyntheticMarket:
    return generate_market(seed=seed, start=start, end=end)


class SyntheticConnector(DataConnector):
    name = "synthetic"

    def __init__(self, seed: int = 42) -> None:
        self.seed = seed

    @property
    def market(self) -> SyntheticMarket:
        return cached_market(self.seed)

    def list_symbols(self) -> list[str]:
        return self.market.symbols

    def fetch_ohlcv(self, symbols: list[str], start: str, end: str) -> dict[str, pd.DataFrame]:
        out = {}
        s, e = pd.Timestamp(start, tz="UTC"), pd.Timestamp(end, tz="UTC")
        for sym in symbols:
            if sym not in self.market.prices:
                raise KeyError(f"Symbole synthetique inconnu : {sym}")
            df = self.market.prices[sym]
            out[sym] = df.loc[(df.index >= s) & (df.index <= e)].copy()
        return out

    def fetch_macro(self, series: list[str], start: str, end: str) -> pd.DataFrame:
        m = self.market.macro
        return m.loc[pd.Timestamp(start, tz="UTC"): pd.Timestamp(end, tz="UTC"), series]
