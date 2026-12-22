"""Connecteur Yahoo Finance (yfinance) avec cache Parquet local. Donnees REELLES, necessite Internet.

Yahoo est une source gratuite non officielle : couverture et exactitude non garanties, univers actuel
seulement (pas de titres radies) -> risque de biais du survivant, signale dans les rapports.
Exemples de symboles : actions 'AAPL', ETF 'SPY', indices '^GSPC', FX 'EURUSD=X', crypto 'BTC-USD', taux '^TNX'.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from ...core.logs import get_logger
from ...core.settings import get_settings
from .base import DataConnector, normalise, read_cache, write_cache

log = get_logger("data.yahoo")


class YahooConnector(DataConnector):
    name = "yahoo"
    requires_network = True

    def __init__(self, cache_dir: Path | None = None) -> None:
        self.cache_dir = cache_dir or get_settings().data_dir / "data_cache" / "yahoo"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_file(self, sym: str, start: str, end: str) -> Path:
        safe = sym.replace("^", "IDX_").replace("=", "_").replace("/", "_")
        # v2 : dates de seance (la v1 gardait l'heure locale de la bourse convertie en UTC).
        return self.cache_dir / f"{safe}_{start}_{end}_v2.parquet"

    def fetch_ohlcv(self, symbols: list[str], start: str, end: str) -> dict[str, pd.DataFrame]:
        out: dict[str, pd.DataFrame] = {}
        for sym in symbols:
            f = self._cache_file(sym, start, end)
            cached, fresh = read_cache(f, end)
            if cached is not None and fresh:
                out[sym] = cached
                continue
            try:
                df = self._download(sym, start, end)
            except Exception as exc:
                if cached is None:
                    raise
                log.warning("yahoo %s : cache incomplet du %s conserve (%s)", sym, cached.index.max().date(), exc)
                out[sym] = cached
                continue
            write_cache(df, f)
            log.info("yahoo %s : %d lignes mises en cache", sym, len(df))
            out[sym] = df
        return out

    @staticmethod
    def _download(sym: str, start: str, end: str) -> pd.DataFrame:
        if not get_settings().allow_network:
            raise ConnectionError("Acces reseau desactive (AQRS_ALLOW_NETWORK=false)")
        import yfinance as yf

        raw = yf.Ticker(sym).history(start=start, end=end, auto_adjust=False, actions=True)
        if raw is None or raw.empty:
            raise ValueError(f"Yahoo n'a renvoye aucune donnee pour {sym}")
        if "Adj Close" not in raw:
            # Les cours Yahoo sont deja corriges des splits : les recalculer les corrigerait deux fois.
            raise ValueError(f"Yahoo n'a pas renvoye de cours ajuste pour {sym}")
        # Minuit a Paris converti en UTC tombe la veille : on garde la date de seance, commune a toutes les bourses.
        raw.index = pd.DatetimeIndex(raw.index).tz_localize(None).normalize()
        raw.index.name = "Date"
        return normalise(raw.reset_index(), "YAHOO")
