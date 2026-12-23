"""Workflow de recherche en 13 etapes, orchestre par LangGraph (Agent 1 - Central Orchestrator).

  1 question -> 2 hypothese -> 3 selection des donnees -> 4 validation -> 5 features -> 6 modele
  -> 7 entrainement (walk-forward) -> 8 validation OOS -> 9 backtest -> 10 couts -> 11 risque
  -> 12 robustesse + conformite -> 13 rapport

L'orchestrateur : verifie chaque etape, relance une etape en erreur (1 fois), arrete le workflow si les
donnees sont invalides, et applique les veto du Risk Manager et de la Compliance (statut 'vetoed').
"""
from __future__ import annotations

import itertools
import time
import traceback
import uuid
from datetime import UTC, datetime
from typing import Any, TypedDict

import pandas as pd
from langgraph.graph import END, StateGraph
from pydantic import BaseModel, Field

from ..agents.analysts import TechnicalAgent
from ..agents.base import BOARD, Agent
from ..agents.control import ComplianceAgent, RiskManagerAgent
from ..agents.market_data import MarketDataAgent
from ..agents.researchers import QuantResearchAgent
from ..agents.schemas import Commentary
from ..backtest import walkforward as WF
from ..backtest.engine import BacktestConfig, CostModel, run_backtest
from ..backtest.strategies import STRATEGIES, build_weights
from ..core.audit import audit
from ..core.killswitch import KillSwitchEngaged, guard
from ..core.logs import get_logger
from ..core.repro import code_version, hash_frame, set_seed
from ..core.settings import PROJECT_ROOT, get_settings
from ..data.connectors import cached_market
from ..ml.features import make_features
from . import tracker
from .report import write_report

log = get_logger("research.workflow")

DEFAULT_UNIVERSE = ["SYN_TECH1", "SYN_TECH2", "SYN_BANK1", "SYN_BANK2", "SYN_UTIL1", "SYN_ENER1", "SYN_TREND",
                    "SYN_MEANREV", "SYN_PAIR_A", "SYN_PAIR_B", "SYN_DLST", "SYN_ETF_EQ", "SYN_ETF_BOND", "SYN_ETF_GOLD"]


class ResearchRequest(BaseModel):
    question: str
    name: str | None = None
    strategy: str | None = None
    strategy_params: dict[str, Any] = Field(default_factory=dict)
    universe: list[str] | None = None
    benchmark: str | None = "SYN_IDX"
    source: str = "synthetic"
    start: str = "2015-01-01"
    end: str = "2024-12-31"
    split_date: str = "2021-01-01"
    rebalance: str = "D"
    costs: dict[str, float] = Field(default_factory=lambda: {"commission_bps": 1.0, "spread_bps": 2.0, "slippage_bps": 1.0})
    seed: int = 42
    use_llm: bool = False
    walk_forward: bool = True
    robustness: bool = True


class WState(TypedDict, total=False):
    req: ResearchRequest
    exp: dict
    status: str
    errors: list[str]
    hyp: Any
    dataset: Any
    panel: pd.DataFrame
    bench: pd.Series | None
    features: dict
    weights: pd.DataFrame
    cfg: BacktestConfig
    result: Any
    split_metrics: dict
    wf: dict
    risk: dict
    compliance: dict
    stop: bool


class Orchestrator(Agent):
    name = "orchestrator"


AGENTS: dict[str, Agent] = {}


def _agents() -> dict[str, Agent]:
    if not AGENTS:
        AGENTS.update(orchestrator=Orchestrator(), market_data=MarketDataAgent(), quant=QuantResearchAgent(),
                      technical=TechnicalAgent(), risk=RiskManagerAgent(), compliance=ComplianceAgent())
    return AGENTS


def _step(state: WState, n: int, label: str, agent: str, model: str = "-", **extra) -> None:
    state["exp"]["steps"].append({"n": n, "step": f"{n}. {label}", "agent": agent, "model": model,
                                  "ts": datetime.now(UTC).isoformat(timespec="seconds"), **extra})
    BOARD.update("orchestrator", status="running", task=f"etape {n} : {label}")


