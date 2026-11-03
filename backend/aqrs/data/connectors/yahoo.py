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
from .base import DataConnector, normalise

log = get_logger("data.yahoo")


class YahooConnector(DataConnector):
    name = "yahoo"
    requires_network = True

    def __init__(self, cache_dir: Path | None = None) -> None:
        self.cache_dir = cache_dir or get_settings().data_dir / "data_cache" / "yahoo"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_file(self, sym: str, start: str, end: str) -> Path:
        safe = sym.replace("^", "IDX_").replace("=", "_").replace("/", "_")
        return self.cache_dir / f"{safe}_{start}_{end}.parquet"

    def fetch_ohlcv(self, symbols: list[str], start: str, end: str) -> dict[str, pd.DataFrame]:
        out: dict[str, pd.DataFrame] = {}
        for sym in symbols:
            f = self._cache_file(sym, start, end)
            if f.exists():
                out[sym] = pd.read_parquet(f)
                continue
            if not get_settings().allow_network:
                raise ConnectionError("Acces reseau desactive (AQRS_ALLOW_NETWORK=false)")
            import yfinance as yf

            raw = yf.Ticker(sym).history(start=start, end=end, auto_adjust=False, actions=True)
            if raw is None or raw.empty:
                raise ValueError(f"Yahoo n'a renvoye aucune donnee pour {sym}")
            df = normalise(raw.reset_index(), "YAHOO")
            df.to_parquet(f)
            log.info("yahoo %s : %d lignes mises en cache", sym, len(df))
            out[sym] = df
        return out
