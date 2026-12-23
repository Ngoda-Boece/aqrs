"""Optimisation de portefeuille, risque, paper trading."""
from __future__ import annotations

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from ...agents.researchers import PortfolioManagerAgent
from ...backtest import metrics as M
from ...core.killswitch import KillSwitchEngaged
from ...data.connectors import cached_market
from ...paper.broker import PaperBroker, account_history, list_accounts
from ...paper.simulation import run_paper_simulation
from ...portfolio import optimizers as O
from ...risk import limits as L
from ...risk import measures as R
from .. import jobs
from ..serialize import clean, records, series

router = APIRouter(prefix="/api", tags=["portfolio"])
PORTFOLIO_UNIVERSE = ["SYN_TECH1", "SYN_BANK1", "SYN_UTIL1", "SYN_ENER1", "SYN_ETF_EQ", "SYN_ETF_BOND", "SYN_ETF_GOLD",
                      "SYN_EURUSD"]


class OptimizeRequest(BaseModel):
    assets: list[str] = Field(default_factory=lambda: list(PORTFOLIO_UNIVERSE))
    lookback_start: str = "2019-01-01"
    lookback_end: str = "2023-12-31"
    max_weight: float = 0.35
    risk_aversion: float = 3.0
    views: list[dict] = Field(default_factory=list)  # [{"long": "SYN_TECH1", "short": "SYN_BANK1", "spread": 0.03}]


def _asset_info(m) -> dict:
    return {s.symbol: {"asset_class": s.asset_class, "sector": s.sector} for s in m.instruments}


@router.post("/portfolio/optimize")
def optimize(req: OptimizeRequest):
    m = cached_market(42)
    rets = m.close_panel(symbols=req.assets).pct_change().loc[req.lookback_start: req.lookback_end].dropna()
    if rets.shape[1] < 2:
        raise HTTPException(422, "Au moins deux actifs sont necessaires")
    out = {}
    pm = PortfolioManagerAgent()
    for meth in ["equal_weight", "min_variance", "max_sharpe", "markowitz", "risk_parity", "hrp"]:
        try:
            r = pm.optimize(rets, meth, max_weight=req.max_weight, risk_aversion=req.risk_aversion)
            out[meth] = {"weights": r["weights"].round(5).to_dict(), "stats": r["stats"]}
        except Exception as exc:
            out[meth] = {"error": str(exc)}
    if req.views:
        cols = list(rets.columns)
        P = np.zeros((len(req.views), len(cols)))
        Q = np.zeros(len(req.views))
        for i, v in enumerate(req.views):
            P[i, cols.index(v["long"])] = 1
            if v.get("short"):
                P[i, cols.index(v["short"])] = -1
            Q[i] = v["spread"]
        bl = O.black_litterman(O.ledoit_wolf_cov(rets), pd.Series(1 / len(cols), cols), P, Q)
        out["black_litterman"] = {"weights": bl["weights"].round(5).to_dict(), "stats": O.portfolio_stats(bl["weights"], rets),
                                  "equilibrium": bl["equilibrium_returns"].round(5).to_dict(),
                                  "posterior": bl["posterior_returns"].round(5).to_dict()}
    # frontiere efficiente (long-only) pour le graphique
    mu, cov = O.mean_returns(rets), O.ledoit_wolf_cov(rets)
    frontier = []
    for ra in np.geomspace(0.3, 60, 25):
        try:
            w = O.markowitz(mu, cov, float(ra), max_weight=1.0)
            frontier.append({"vol": float(np.sqrt(w @ cov @ w)), "ret": float(mu @ w)})
        except Exception:
            pass
    assets_pts = [{"asset": a, "vol": float(np.sqrt(cov.loc[a, a])), "ret": float(mu[a])} for a in rets.columns]
    corr = rets.corr().round(3)
    return clean({"methods": out, "frontier": frontier, "assets": assets_pts,
                  "correlation": {"labels": list(corr.columns), "matrix": corr.to_numpy().tolist()},
                  "window": [req.lookback_start, req.lookback_end], "synthetic": True})


class CompareRequest(BaseModel):
    assets: list[str] = Field(default_factory=lambda: list(PORTFOLIO_UNIVERSE))
    methods: list[str] = Field(default_factory=lambda: ["equal_weight", "min_variance", "max_sharpe", "risk_parity", "hrp"])
    split_date: str = "2021-01-01"
    max_weight: float = 0.35


def _compare_job(req: CompareRequest) -> dict:
    m = cached_market(42)
    panel = m.close_panel(symbols=req.assets)
    res = PortfolioManagerAgent().compare_methods(panel, req.methods, split=req.split_date, max_weight=req.max_weight)
    return clean({k: {"metrics": v["metrics"], "equity": series(v["result"].equity / v["result"].config.initial_capital, 5, 3),
                      "attribution": records(v["attribution"].round(5)), "failed_rebalances": v["failed_rebalances"]}
                  for k, v in res.items()})


@router.post("/portfolio/compare")
def compare(req: CompareRequest):
    return {"job_id": jobs.submit("portfolio", _compare_job, req, label="comparaison d'allocations")}


class RiskRequest(BaseModel):
    weights: dict[str, float]
    start: str = "2021-01-01"
    end: str = "2024-12-31"