def node(n: int, label: str, agent: str):
    """Decorateur : execution supervisee d'une etape (kill-switch, chronometre, relance unique, journal)."""
    def deco(fn):
        def wrapped(state: WState) -> WState:
            if state.get("stop"):
                return state
            for attempt in (1, 2):
                t0 = time.perf_counter()
                try:
                    guard(f"workflow:{label}")
                    model = fn(state) or "-"
                    _step(state, n, label, agent, model, ms=round((time.perf_counter() - t0) * 1000), attempt=attempt)
                    return state
                except KillSwitchEngaged as exc:
                    # Pas de relance : on s'arrete ici, et l'experience partielle est tout de meme enregistree.
                    state["errors"].append(f"etape {n} ({label}) : {exc}")
                    state["exp"]["conclusion"] = f"Workflow interrompu par l'arret d'urgence a l'etape {n} ({label})."
                    state["status"], state["stop"] = "failed", True
                    _step(state, n, label, agent, error=str(exc)[:300])
                    return state
                except Exception as exc:
                    msg = f"etape {n} ({label}) tentative {attempt} : {type(exc).__name__}: {exc}"
                    log.error("%s\n%s", msg, traceback.format_exc())
                    state["errors"].append(msg)
                    audit("workflow.error", actor="orchestrator", details={"step": n, "error": str(exc)[:300]})
                    if attempt == 2:
                        state["status"], state["stop"] = "failed", True
                        _step(state, n, label, agent, error=str(exc)[:300])
            return state
        wrapped.__name__ = fn.__name__
        return wrapped
    return deco


# ---------------- etapes ----------------
@node(1, "Definition de la question", "orchestrator")
def s1_question(state: WState):
    req = state["req"]
    if len(req.question.strip()) < 8:
        raise ValueError("Question de recherche trop courte")
    state["exp"]["question"] = req.question.strip()


@node(2, "Formulation de l'hypothese", "quant")
def s2_hypothesis(state: WState):
    req = state["req"]
    hyp, model = _agents()["quant"].formulate(req.question, req.strategy, req.use_llm)
    state["hyp"] = hyp
    state["exp"]["hypothesis"] = hyp.hypothesis
    state["exp"]["name"] = req.name or hyp.title
    p = state["exp"]["params"]
    p.update(strategy=hyp.strategy, null_hypothesis=hyp.null_hypothesis, success_criterion=hyp.success_criterion,
             rationale=hyp.rationale, hypothesis_model=model)
    return model


@node(3, "Selection des donnees", "market_data")
def s3_data(state: WState):
    req, hyp = state["req"], state["hyp"]
    strat = hyp.strategy
    params = {**STRATEGIES[strat].params, **req.strategy_params}
    if req.universe:
        universe = req.universe
    elif strat == "pairs_trading":
        universe = [params.get("leg_a", "SYN_PAIR_A"), params.get("leg_b", "SYN_PAIR_B")]
    else:
        universe = DEFAULT_UNIVERSE
    symbols = list(dict.fromkeys(universe + ([req.benchmark] if req.benchmark else [])))
    ds = _agents()["market_data"].load(symbols, req.start, req.end, req.source, req.seed)
    state["dataset"] = ds
    panel = ds.panel()
    state["bench"] = panel[req.benchmark].pct_change(fill_method=None) if req.benchmark in panel else None
    state["panel"] = panel[universe]
    p = state["exp"]["params"]
    p.update(universe=universe, start=req.start, end=req.end, split_date=req.split_date, benchmark=req.benchmark,
             strategy_params={k: v for k, v in params.items()})
    state["exp"]["data_source"] = req.source
    state["exp"]["data_hash"] = hash_frame(state["panel"])


