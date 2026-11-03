"""Lecture/ecriture des series en base (Timescale en production, SQLite en mode local/tests)."""
from __future__ import annotations

import pandas as pd
from sqlalchemy import delete, insert, select

from ..db.models import OHLCV, Instrument, MacroSeries
from ..db.session import session_scope


def store_ohlcv(symbol: str, df: pd.DataFrame) -> int:
    """Remplace la plage [min, max] du symbole par les lignes fournies (idempotent)."""
    if df.empty:
        return 0
    with session_scope() as s:
        s.execute(delete(OHLCV).where(OHLCV.symbol == symbol, OHLCV.ts >= df.index.min().to_pydatetime(),
                                      OHLCV.ts <= df.index.max().to_pydatetime()))
        cols = ["open", "high", "low", "close", "adj_close", "volume"]
        vals = df[cols].to_numpy(dtype=float)
        src = df["source"].astype(str).to_numpy()
        rows = [{"symbol": symbol, "ts": ts.to_pydatetime(), **dict(zip(cols, map(float, v), strict=True)), "source": sr}
                for ts, v, sr in zip(df.index, vals, src, strict=True)]
        s.execute(insert(OHLCV), rows)
    return len(rows)


def load_ohlcv(symbol: str, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    with session_scope() as s:
        q = select(OHLCV).where(OHLCV.symbol == symbol)
        if start:
            q = q.where(OHLCV.ts >= pd.Timestamp(start, tz="UTC").to_pydatetime())
        if end:
            q = q.where(OHLCV.ts <= pd.Timestamp(end, tz="UTC").to_pydatetime())
        rows = s.execute(q.order_by(OHLCV.ts)).scalars().all()
        data = [{"ts": r.ts, "open": r.open, "high": r.high, "low": r.low, "close": r.close, "adj_close": r.adj_close,
                 "volume": r.volume, "source": r.source} for r in rows]
    df = pd.DataFrame(data)
    if df.empty:
        return df
    df["ts"] = pd.to_datetime(df["ts"], utc=True)
    return df.set_index("ts")


def upsert_instrument(symbol: str, name: str, asset_class: str, source: str, meta: dict | None = None,
                      delisted_at: str | None = None) -> None:
    with session_scope() as s:
        inst = s.get(Instrument, symbol) or Instrument(symbol=symbol)
        inst.name, inst.asset_class, inst.source, inst.meta = name, asset_class, source, meta or {}
        inst.delisted_at = pd.Timestamp(delisted_at, tz="UTC").to_pydatetime() if delisted_at else None
        s.merge(inst)


def list_instruments() -> list[dict]:
    with session_scope() as s:
        return [{"symbol": i.symbol, "name": i.name, "asset_class": i.asset_class, "source": i.source,
                 "delisted_at": i.delisted_at.isoformat() if i.delisted_at else None}
                for i in s.execute(select(Instrument).order_by(Instrument.symbol)).scalars()]


def store_macro(df: pd.DataFrame, source: str) -> int:
    n = 0
    with session_scope() as s:
        for col in df.columns:
            s.execute(delete(MacroSeries).where(MacroSeries.series_id == col))
            ser = df[col].dropna()
            s.execute(insert(MacroSeries), [{"series_id": col, "ts": ts.to_pydatetime(), "value": float(v),
                                                  "source": source} for ts, v in ser.items()])
            n += len(ser)
    return n
