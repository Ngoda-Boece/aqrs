"""Interface commune des fournisseurs de donnees (interchangeables)."""
from __future__ import annotations

import os
from abc import ABC, abstractmethod
from pathlib import Path

import pandas as pd

from ..corporate_actions import adjust_prices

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


def read_cache(path: Path, end: str, now: pd.Timestamp | None = None) -> tuple[pd.DataFrame | None, bool]:
    """(donnees en cache, a jour). Un cache ecrit avant la fin de la periode demandee est incomplet : il n'est
    valable qu'un jour. Un cache ecrit apres la fin ne change plus (reproductibilite)."""
    if not path.exists():
        return None, False
    now = now or pd.Timestamp.now(tz="UTC")
    written = pd.Timestamp(path.stat().st_mtime, unit="s", tz="UTC")
    complete = written > pd.Timestamp(end, tz="UTC") + pd.Timedelta(days=3)
    try:
        return pd.read_parquet(path), complete or now - written < pd.Timedelta(days=1)
    except Exception:  # fichier coupe par un arret brutal : on le retelecharge
        return None, False


def write_cache(df: pd.DataFrame, path: Path) -> None:
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    df.to_parquet(tmp)
    os.replace(tmp, path)


def normalise(df: pd.DataFrame, source: str) -> pd.DataFrame:
    """Met un DataFrame quelconque au format standard (noms de colonnes, UTC, colonnes manquantes).

    Sans colonne adj_close, elle est calculee a partir du cours brut et des dividendes et splits fournis.
    """
    out = df.copy()
    out.columns = [str(c).lower().replace(" ", "_") for c in out.columns]
    out = out.rename(columns={"adjclose": "adj_close", "adj._close": "adj_close", "dividends": "dividend",
                              "stock_splits": "split", "date": "ts", "datetime": "ts"})
    if "ts" in out.columns:
        out = out.set_index("ts")
    out.index = pd.to_datetime(out.index, utc=True)
    out.index.name = "ts"
    if "dividend" not in out:
        out["dividend"] = 0.0
    if "split" not in out:
        out["split"] = 1.0
    out["split"] = out["split"].replace(0.0, 1.0).fillna(1.0)
    if "volume" not in out:
        out["volume"] = 0.0
    if "adj_close" not in out:
        out = out.sort_index()
        out["adj_close"] = adjust_prices(out)
    out["source"] = source
    return out[STANDARD_COLUMNS].astype({c: float for c in STANDARD_COLUMNS if c != "source"})
