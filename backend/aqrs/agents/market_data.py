"""Agent 2 - Market Data : collecte, nettoyage, controle qualite, stockage."""
from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

from ..core.repro import hash_frame
from ..data.connectors import cached_market, get_connector
from ..data.validation import QualityReport, clean_ohlcv, validate_ohlcv
from .base import Agent


@dataclass
class Dataset:
    source: str
    prices: dict[str, pd.DataFrame]
    quality: dict[str, QualityReport]
    cleaning_actions: dict[str, list[str]]
    asset_info: dict[str, dict] = field(default_factory=dict)
    delisted: list[str] = field(default_factory=list)
    benchmark: str | None = None

    def panel(self, column: str = "adj_close") -> pd.DataFrame:
        P = pd.DataFrame({s: df[column] for s, df in self.prices.items()}).sort_index()
        return P.dropna(how="all")

    @property
    def data_hash(self) -> str:
        return hash_frame(self.panel())

    @property
    def is_synthetic(self) -> bool:
        return self.source == "synthetic"


def guess_asset_class(symbol: str) -> str:
    """Classe d'actif d'un symbole Yahoo ou CSV. Une crypto prise pour une action sous-estime les stress tests."""
    s = symbol.upper()
    if s.endswith(("-USD", "-EUR", "-USDT")):
        return "crypto"
    if s.endswith("=X"):
        return "fx"
    return "index" if s.startswith("^") else "equity"


class MarketDataAgent(Agent):
    name = "market_data"

    def load(self, symbols: list[str], start: str, end: str, source: str = "synthetic", seed: int = 42,
             store: bool = False) -> Dataset:
        conn = get_connector(source, **({"seed": seed} if source == "synthetic" else {}))
        raw = self.tool("data.fetch", conn.fetch_ohlcv, symbols, start, end)
        prices, quality, actions = {}, {}, {}
        info, delisted = {}, []
        market = cached_market(seed) if source == "synthetic" else None
        for sym, df in raw.items():
            cleaned, acts = clean_ohlcv(df)
            cal = market.spec(sym).calendar if market else ("D" if guess_asset_class(sym) == "crypto" else "B")
            q = self.tool("data.validate", validate_ohlcv, cleaned, sym, cal)
            prices[sym], quality[sym], actions[sym] = cleaned, q, acts
            if market:
                spec = market.spec(sym)
                info[sym] = {"asset_class": spec.asset_class, "sector": spec.sector, "name": spec.name}
                if spec.meta.get("delisted_at"):
                    delisted.append(sym)
            else:
                info[sym] = {"asset_class": guess_asset_class(sym), "sector": "none", "name": sym}
            if store:
                from ..data.repository import store_ohlcv, upsert_instrument

                self.tool("data.store", store_ohlcv, sym, cleaned)
                upsert_instrument(sym, info[sym]["name"], info[sym]["asset_class"], cleaned["source"].iloc[0],
                                  delisted_at=market.spec(sym).meta.get("delisted_at") if market else None)
        # Titres radies connus de la source sur la periode, meme s'ils n'ont pas ete demandes :
        # sert au controle du biais du survivant.
        if market:
            delisted_known = [s.symbol for s in market.instruments if s.meta.get("delisted_at")]
        else:
            delisted_known = delisted
        return Dataset(source=source, prices=prices, quality=quality, cleaning_actions=actions, asset_info=info,
                       delisted=delisted_known)