@node(4, "Validation des donnees", "market_data")
def s4_validate(state: WState):
    ds = state["dataset"]
    q = {s: {"score": r.score, "rows": r.rows, "issues": [i.model_dump() for i in r.issues if i.severity != "info"]}
         for s, r in ds.quality.items()}
    state["exp"]["params"]["data_quality"] = q
    cleaning = {s: a for s, a in ds.cleaning_actions.items() if a}
    if cleaning:
        state["exp"]["params"]["data_cleaning"] = cleaning
    bad = [s for s, r in ds.quality.items() if not r.ok]
    if bad:
        state["status"], state["stop"] = "failed", True
        state["exp"]["conclusion"] = f"Workflow arrete : donnees invalides pour {bad}."
    split = pd.Timestamp(state["req"].split_date, tz="UTC")
    if not (state["panel"].index.min() < split < state["panel"].index.max()):
        raise ValueError("La date de separation in/out-of-sample doit etre a l'interieur de la periode")


@node(5, "Feature engineering", "technical")
def s5_features(state: WState):
    ds = state["dataset"]
    feats = {}
    for s in state["panel"].columns[:3]:
        f = make_features(ds.prices[s])
        feats[s] = {"n_features": f.shape[1], "columns": list(f.columns), "first_valid": str(f.dropna().index.min().date())}
    state["features"] = feats
    state["exp"]["params"]["features"] = {"assets_sampled": list(feats), "n_features": next(iter(feats.values()))["n_features"]}
    tech = _agents()["technical"].analyse({s: ds.prices[s] for s in list(state["panel"].columns)[:4]})
    state["exp"]["params"]["technical_state"] = tech["states"]


@node(6, "Construction du modele", "quant")
def s6_model(state: WState):
    req = state["req"]
    c = req.costs
    state["cfg"] = BacktestConfig(rebalance=req.rebalance, costs=CostModel(c.get("commission_bps", 1.0), c.get("spread_bps", 2.0),
                                  c.get("slippage_bps", 1.0), c.get("slippage_vol_mult", 0.0)))
    strat = state["hyp"].strategy
    prof = _agents()["quant"].statistical_profile(state["panel"], strat, state["exp"]["params"]["strategy_params"])
    state["exp"]["params"]["statistical_profile"] = prof
    state["exp"]["params"]["costs"] = state["cfg"].costs.as_dict()


@node(7, "Entrainement (walk-forward des parametres)", "quant")
def s7_train(state: WState):
    req = state["req"]
    if not req.walk_forward:
        return
    strat = state["hyp"].strategy
    fixed = {k: v for k, v in state["exp"]["params"]["strategy_params"].items() if k not in STRATEGIES[strat].param_grid}
    split = pd.Timestamp(req.split_date, tz="UTC")
    in_sample = state["panel"][state["panel"].index < split]
    wf = _agents()["quant"].walk_forward(in_sample, strat, state["cfg"], None, fixed)
    state["wf"] = wf
    # Les parametres retenus sont ceux du DERNIER pli d'entrainement (tout est anterieur au split).
    if wf["folds"]:
        chosen = wf["folds"][-1]["chosen_params"]
        state["exp"]["params"]["strategy_params"].update(chosen)
    else:
        state["errors"].append("Walk-forward impossible : periode d'entrainement trop courte. Parametres par defaut non optimises.")
    state["exp"]["params"]["walk_forward"] = {
        "n_combinations": wf["n_combinations"], "is_mean": wf["is_vs_oos_sharpe"]["in_sample_mean"],
        "oos_mean": wf["is_vs_oos_sharpe"]["out_of_sample_mean"], "oos_sharpe": wf["oos_metrics"]["sharpe"],
        "dsr": wf["deflated_sharpe"]["dsr"], "folds": wf["folds"]}


