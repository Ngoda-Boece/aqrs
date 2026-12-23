"""Connecteur CSV : un fichier par symbole (colonnes date/ts, open, high, low, close, [adj_close], volume)."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from .base import DataConnector, normalise


class CSVConnector(DataConnector):
    name = "csv"

    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)

    def list_symbols(self) -> list[str]:
        return sorted(p.stem for p in self.directory.glob("*.csv"))

    def fetch_ohlcv(self, symbols: list[str], start: str, end: str) -> dict[str, pd.DataFrame]:
        out = {}
        for sym in symbols:
            # Trie : un fichier du plus recent au plus ancien donnerait une periode vide ou une erreur.
            df = normalise(pd.read_csv(self.directory / f"{sym}.csv"), "CSV").sort_index()
            out[sym] = df.loc[pd.Timestamp(start, tz="UTC"): pd.Timestamp(end, tz="UTC")]
        return out
