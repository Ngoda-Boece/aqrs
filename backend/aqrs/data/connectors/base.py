"""Interface commune des fournisseurs de donnees (interchangeables)."""
from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

STANDARD_COLUMNS = ["open", "high", "low", "close", "adj_close", "volume", "dividend", "split", "source"]


class DataConnector(ABC):
    name: str = "base"
    requires_network: bool = False

    @abstractmethod
    def fetch_ohlcv(self, symbols: list[str], start: str, end: str) -> dict[str, pd.DataFrame]:
        """Retourne {symbole: DataFrame aux colonnes STANDARD_COLUMNS, index DatetimeIndex UTC nomme 'ts'}."""

    def fetch_macro(self, series: list[str], start: str, end: str) -> pd.DataFrame:  # pragma: no cover - optionnel
        raise NotImplementedError(f"{self.name} ne fournit pas de series macro")

    def list_symbols(self) -> list[str]:
        return []


def normalise(df: pd.DataFrame, source: str) -> pd.DataFrame:
    """Met un DataFrame quelconque au format standard (noms de colonnes, UTC, colonnes manquantes)."""
    out = df.copy()
    out.columns = [str(c).lower().replace(" ", "_") for c in out.columns]
    out = out.rename(columns={"adjclose": "adj_close", "adj._close": "adj_close", "dividends": "dividend",
                              "stock_splits": "split", "date": "ts", "datetime": "ts"})
    if "ts" in out.columns:
        out = out.set_index("ts")
    out.index = pd.to_datetime(out.index, utc=True)
    out.index.name = "ts"
    if "adj_close" not in out:
        out["adj_close"] = out["close"]
    if "dividend" not in out:
        out["dividend"] = 0.0
    if "split" not in out:
        out["split"] = 1.0
    out["split"] = out["split"].replace(0.0, 1.0).fillna(1.0)
    if "volume" not in out:
        out["volume"] = 0.0
    out["source"] = source
    return out[STANDARD_COLUMNS].astype({c: float for c in STANDARD_COLUMNS if c != "source"})