@node(8, "Validation hors echantillon", "quant")
def s8_validate(state: WState):
    strat = state["hyp"].strategy
    params = state["exp"]["params"]["strategy_params"]
    w, res = _agents()["quant"].backtest(state["panel"], strat, params, state["cfg"], state["bench"])
    state["weights"], state["result"] = w, res
    sm = res.split_metrics(state["req"].split_date)
    state["split_metrics"] = sm
    state["exp"]["metrics_is"], state["exp"]["metrics_oos"] = sm["in_sample"], sm["out_of_sample"]
    oos_r = res.returns[res.returns.index >= pd.Timestamp(state["req"].split_date, tz="UTC")]
    state["exp"]["params"]["significance"] = _agents()["quant"].significance(oos_r)


@node(9, "Backtest complet", "quant")
def s9_backtest(state: WState):
    res = state["result"]
    full = res.metrics()
    state["exp"]["params"]["full_period_metrics"] = full
    from ..backtest.engine import attribution

    state["exp"]["params"]["attribution"] = attribution(res, state["panel"]).round(5).reset_index(names="asset").to_dict(orient="records")


@node(10, "Mesure des couts", "quant")
def s10_costs(state: WState):
    cs = WF.cost_sensitivity(state["panel"], state["weights"], (0, 1, 2, 5), state["cfg"].costs, state["cfg"].rebalance)
    state["exp"]["params"]["cost_sensitivity"] = cs.to_dict(orient="records")


@node(11, "Analyse des risques", "risk")
def s11_risk(state: WState):
    req = state["req"]
    regimes = cached_market(req.seed).regimes if req.source == "synthetic" else None
    risk = _agents()["risk"].assess(state["result"], state["exp"]["metrics_oos"], state["dataset"].asset_info,
                                    req.split_date, use_llm=req.use_llm, regimes=regimes)
    state["risk"] = risk
    state["exp"]["risk"] = risk
    return risk.get("opinion_model", "none")


@node(12, "Tests de robustesse et conformite", "compliance")
def s12_robust(state: WState):
    req = state["req"]
    strat = state["hyp"].strategy
    params = state["exp"]["params"]["strategy_params"]
    split = pd.Timestamp(req.split_date, tz="UTC")
    oos_r = state["result"].returns[state["result"].returns.index >= split]
    rb = {}
    if req.robustness:
        rb["subperiods"] = WF.subperiod_analysis(state["result"].returns).to_dict(orient="records")
        rb["monte_carlo"] = WF.monte_carlo_bootstrap(oos_r, n_sims=500, seed=req.seed)
        rb["random_benchmark"] = WF.random_signal_benchmark(state["panel"], state["weights"], n=30, seed=req.seed,
                                                            config=state["cfg"])
    state["exp"]["params"]["robustness"] = rb
    # Reproductibilite : on relance exactement le meme backtest et on compare les empreintes
    set_seed(req.seed)
    w2 = build_weights(strat, state["panel"], **params)
    r2 = run_backtest(state["panel"], w2, state["cfg"], state["bench"]).returns
    h1, h2 = hash_frame(state["result"].returns), hash_frame(r2)
    state["exp"]["result_hash"] = h1
    wf = state.get("wf")
    comp = _agents()["compliance"].audit_experiment(
        signal_fn=lambda p: build_weights(strat, p, **params), panel=state["panel"], weights=state["weights"],
        cfg=state["cfg"], result=state["result"], universe=list(state["panel"].columns),
        delisted_known=state["dataset"].delisted, selection="explicit" if strat == "pairs_trading" or (req.universe and len(req.universe) <= 3) else "universe",
        is_sharpe=state["exp"]["metrics_is"].get("sharpe"), oos_sharpe=state["exp"]["metrics_oos"].get("sharpe"),
        dsr=wf["deflated_sharpe"]["dsr"] if wf else None,
        quality_scores={s: q.score for s, q in state["dataset"].quality.items()}, repro_hashes=(h1, h2))
    state["compliance"] = comp
    state["exp"]["compliance"] = comp


