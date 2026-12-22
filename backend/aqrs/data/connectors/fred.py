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

from ...core.logs import get_logger
from ...core.settings import get_settings
from .base import DataConnector, read_cache, write_cache

log = get_logger("data.fred")

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
# Delais de publication typiques (jours) APRES LA FIN de la periode mesuree, pour eviter le look-ahead.
# FRED date une observation du PREMIER jour de sa periode : l'inflation de janvier est datee du 1er janvier
# mais parait mi-fevrier.
PUBLICATION_LAG_DAYS = {"CPIAUCSL": 14, "UNRATE": 7, "GDP": 30, "FEDFUNDS": 1, "DGS10": 1, "T10Y2Y": 1, "INDPRO": 16}
PERIOD_MONTHS = {"CPIAUCSL": 1, "UNRATE": 1, "GDP": 3, "FEDFUNDS": 1, "DGS10": 0, "T10Y2Y": 0, "INDPRO": 1}


def _period_months(series_id: str, index: pd.DatetimeIndex) -> int:
    """Duree mesuree par une observation, deduite de l'ecart entre dates pour une serie non repertoriee."""
    if series_id in PERIOD_MONTHS:
        return PERIOD_MONTHS[series_id]
    if len(index) < 2:
        return 12  # inconnu : hypothese prudente
    days = index.to_series().diff().dt.days.median()
    return 0 if days < 25 else round(days / 30.4)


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
            cached, fresh = read_cache(f, end)
            if cached is None or not fresh:
                try:
                    data = self._download(sid)
                    write_cache(data, f)
                    cached = data
                except Exception as exc:
                    if cached is None:
                        raise
                    log.warning("fred %s : cache incomplet du %s conserve (%s)", sid, cached.index.max().date(), exc)
            frames.append(cached[sid])
        df = pd.concat(frames, axis=1)
        return df.loc[pd.Timestamp(start, tz="UTC"): pd.Timestamp(end, tz="UTC")]

    @staticmethod
    def _download(sid: str) -> pd.DataFrame:
        if not get_settings().allow_network:
            raise ConnectionError("Acces reseau desactive (AQRS_ALLOW_NETWORK=false)")
        resp = httpx.get(FRED_CSV.format(sid=sid), timeout=30, follow_redirects=True)
        resp.raise_for_status()
        raw = pd.read_csv(io.StringIO(resp.text))
        raw.columns = ["ts", sid]
        raw["ts"] = pd.to_datetime(raw["ts"], utc=True)
        raw[sid] = pd.to_numeric(raw[sid], errors="coerce")
        return raw.set_index("ts")

    @staticmethod
    def point_in_time(df: pd.DataFrame) -> pd.DataFrame:
        """Date chaque valeur de sa parution : fin de la periode mesuree + delai de publication."""
        shifted = {}
        for c in df.columns:
            s = df[c].dropna()
            period_end = s.index + pd.DateOffset(months=_period_months(c, s.index))
            shifted[c] = s.set_axis(period_end + pd.Timedelta(days=PUBLICATION_LAG_DAYS.get(c, 30)))
        return pd.DataFrame(shifted).sort_index()
