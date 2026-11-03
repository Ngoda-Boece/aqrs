"""Connecteur FRED (Federal Reserve Bank of St. Louis) : series macro REELLES, export CSV public sans cle.

Series utiles : CPIAUCSL (indice des prix), FEDFUNDS (taux directeur US), GDP, UNRATE (chomage),
DGS10 (taux 10 ans), T10Y2Y (pente de la courbe), INDPRO (production industrielle).
Attention : les valeurs FRED sont les valeurs revisees, pas celles connues a la date de publication
(vintage) -> un backtest macro naif contient un biais d'anticipation. Voir la documentation.
"""
from __future__ import annotations

import io
from pathlib import Path

import httpx
import pandas as pd

from ...core.settings import get_settings
from .base import DataConnector

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
# Delais de publication typiques (jours) utilises pour decaler les series et eviter le look-ahead.
PUBLICATION_LAG_DAYS = {"CPIAUCSL": 14, "UNRATE": 7, "GDP": 30, "FEDFUNDS": 1, "DGS10": 1, "T10Y2Y": 1, "INDPRO": 16}


class FredConnector(DataConnector):
    name = "fred"
    requires_network = True

    def __init__(self, cache_dir: Path | None = None) -> None:
        self.cache_dir = cache_dir or get_settings().data_dir / "data_cache" / "fred"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def fetch_ohlcv(self, symbols: list[str], start: str, end: str) -> dict[str, pd.DataFrame]:
        raise NotImplementedError("FRED fournit des series macro, utiliser fetch_macro")

    def fetch_macro(self, series: list[str], start: str, end: str) -> pd.DataFrame:
        frames = []
        for sid in series:
            f = self.cache_dir / f"{sid}.parquet"
            if f.exists():
                s = pd.read_parquet(f)[sid]
            else:
                if not get_settings().allow_network:
                    raise ConnectionError("Acces reseau desactive (AQRS_ALLOW_NETWORK=false)")
                resp = httpx.get(FRED_CSV.format(sid=sid), timeout=30, follow_redirects=True)
                resp.raise_for_status()
                raw = pd.read_csv(io.StringIO(resp.text))
                raw.columns = ["ts", sid]
                raw["ts"] = pd.to_datetime(raw["ts"], utc=True)
                raw[sid] = pd.to_numeric(raw[sid], errors="coerce")
                s = raw.set_index("ts")[sid]
                s.to_frame().to_parquet(f)
            frames.append(s)
        df = pd.concat(frames, axis=1)
        return df.loc[pd.Timestamp(start, tz="UTC"): pd.Timestamp(end, tz="UTC")]

    @staticmethod
    def point_in_time(df: pd.DataFrame) -> pd.DataFrame:
        """Decale chaque serie de son delai de publication : la valeur n'est utilisable qu'apres sa parution."""
        shifted = {}
        for c in df.columns:
            s = df[c].dropna()
            shifted[c] = s.set_axis(s.index + pd.Timedelta(days=PUBLICATION_LAG_DAYS.get(c, 30)))
        return pd.DataFrame(shifted).sort_index()