def s13_report(state: WState) -> WState:
    """Etape 13 : toujours executee, meme si le workflow a ete arrete (le rapport documente l'arret)."""
    t0 = time.perf_counter()
    try:
        model = _finalize(state)
        _step(state, 13, "Production du rapport", "orchestrator", model, ms=round((time.perf_counter() - t0) * 1000))
    except Exception as exc:
        state["errors"].append(f"etape 13 (rapport) : {exc}")
        _keep_errors(state["exp"], state["errors"])
        state["status"] = "failed"
    return state


def _decide(state: WState) -> None:
    exp = state["exp"]
    if state.get("status") == "failed":
        return
    risk_ok = state.get("risk", {}).get("decision", {}).get("approved", False)
    comp_ok = state.get("compliance", {}).get("passed", False)
    oos = exp["metrics_oos"]
    sig = exp["params"].get("significance", {}).get("newey_west", {})
    if not comp_ok:
        state["status"] = "vetoed"
        verdict = ("REJETEE par la Compliance : " + ", ".join(state["compliance"]["blocking"]) +
                   ". Les resultats ne sont pas exploitables.")
    elif not risk_ok:
        state["status"] = "vetoed"
        verdict = "BLOQUEE par le Risk Manager : " + ", ".join(state["risk"]["decision"]["breaches"]) + "."
    else:
        state["status"] = "completed"
        if (oos.get("sharpe") or 0) > 0 and sig.get("significant_5pct"):
            verdict = "H0 rejetee au seuil de 5 % : effet positif et statistiquement significatif hors echantillon."
        elif (oos.get("sharpe") or 0) > 0:
            verdict = "Sharpe hors echantillon positif mais NON significatif au seuil de 5 % : H0 non rejetee."
        else:
            verdict = "Aucun effet positif hors echantillon : H0 non rejetee."
    sh = oos.get("sharpe")
    sh_txt = f"{sh:.2f}" if isinstance(sh, (int, float)) else "n/d"
    exp["conclusion"] = (f"{verdict} Sharpe OOS net de couts = {sh_txt}, CAGR OOS = "
                         f"{(oos.get('cagr') or 0):.2%}, drawdown max OOS = {(oos.get('max_drawdown') or 0):.2%}."
                         + (" Donnees synthetiques : resultat pedagogique, non transposable aux marches reels."
                            if exp["data_source"] == "synthetic" else ""))


def _keep_errors(exp: dict, errors: list[str]) -> None:
    """Dans params aussi : la table des experiences n'a pas de colonne pour les erreurs, elles y seraient perdues."""
    exp["errors"] = errors
    if errors:
        exp["params"]["errors"] = list(errors)


def _finalize(state: WState) -> str:
    _decide(state)
    exp, req = state["exp"], state["req"]
    if state.get("status") == "failed" and not exp.get("conclusion"):
        exp["conclusion"] = "Workflow interrompu sur erreur : " + "; ".join(state["errors"][-2:])
    exp["status"] = state.get("status", "completed")
    model = "none"
    if req.use_llm and state.get("result") is not None:
        def fb() -> Commentary:
            return Commentary(summary=exp["conclusion"], caveats=["Resultats simules, couts et liquidite modelises simplement.",
                                                                  "Un seul jeu de donnees : risque de sur-interpretation."],
                              next_steps=["Tester sur d'autres periodes et d'autres actifs."])
        res = _agents()["orchestrator"].think(
            "Tu es directeur de recherche quantitative. Francais. N'invente AUCUN chiffre : reprends seulement ceux fournis.",
            f"Conclusion chiffree : {exp['conclusion']}\nControles de conformite : {state.get('compliance', {}).get('blocking')}\n"
            f"Decision risque : {state.get('risk', {}).get('decision', {}).get('summary')}", Commentary, fb, use_llm=True)
        exp["params"]["commentary"], exp["params"]["commentary_model"] = res.output.model_dump(), res.model
        model = res.model
    _keep_errors(exp, state["errors"])
    return model


def _route_after_validation(state: WState) -> str:
    return "report" if state.get("stop") else "s5"


