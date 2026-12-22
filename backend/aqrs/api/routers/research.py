"""Recherche (workflow 13 etapes), backtests rapides, ML, experiences et rapports."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field

from ...backtest import walkforward as WF
from ...backtest.engine import BacktestConfig, CostModel, attribution, run_backtest
from ...backtest.strategies import STRATEGIES, build_weights
from ...core.settings import PROJECT_ROOT, get_settings
from ...data.connectors import cached_market
from ...ml.models import MODELS
from ...ml.research import run_ml_experiment
from ...research import tracker
from ...research.workflow import DEFAULT_UNIVERSE, ResearchRequest, run_research
from .. import jobs
from ..serialize import clean, records, series

router = APIRouter(prefix="/api", tags=["research"])


@router.get("/strategies")
def strategies():
    return {"strategies": [{"name": k, "description": v.description, "family": v.family, "params": v.params,
                            "param_grid": v.param_grid} for k, v in STRATEGIES.items()],
            "default_universe": DEFAULT_UNIVERSE}


def _research_job(req: ResearchRequest) -> dict:
    out = run_research(req)
    return {"experiment_id": out["experiment"]["id"], "status": out["experiment"]["status"]}


@router.post("/research")
def launch_research(req: ResearchRequest):
    jid = jobs.submit("research", _research_job, req, label=req.question[:80])
    return {"job_id": jid}


@router.get("/jobs")
def list_jobs():
    return {"jobs": jobs.listing()}


@router.get("/jobs/{jid}")
def job(jid: str):
    j = jobs.get(jid)
    if not j:
        raise HTTPException(404, "tache inconnue")
    return clean({k: v for k, v in j.items() if k != "trace"})


class BacktestRequest(BaseModel):
    strategy: str
    params: dict = Field(default_factory=dict)
    universe: list[str] | None = None
    benchmark: str | None = "SYN_IDX"
    split_date: str = "2021-01-01"
    rebalance: str = "D"
    commission_bps: float = 1.0
    spread_bps: float = 2.0
    slippage_bps: float = 1.0
    execution_lag: int = 1


@router.post("/backtest")
def quick_backtest(req: BacktestRequest):
    if req.strategy not in STRATEGIES:
        raise HTTPException(404, "strategie inconnue")
    m = cached_market(42)
    universe = req.universe or (["SYN_PAIR_A", "SYN_PAIR_B"] if req.strategy == "pairs_trading" else DEFAULT_UNIVERSE)
    try:
        panel = m.close_panel(symbols=universe)
        bench = m.prices[req.benchmark]["adj_close"].pct_change() if req.benchmark else None
        cfg = BacktestConfig(rebalance=req.rebalance, execution_lag=req.execution_lag,
                             costs=CostModel(req.commission_bps, req.spread_bps, req.slippage_bps))
        w = build_weights(req.strategy, panel, **req.params)
        res = run_backtest(panel, w, cfg, bench)
    except (ValueError, KeyError, TypeError) as exc:  # actif, frequence ou parametre inconnu
        raise HTTPException(422, f"Backtest impossible : {exc}") from exc
    sm = res.split_metrics(req.split_date)
    eq = res.equity / res.config.initial_capital
    dd = eq / eq.cummax() - 1
    bench_eq = (1 + res.benchmark.fillna(0)).cumprod() if res.benchmark is not None else None
    return clean({"metrics": sm, "equity": series(eq, 5, 2), "drawdown": series(dd, 5, 2),
                  "benchmark": series(bench_eq, 5, 2) if bench_eq is not None else None,
                  "weights_last": res.weights.iloc[-1].round(4).to_dict(),
                  "weights": {c: series(res.weights[c], 4, 5) for c in res.weights.columns if res.weights[c].abs().sum() > 0},
                  "attribution": records(attribution(res, panel).round(5)),
                  "cost_sensitivity": records(WF.cost_sensitivity(panel, w, (0, 1, 2, 5), cfg.costs, req.rebalance).round(4)),
                  "universe": universe, "synthetic": True,
                  "disclaimer": "Simulation sur donnees synthetiques : pas une performance reelle."})


class MLRequest(BaseModel):
    symbol: str = "SYN_TREND"
    model: str = "lightgbm"
    horizon: int = 5
    seed: int = 0


def _ml_job(req: MLRequest) -> dict:
    m = cached_market(42)
    r = run_ml_experiment(m.prices[req.symbol], req.model, horizon=req.horizon, market=m.prices["SYN_IDX"]["adj_close"],
                          seed=req.seed)
    eq = (1 + r["strategy_returns"].fillna(0)).cumprod()
    bh = (1 + m.prices[req.symbol]["adj_close"].pct_change().loc[eq.index[0]:].fillna(0)).cumprod()
    return clean({k: v for k, v in r.items() if k not in ("oos_probability", "strategy_returns")} |
                 {"equity": series(eq, 5, 2), "buy_hold": series(bh, 5, 2), "symbol": req.symbol,
                  "probability": series(r["oos_probability"].dropna(), 4, 3)})


@router.get("/ml/models")
def ml_models():
    return {"models": MODELS}


@router.post("/ml/run")
def ml_run(req: MLRequest):
    if req.model not in MODELS:
        raise HTTPException(404, "modele inconnu")
    return {"job_id": jobs.submit("ml", _ml_job, req, label=f"{req.model} sur {req.symbol}")}


@router.get("/experiments")
def experiments(limit: int = 200):
    rows = tracker.list_experiments(limit)
    slim = [{k: r[k] for k in ("id", "created_at", "name", "status", "data_source", "data_hash", "seed", "code_version",
                                "model_version", "mlflow_run_id", "report_path", "result_hash")}
            | {"strategy": r["params"].get("strategy"), "sharpe_is": r["metrics_is"].get("sharpe"),
               "sharpe_oos": r["metrics_oos"].get("sharpe"), "cagr_oos": r["metrics_oos"].get("cagr"),
               "mdd_oos": r["metrics_oos"].get("max_drawdown"), "conclusion": r["conclusion"],
               "duration_s": r["params"].get("duration_s")} for r in rows]
    return clean({"experiments": slim})


@router.get("/experiments/{exp_id}")
def experiment(exp_id: str):
    r = tracker.get_experiment(exp_id)
    if not r:
        raise HTTPException(404, "experience inconnue")
    eq_file = get_settings().reports_dir / f"{exp_id}_equity.csv"
    if eq_file.exists():
        df = pd.read_csv(eq_file, index_col=0, parse_dates=True)
        r["equity_curve"] = series((1 + df["strategy"].fillna(0)).cumprod(), 5, 2)
        if "benchmark" in df and df["benchmark"].notna().any():
            r["benchmark_curve"] = series((1 + df["benchmark"].fillna(0)).cumprod(), 5, 2)
    return clean(r)


def _report_file(exp_id: str, ext: str) -> Path:
    base = get_settings().reports_dir
    p = base / f"{exp_id}.{ext}"
    if not p.exists() or not p.resolve().is_relative_to(base.resolve()):
        raise HTTPException(404, "rapport introuvable")
    return p


@router.get("/reports/{exp_id}.html")
def report_html(exp_id: str):
    return FileResponse(_report_file(exp_id, "html"), media_type="text/html")


@router.get("/reports/{exp_id}.md")
def report_md(exp_id: str):
    return PlainTextResponse(_report_file(exp_id, "md").read_text(encoding="utf-8"), media_type="text/markdown")


@router.get("/reports")
def reports():
    d = get_settings().reports_dir
    files = sorted(d.glob("EXP-*.md"), reverse=True) if d.exists() else []
    out = []
    for f in files:
        first = f.read_text(encoding="utf-8").splitlines()[0].lstrip("# ").strip()
        out.append({"id": f.stem, "title": first, "md": f"/api/reports/{f.stem}.md", "html": f"/api/reports/{f.stem}.html",
                    "size_kb": round(f.stat().st_size / 1024, 1)})
    demo = PROJECT_ROOT / "demo" / "outputs"
    demo_files = sorted(p.name for p in demo.glob("*.md")) if demo.exists() else []
    return {"reports": out, "demo_reports": demo_files}
