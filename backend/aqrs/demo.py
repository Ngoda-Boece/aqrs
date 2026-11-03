"""Demonstration reproductible d'AQRS (aucune API externe requise).

Produit dans demo/outputs/ :
  * les 5 etudes de cas (momentum, mean reversion, cointegration, portefeuille, regimes de volatilite) ;
  * une demonstration du Risk Manager (veto) et de la Compliance (strategie qui triche) ;
  * une experience ML walk-forward ; une simulation de paper trading avec arret d'urgence ;
  * un manifeste d'empreintes (manifest.json) : deux executions doivent donner les memes empreintes.
Toutes les donnees sont SYNTHETIQUES (graine 42) et etiquetees comme telles.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from .backtest.engine import BacktestConfig, run_backtest
from .core import killswitch
from .core.repro import hash_frame, hash_obj
from .core.settings import PROJECT_ROOT
from .data.connectors import cached_market
from .ml.research import run_ml_experiment
from .paper.simulation import run_paper_simulation
from .portfolio import optimizers as O
from .quant import regimes, stats
from .research.workflow import ResearchRequest, run_research

DARK = {"template": "plotly_dark", "paper_bgcolor": "#0f1216", "plot_bgcolor": "#0f1216"}
WATERMARK = {"text": "DONNEES SYNTHETIQUES", "x": 0.5, "y": 0.5, "xref": "paper", "yref": "paper", "showarrow": False,
             "font": {"size": 30, "color": "rgba(255,255,255,0.07)"}}


def _round(obj, nd=6):
    if isinstance(obj, float):
        return round(obj, nd) if np.isfinite(obj) else None
    if isinstance(obj, dict):
        return {k: _round(v, nd) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_round(v, nd) for v in obj]
    return obj


def _save_fig(fig: go.Figure, path: Path, title: str) -> None:
    fig.update_layout(title=title, height=440, margin={"l": 50, "r": 20, "t": 50, "b": 40}, **DARK)
    fig.add_annotation(**WATERMARK)
    fig.write_html(path, include_plotlyjs="cdn", full_html=True)


def run_demo(out_dir: Path | None = None, use_llm: bool = False, quick: bool = False) -> dict:
    out = out_dir or (PROJECT_ROOT / "demo" / "outputs")
    out.mkdir(parents=True, exist_ok=True)
    charts = out / "charts"
    charts.mkdir(exist_ok=True)
    t0 = time.perf_counter()
    m = cached_market(42)
    manifest: dict = {"seed": 42, "data_source": "SYNTHETIC", "items": {}}
    summary: dict = {}

    # --- 0. jeu de donnees de demonstration exporte ---
    data_dir = PROJECT_ROOT / "demo" / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    panel_all = pd.DataFrame({s: df["adj_close"] for s, df in m.prices.items()})
    panel_all.to_csv(data_dir / "synthetic_adj_close.csv", float_format="%.6f")
    m.macro.to_csv(data_dir / "synthetic_macro.csv", float_format="%.4f")
    m.regimes.to_csv(data_dir / "synthetic_true_regimes.csv")
    (data_dir / "README.md").write_text(
        "# Jeu de donnees de demonstration\n\nDonnees **SYNTHETIQUES** generees par `aqrs.data.synthetic.generate_market(seed=42)`.\n"
        "Elles ne representent aucun marche reel. Fichiers : prix ajustes (`synthetic_adj_close.csv`), series macro fictives "
        "(`synthetic_macro.csv`), regimes vrais utilises pour evaluer la detection (`synthetic_true_regimes.csv`).\n",
        encoding="utf-8")
    manifest["items"]["dataset"] = hash_frame(panel_all)
    panel = m.close_panel()

    # --- 1-3. etudes de cas via le workflow complet (13 etapes, agents, risk, compliance) ---
    studies = [
        ("momentum", "Le momentum en serie temporelle (12-1, volatilite cible) est-il rentable apres couts ?", "ts_momentum", {}),
        ("mean_reversion", "Une strategie de retour a la moyenne par z-score est-elle rentable apres couts ?", "mean_reversion_z", {}),
        ("cointegration", "La paire SYN_PAIR_A / SYN_PAIR_B est-elle cointegree et exploitable en arbitrage statistique ?",
         "pairs_trading", {"gross": 0.6}),
        ("cointegration_full_size", "Meme paire a pleine taille (levier brut 1) : le Risk Manager l'accepte-t-il ?",
         "pairs_trading", {"gross": 1.0}),
        ("lookahead_trap", "PIEGE : une strategie qui lit le rendement futur est-elle detectee ?", "lookahead_cheat", {}),
    ]
    if quick:
        studies = studies[:1] + studies[2:3] + studies[4:]
    for key, q, strat, params in studies:
        res = run_research(ResearchRequest(question=q, strategy=strat, strategy_params=params, use_llm=use_llm,
                                           walk_forward=strat not in ("lookahead_cheat",), name=f"Demo - {key}"))
        e = res["experiment"]
        summary[key] = {"id": e["id"], "status": e["status"], "strategy": strat, "sharpe_is": e["metrics_is"].get("sharpe"),
                        "sharpe_oos": e["metrics_oos"].get("sharpe"), "cagr_oos": e["metrics_oos"].get("cagr"),
                        "mdd_oos": e["metrics_oos"].get("max_drawdown"), "risk_breaches": e["risk"].get("decision", {}).get("breaches"),
                        "compliance_blocking": e["compliance"].get("blocking"), "conclusion": e["conclusion"],
                        "report": e.get("report_path"), "mlflow_run_id": e.get("mlflow_run_id")}
        manifest["items"][f"study_{key}"] = e["result_hash"]

    # --- 4. optimisation de portefeuille (fictif) ---
    assets = ["SYN_TECH1", "SYN_BANK1", "SYN_UTIL1", "SYN_ENER1", "SYN_ETF_EQ", "SYN_ETF_BOND", "SYN_ETF_GOLD", "SYN_EURUSD"]
    P = panel[assets]
    split = pd.Timestamp("2021-01-01", tz="UTC")
    port_rows = {}
    fig = go.Figure()
    for meth in ["equal_weight", "min_variance", "max_sharpe", "risk_parity", "hrp"]:
        W = O.rolling_optimization_weights(P, meth, 252, "M", max_weight=0.35)
        res = run_backtest(P, W, BacktestConfig())
        sm = res.split_metrics("2021-01-01")
        port_rows[meth] = {"is": _round({k: sm["in_sample"][k] for k in ("cagr", "ann_vol", "sharpe", "max_drawdown")}),
                           "oos": _round({k: sm["out_of_sample"][k] for k in ("cagr", "ann_vol", "sharpe", "max_drawdown",
                                                                               "annual_turnover")})}
        eq = res.equity / res.config.initial_capital
        fig.add_trace(go.Scatter(x=eq.index, y=eq, name=meth))
        manifest["items"][f"portfolio_{meth}"] = hash_frame(res.returns)
    fig.add_vline(x=split, line={"dash": "dash", "color": "#e5484d"})
    _save_fig(fig, charts / "portfolio_methods.html", "Allocations re-optimisees chaque mois (fenetre 252 j)")
    w_now = O.optimize("risk_parity", P.pct_change().loc["2023"].dropna(), max_weight=0.35)
    summary["portfolio"] = {"methods": port_rows, "fictional_portfolio_risk_parity_2023": _round(w_now.to_dict(), 4)}
    pd.Series(w_now).to_csv(PROJECT_ROOT / "demo" / "data" / "fictional_portfolio_weights.csv", header=["weight"])

    # --- 5. regimes de volatilite ---
    r_idx = np.log(m.prices["SYN_IDX"]["adj_close"]).diff().dropna()
    hmm = regimes.hmm_regimes(r_idx)
    volrule = regimes.volatility_regime(r_idx)
    filt = regimes.filtered_regimes(r_idx, train_window=756, refit_every=126) if not quick else None
    summary["regimes"] = {
        "hmm_smoothed": _round(regimes.regime_accuracy(hmm["labels"], m.regimes)),
        "hmm_filtered_causal": _round(regimes.regime_accuracy(filt, m.regimes)) if filt is not None else None,
        "volatility_rule_causal": _round(regimes.regime_accuracy(volrule, m.regimes)),
        "states": _round(hmm["states"]), "transition_matrix": _round(hmm["transition_matrix"]),
        "true_transition_matrix": [[0.985, 0.015], [0.04, 0.96]],
    }
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=m.regimes.index, y=m.regimes, name="regime vrai", line={"color": "#7d8aa0"}))
    fig.add_trace(go.Scatter(x=hmm["labels"].index, y=hmm["labels"] * 0.9 + 0.05, name="HMM (lisse)", line={"color": "#d9a441"}))
    if filt is not None:
        fig.add_trace(go.Scatter(x=filt.index, y=filt * 0.8 + 0.1, name="HMM filtre (causal)", line={"color": "#3fb68b"}))
    _save_fig(fig, charts / "regimes.html", "Regimes de volatilite : verite terrain vs detection")
    manifest["items"]["regimes"] = hash_obj(summary["regimes"])

    # --- cointegration : statistiques brutes ---
    eg = stats.engle_granger(np.log(panel.SYN_PAIR_B), np.log(panel.SYN_PAIR_A))
    summary["cointegration_stats"] = _round({k: eg[k] for k in ("p_value", "hedge_ratio", "half_life_days", "statistic")})

    # --- 6. ML walk-forward ---
    ml = run_ml_experiment(m.prices["SYN_TREND"], "lightgbm", horizon=5, market=m.prices["SYN_IDX"]["adj_close"], seed=0)
    summary["ml_lightgbm_trend"] = _round({"oos_auc": ml["oos_scores"]["auc"], "oos_ic": ml["oos_scores"]["ic_spearman"],
                                          "overfitting_gap": ml["overfitting"]["gap"], "overfit_flag": ml["overfitting"]["flag"],
                                          "strategy_sharpe": ml["strategy_metrics"]["sharpe"],
                                          "buy_hold_sharpe": ml["buy_hold_metrics"]["sharpe"],
                                          "top_features": list(ml["feature_importance"])[:5],
                                          "leakage_ok": all(c["passed"] for c in ml["leakage_checks"])})
    manifest["items"]["ml"] = hash_frame(ml["oos_probability"].dropna())

    # --- 7. paper trading + arret d'urgence ---
    sim = run_paper_simulation(P, "risk_parity", "2023-01-02", initial_cash=1_000_000, name="Demo paper risk parity")
    summary["paper_trading"] = _round({"account_id": sim["account_id"], "final_equity": sim["final"]["equity"],
                                      "pnl": sim["final"]["equity"] - 1_000_000, "rebalances": len(sim["events"]),
                                      "alerts": len(sim["alerts"])})
    manifest["items"]["paper_final_equity"] = round(sim["final"]["equity"], 4)
    killswitch.engage("Demonstration de l'arret d'urgence", actor="human")
    try:
        sim2 = run_paper_simulation(P, "risk_parity", "2024-01-02", initial_cash=100_000, name="Demo arret d'urgence")
        summary["killswitch_demo"] = {"halted_at": sim2["halted_at"], "orders_executed": 0 if sim2["halted_at"] else None}
        try:
            run_research(ResearchRequest(question="Ce workflow doit etre refuse", strategy="ts_momentum"))
            summary["killswitch_demo"]["workflow_blocked"] = False
        except killswitch.KillSwitchEngaged:
            summary["killswitch_demo"]["workflow_blocked"] = True
    finally:
        killswitch.release("human")

    summary["duration_s"] = round(time.perf_counter() - t0, 1)
    manifest["items"] = {k: v for k, v in sorted(manifest["items"].items())}
    manifest["fingerprint"] = hash_obj(manifest["items"])
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (out / "demo_summary.json").write_text(json.dumps(_round(summary), indent=2, ensure_ascii=False, default=str), encoding="utf-8")
    _write_demo_markdown(out, summary, manifest)
    return {"summary": summary, "manifest": manifest}


def _write_demo_markdown(out: Path, s: dict, manifest: dict) -> None:
    def pct(x):
        return "n/d" if x is None else f"{x:.2%}"

    def num(x):
        return "n/d" if x is None else f"{x:.2f}"

    lines = ["# Resultats de la demonstration AQRS", "",
             "> Toutes les donnees sont **SYNTHETIQUES** (graine 42). Ces chiffres illustrent les methodes et ne sont "
             "pas des performances reelles.", "", f"Empreinte globale de reproductibilite : `{manifest['fingerprint'][:16]}`", "",
             "## Etudes de cas (workflow complet en 13 etapes)", "",
             "| Etude | Statut | Sharpe IS | Sharpe OOS | CAGR OOS | DD max OOS | Blocages |", "|---|---|---:|---:|---:|---:|---|"]
    for k in ("momentum", "mean_reversion", "cointegration", "cointegration_full_size", "lookahead_trap"):
        if k in s:
            v = s[k]
            blocks = (v["compliance_blocking"] or []) + (v["risk_breaches"] or [])
            lines.append(f"| {k} | {v['status']} | {num(v['sharpe_is'])} | {num(v['sharpe_oos'])} | {pct(v['cagr_oos'])} | "
                         f"{pct(v['mdd_oos'])} | {', '.join(blocks) or '-'} |")
    lines += ["", "## Allocation de portefeuille (hors echantillon 2021-2024)", "",
              "| Methode | CAGR | Volatilite | Sharpe | DD max | Rotation/an |", "|---|---:|---:|---:|---:|---:|"]
    for meth, v in s["portfolio"]["methods"].items():
        o = v["oos"]
        lines.append(f"| {meth} | {pct(o['cagr'])} | {pct(o['ann_vol'])} | {num(o['sharpe'])} | {pct(o['max_drawdown'])} | {num(o['annual_turnover'])} |")
    r = s["regimes"]
    lines += ["", "## Detection des regimes de volatilite", "",
              f"- HMM lisse (utilise toute la serie, non causal) : precision {pct(r['hmm_smoothed']['accuracy'])}",
              f"- HMM filtre (causal) : precision {pct(r['hmm_filtered_causal']['accuracy']) if r['hmm_filtered_causal'] else 'n/d'}",
              f"- Regle de volatilite (causale) : precision {pct(r['volatility_rule_causal']['accuracy'])}", "",
              "## Machine Learning (LightGBM, SYN_TREND, horizon 5 j)", "",
              f"- AUC hors echantillon {num(s['ml_lightgbm_trend']['oos_auc'])}, ecart train-test {num(s['ml_lightgbm_trend']['overfitting_gap'])} "
              f"(surapprentissage signale : {s['ml_lightgbm_trend']['overfit_flag']})",
              f"- Sharpe strategie {num(s['ml_lightgbm_trend']['strategy_sharpe'])} vs achat-conservation {num(s['ml_lightgbm_trend']['buy_hold_sharpe'])}",
              "", "## Paper trading", "",
              f"- Compte {s['paper_trading']['account_id']} : P&L simule {s['paper_trading']['pnl']:,.0f} (capital virtuel 1 000 000)",
              f"- Arret d'urgence : simulation stoppee le {s['killswitch_demo']['halted_at']}, workflow refuse : {s['killswitch_demo']['workflow_blocked']}",
              "", f"Duree totale : {s['duration_s']} s"]
    (out / "DEMO_RESULTS.md").write_text("\n".join(lines), encoding="utf-8")