def build_graph():
    g = StateGraph(WState)
    steps = [("s1", s1_question), ("s2", s2_hypothesis), ("s3", s3_data), ("s4", s4_validate), ("s5", s5_features),
             ("s6", s6_model), ("s7", s7_train), ("s8", s8_validate), ("s9", s9_backtest), ("s10", s10_costs),
             ("s11", s11_risk), ("s12", s12_robust)]
    for name, fn in steps:
        g.add_node(name, fn)
    g.add_node("report", s13_report)
    g.set_entry_point("s1")
    order = [n for n, _ in steps]
    for a, b in itertools.pairwise(order):
        if a == "s4":
            g.add_conditional_edges("s4", _route_after_validation, {"report": "report", "s5": "s5"})
        else:
            g.add_conditional_edges(a, lambda s, b=b: "report" if s.get("stop") else b, {"report": "report", b: b})
    g.add_edge("s12", "report")
    g.add_edge("report", END)
    return g.compile()


_GRAPH = None


def run_research(req: ResearchRequest, out_dir=None) -> dict:
    global _GRAPH
    guard("workflow:start")
    if _GRAPH is None:
        _GRAPH = build_graph()
    set_seed(req.seed)
    exp_id = f"EXP-{datetime.now(UTC):%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
    exp = {"id": exp_id, "name": req.name or req.question[:80], "question": req.question, "hypothesis": "",
           "status": "running", "data_hash": "", "data_source": req.source, "params": {}, "seed": req.seed,
           "code_version": code_version(), "model_version": None, "metrics_is": {}, "metrics_oos": {}, "risk": {},
           "compliance": {}, "steps": [], "conclusion": "", "created_at": datetime.now(UTC).isoformat(timespec="seconds")}
    audit("workflow.start", actor="orchestrator", details={"id": exp_id, "question": req.question[:200]})
    t0 = time.perf_counter()
    state: WState = {"req": req, "exp": exp, "status": "running", "errors": [], "stop": False}
    final = _GRAPH.invoke(state)
    exp = final["exp"]
    exp["status"] = final.get("status", exp["status"])
    if exp["status"] == "running":
        exp["status"] = "completed"
    exp["params"]["duration_s"] = round(time.perf_counter() - t0, 1)
    exp["model_version"] = f"{exp['params'].get('strategy')}@{exp['code_version']}"
    out_dir = out_dir or get_settings().reports_dir
    artifacts = []
    if final.get("result") is not None:
        try:
            md_path, html_path = write_report(exp, final["result"].returns, final.get("bench"), out_dir)
            exp["report_path"] = str(html_path.relative_to(PROJECT_ROOT)) if html_path.is_relative_to(PROJECT_ROOT) else str(html_path)
            eq_path = out_dir / f"{exp_id}_equity.csv"
            pd.DataFrame({"strategy": final["result"].returns, "equity": final["result"].equity,
                          "benchmark": final.get("bench")}).to_csv(eq_path)
            artifacts = [md_path, html_path, eq_path]
        except Exception as exc:  # disque plein, fichier ouvert ailleurs : les resultats restent enregistres en base
            log.error("rapport de %s non ecrit : %s", exp_id, traceback.format_exc())
            _keep_errors(exp, [*exp.get("errors", []), f"Rapport non ecrit : {type(exc).__name__}: {exc}"])
    run_id, uri = tracker.log_to_mlflow(exp, artifacts)
    exp["mlflow_run_id"] = run_id
    exp["params"]["mlflow_uri"] = uri
    tracker.save_experiment(exp)
    audit("workflow.end", actor="orchestrator", details={"id": exp_id, "status": exp["status"]})
    BOARD.update("orchestrator", status="idle", task=None, last_result=f"{exp_id} : {exp['status']}")
    log.info("experience %s terminee : %s", exp_id, exp["status"])
    return {"experiment": exp, "result": final.get("result"), "benchmark": final.get("bench"), "panel": final.get("panel")}
