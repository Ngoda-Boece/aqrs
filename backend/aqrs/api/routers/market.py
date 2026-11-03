"""Donnees de marche, qualite, macro, fondamental, technique."""
from __future__ import annotations

import numpy as np
from fastapi import APIRouter, HTTPException, Query

from ...agents.analysts import FundamentalAgent, MacroAgent, TechnicalAgent
from ...data.connectors import cached_market, get_connector
from ...data.validation import validate_ohlcv
from ...quant import indicators as ind
from ...quant.regimes import hmm_regimes
from ..serialize import clean, records, series

router = APIRouter(prefix="/api", tags=["market"])
SEED = 42


def _market():
    return cached_market(SEED)


@router.get("/data/sources")
def sources():
    return {"sources": [
        {"id": "synthetic", "label": "Synthetique (graine 42)", "real": False, "network": False,
         "note": "Donnees simulees aux proprietes connues ; ne representent aucun marche reel."},
        {"id": "yahoo", "label": "Yahoo Finance (yfinance)", "real": True, "network": True,
         "note": "Source gratuite non officielle ; pas de titres radies (biais du survivant)."},
        {"id": "fred", "label": "FRED (macro)", "real": True, "network": True,
         "note": "Series revisees : decalage de publication applique pour limiter le look-ahead."},
        {"id": "csv", "label": "Fichiers CSV", "real": None, "network": False, "note": "Donnees importees par l'utilisateur."}]}


@router.get("/data/instruments")
def instruments():
    m = _market()
    out = []
    for spec in m.instruments:
        df = m.prices[spec.symbol]
        out.append({"symbol": spec.symbol, "name": spec.name, "asset_class": spec.asset_class, "sector": spec.sector,
                    "source": "SYNTHETIC", "rows": len(df), "start": str(df.index.min().date()), "end": str(df.index.max().date()),
                    "delisted_at": spec.meta.get("delisted_at"), "calendar": spec.calendar})
    return {"instruments": out, "synthetic": True}


@router.get("/data/ohlcv/{symbol}")
def ohlcv(symbol: str, source: str = "synthetic", start: str = "2015-01-01", end: str = "2024-12-31",
          indicators: bool = True):
    try:
        conn = get_connector(source, **({"seed": SEED} if source == "synthetic" else {}))
        df = conn.fetch_ohlcv([symbol], start, end)[symbol]
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, f"Source {source} indisponible : {exc}") from exc
    bars = [{"time": ts.strftime("%Y-%m-%d"), "open": round(r.open, 4), "high": round(r.high, 4), "low": round(r.low, 4),
             "close": round(r.close, 4), "adj_close": round(r.adj_close, 4), "volume": float(r.volume)}
            for ts, r in df.iterrows()]
    out = {"symbol": symbol, "source": str(df["source"].iloc[0]), "bars": bars, "synthetic": source == "synthetic"}
    if indicators and len(df) > 210:
        c = df["adj_close"]
        out["indicators"] = {"sma_50": series(ind.sma(c, 50).dropna(), 4), "sma_200": series(ind.sma(c, 200).dropna(), 4),
                             "rsi_14": series(ind.rsi(c).dropna(), 2), "bb": records(ind.bollinger(c).dropna().round(4)),
                             "macd": records(ind.macd(c).dropna().round(5))}
        out["state"] = ind.describe_state(df)
    return clean(out)


@router.get("/data/quality")
def quality():
    m = _market()
    return {"reports": [validate_ohlcv(df, s, m.spec(s).calendar).model_dump() for s, df in m.prices.items()]}


@router.get("/market/overview")
def overview(window: int = Query(252, ge=21, le=2000)):
    m = _market()
    rows = []
    for spec in m.instruments:
        c = m.prices[spec.symbol]["adj_close"]
        ppy = 365 if spec.calendar == "D" else 252
        r = c.pct_change() if spec.asset_class != "rate" else c.diff() / 100
        rows.append({"symbol": spec.symbol, "name": spec.name, "asset_class": spec.asset_class, "last": float(c.iloc[-1]),
                     "date": str(c.index[-1].date()),
                     "chg_1d": float(r.iloc[-1]), "chg_1m": float(c.iloc[-1] / c.iloc[-22] - 1) if spec.asset_class != "rate" else float(c.iloc[-1] - c.iloc[-22]),
                     "chg_1y": float(c.iloc[-1] / c.iloc[-ppy] - 1) if spec.asset_class != "rate" and len(c) > ppy else None,
                     "vol_1y": float(r.tail(ppy).std() * np.sqrt(ppy)), "sparkline": [round(float(x), 4) for x in c.tail(120).iloc[::3]],
                     "delisted": bool(spec.meta.get("delisted_at"))})
    P = m.close_panel().pct_change().tail(window)
    corr = P.corr().round(3)
    idx = np.log(m.prices["SYN_IDX"]["adj_close"]).diff().dropna()
    reg = hmm_regimes(idx)
    return clean({"assets": rows, "correlation": {"labels": list(corr.columns), "matrix": corr.to_numpy().tolist()},
                  "regime": {"current": int(reg["labels"].iloc[-1]), "states": reg["states"],
                             "series": series(reg["labels"].astype(float).tail(750), 0), "method": reg["method"]},
                  "as_of": str(m.prices["SYN_IDX"].index[-1].date()), "synthetic": True})


@router.get("/macro")
def macro_view(source: str = "synthetic", use_llm: bool = False):
    try:
        res = MacroAgent().analyse(source=source, seed=SEED, use_llm=use_llm)
    except Exception as exc:
        raise HTTPException(502, f"Analyse macro impossible ({source}) : {exc}") from exc
    regs = res["regimes"]
    return clean({"source": source, "current_regime": res["current_regime"], "regime_counts": res["regime_counts"],
                  "summary": res["summary"], "view": res["view"], "view_model": res["view_model"],
                  "series": {c: series(res["series"][c].dropna(), 3) for c in res["series"].columns},
                  "regimes": [{"ts": str(i.date()), "regime": r} for i, r in regs["regime"].items()],
                  "synthetic": source == "synthetic"})


@router.get("/fundamental")
def fundamental():
    res = FundamentalAgent().analyse(seed=SEED)
    t = res["table"].round(4)
    return clean({"table": records(t), "note": res["note"],
                  "details": {s: {"ratios": records(d["ratios"].round(4)), "dcf": {k: v for k, v in d["dcf"].items() if k != "flows"}}
                              for s, d in res["details"].items()}})


@router.get("/technical/{symbol}")
def technical(symbol: str):
    m = _market()
    if symbol not in m.prices:
        raise HTTPException(404, "symbole inconnu")
    st = TechnicalAgent().analyse({symbol: m.prices[symbol]})
    return clean(st)