@router.post("/risk/evaluate")
def evaluate_risk(req: RiskRequest):
    m = cached_market(42)
    w = pd.Series(req.weights, dtype=float)
    if w.abs().sum() == 0:
        raise HTTPException(422, "Poids nuls")
    rets = m.close_panel(symbols=list(w.index)).pct_change().loc[req.start: req.end].dropna()
    port = (rets[w.index] * w).sum(axis=1)
    bench = m.prices["SYN_IDX"]["adj_close"].pct_change().reindex(port.index)
    rep = R.risk_report(port, bench, w, _asset_info(m))
    rep["monte_carlo_99"] = R.var_monte_carlo(rets, w, 0.99, n_sims=20000)
    rep["rolling_var_99"] = series(R.rolling_var(port, 250, 0.99).dropna(), 5, 2)
    rep["returns"] = series(port, 5, 1)
    rep["drawdown"] = series(M.drawdown(port), 5, 2)
    summary = M.summary(port, bench)
    rep["metrics"] = summary
    decision = L.evaluate(summary, rep, subject="Portefeuille")
    rep["historical"] = R.historical_stress(port, m.regimes.reindex(port.index))
    rep["correlation"] = rets.corr().round(3).to_numpy().tolist()
    rep["labels"] = list(rets.columns)
    return clean({"report": rep, "decision": decision, "limits": L.get_limits(), "synthetic": True})


@router.get("/risk/limits")
def risk_limits():
    return {"limits": L.get_limits(), "scenarios": R.STRESS_SCENARIOS}


# ----------------- paper trading -----------------
BROKERS: dict[str, PaperBroker] = {}


class PaperSimRequest(BaseModel):
    method: str = "risk_parity"
    assets: list[str] = Field(default_factory=lambda: list(PORTFOLIO_UNIVERSE))
    start: str = "2023-01-02"
    initial_cash: float = 1_000_000.0
    name: str = "Compte simule"


def _paper_job(req: PaperSimRequest) -> dict:
    m = cached_market(42)
    panel = m.close_panel(symbols=req.assets)
    res = run_paper_simulation(panel, req.method, req.start, initial_cash=req.initial_cash, name=req.name)
    return clean(res)


@router.post("/paper/simulate")
def paper_simulate(req: PaperSimRequest):
    return {"job_id": jobs.submit("paper", _paper_job, req, label=f"paper {req.method}")}


@router.get("/paper/accounts")
def paper_accounts():
    return {"accounts": list_accounts(), "live_trading": False}


@router.get("/paper/accounts/{acc_id}")
def paper_account(acc_id: str):
    try:
        h = account_history(acc_id)
    except Exception as exc:
        raise HTTPException(404, "compte inconnu") from exc
    eq = pd.Series({pd.Timestamp(e["ts"]): e["equity"] for e in h["equity"]})
    h["pnl"] = (float(eq.iloc[-1]) - h["account"]["initial_cash"]) if len(eq) else 0.0
    if acc_id in BROKERS:
        h["live_state"] = BROKERS[acc_id].equity()
    return clean(h)


class ManualAccount(BaseModel):
    name: str = "Compte manuel"
    initial_cash: float = 100_000.0
    assets: list[str] = Field(default_factory=lambda: list(PORTFOLIO_UNIVERSE))
    start: str = "2024-01-02"


@router.post("/paper/manual")
def paper_manual(req: ManualAccount):
    m = cached_market(42)
    panel = m.close_panel(symbols=req.assets)
    start_i = int(panel.index.searchsorted(pd.Timestamp(req.start, tz="UTC")))
    try:
        b = PaperBroker.open_account(req.name, req.initial_cash, panel, strategy="manuel", start_index=start_i)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    BROKERS[b.account_id] = b
    b.step(0)
    return clean({"account_id": b.account_id, "state": b.equity(), "date": str(b.now.date())})


class OrderRequest(BaseModel):
    symbol: str
    side: str
    quantity: float
    order_type: str = "market"
    limit_price: float | None = None


@router.post("/paper/accounts/{acc_id}/orders")
def paper_order(acc_id: str, req: OrderRequest):
    b = BROKERS.get(acc_id)
    if not b:
        raise HTTPException(404, "compte manuel inconnu (ou serveur redemarre)")
    try:
        o = b.submit(req.symbol, req.side, req.quantity, req.order_type, req.limit_price)
    except KillSwitchEngaged as exc:
        raise HTTPException(423, str(exc)) from exc
    return clean({"order": o, "state": b.equity(), "alerts": [a.__dict__ for a in b.alerts[-5:]]})


@router.post("/paper/accounts/{acc_id}/step")
def paper_step(acc_id: str, days: int = Query(1, ge=0)):
    b = BROKERS.get(acc_id)
    if not b:
        raise HTTPException(404, "compte manuel inconnu")
    state = b.step(days)
    return clean({"date": str(b.now.date()), "state": state, "alerts": [a.__dict__ for a in b.alerts[-5:]]})


@router.post("/paper/live")
def paper_live():
    """Point d'entree volontairement bloque : aucune execution reelle dans cette version."""
    raise HTTPException(403, "Execution reelle DESACTIVEE : AQRS ne transmet aucun ordre a un courtier.")
