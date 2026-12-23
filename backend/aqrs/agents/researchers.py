"""Agents 6, 7, 8 - Quant Research, ML Researcher, Portfolio Manager."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..backtest import walkforward as WF
from ..backtest.engine import BacktestConfig, attribution, run_backtest
from ..backtest.strategies import STRATEGIES, build_weights
from ..ml.research import run_ml_experiment
from ..portfolio import optimizers as O
from ..quant import stats
from .base import Agent
from .schemas import HypothesisSpec

KEYWORDS = [("pair", "pairs_trading"), ("cointegr", "pairs_trading"), ("transvers", "cs_momentum"),
            ("cross", "cs_momentum"), ("momentum", "ts_momentum"), ("tendance", "ma_crossover"),
            ("trend", "ma_crossover"), ("moyenne mobile", "ma_crossover"), ("rsi", "rsi_reversion"),
            ("retour a la moyenne", "mean_reversion_z"), ("mean reversion", "mean_reversion_z"),
            ("reversion", "mean_reversion_z"), ("volatil", "inverse_vol")]


def template_hypothesis(question: str, strategy: str | None = None) -> HypothesisSpec:
    q = question.lower()
    strat = strategy or next((s for k, s in KEYWORDS if k in q), "ts_momentum")
    spec = STRATEGIES[strat]
    # model_construct : une strategie hors liste LLM (ex. le piege pedagogique) peut etre imposee par l'humain.
    return HypothesisSpec.model_construct(
        title=f"Etude : {spec.description}",
        hypothesis=f"La strategie '{spec.description}' produit un rendement ajuste du risque positif hors echantillon, apres couts.",
        null_hypothesis="H0 : le Sharpe hors echantillon apres couts est inferieur ou egal a zero (aucun effet exploitable).",
        strategy=strat,  # type: ignore[arg-type]
        rationale=f"Famille '{spec.family}' : effet documente dans la litterature, a verifier sur ces donnees.",
        success_criterion="Sharpe OOS > 0 avec p-value Newey-West < 0,05, Deflated Sharpe > 0,5 et validation du Risk Manager.",
    )


class QuantResearchAgent(Agent):
    name = "quant"

    def formulate(self, question: str, strategy: str | None, use_llm: bool) -> tuple[HypothesisSpec, str]:
        if strategy:  # l'utilisateur a impose la strategie : pas besoin de LLM pour la choisir
            return template_hypothesis(question, strategy), "none"
        res = self.think(
            "Tu es chercheur en finance quantitative. Francais. Tu choisis UNE strategie testable dans la liste imposee "
            "par le schema et formules une hypothese falsifiable. Tu n'inventes aucun resultat chiffre.",
            f"Question de recherche : {question}\nStrategies disponibles : "
            + "; ".join(f"{k} = {v.description}" for k, v in STRATEGIES.items() if v.family != "invalid"),
            HypothesisSpec, lambda: template_hypothesis(question), use_llm=use_llm)
        return res.output, res.model  # type: ignore[return-value]

    def statistical_profile(self, panel: pd.DataFrame, strategy: str, params: dict) -> dict:
        rets = np.log(panel).diff().dropna(how="all")
        prof: dict = {}
        if strategy == "pairs_trading":
            a, b = params.get("leg_a", "SYN_PAIR_A"), params.get("leg_b", "SYN_PAIR_B")
            prof["cointegration"] = self.tool("stats.cointegration", stats.engle_granger, np.log(panel[b]), np.log(panel[a]))
            prof["johansen"] = self.tool("stats.johansen", stats.johansen, np.log(panel[[a, b]]))
        else:
            sample = list(panel.columns)[:8]
            prof["stationarity_returns"] = {s: self.tool("stats.stationarity", stats.adf_test, rets[s])["p_value"] for s in sample}
            prof["hurst_log_prices"] = {s: self.tool("stats.hurst", stats.hurst_exponent, np.log(panel[s].dropna())) for s in sample}
            prof["autocorrelation"] = {s: self.tool("stats.ljungbox", stats.ljung_box, rets[s])["p_value"] for s in sample}
        return prof

    def backtest(self, panel: pd.DataFrame, strategy: str, params: dict, cfg: BacktestConfig, bench: pd.Series | None):
        w = self.tool("backtest.run", build_weights, strategy, panel, **params)
        res = self.tool("backtest.run", run_backtest, panel, w, cfg, bench)
        return w, res

    def walk_forward(self, panel: pd.DataFrame, strategy: str, cfg: BacktestConfig, bench: pd.Series | None, fixed: dict):
        grid = {k: v for k, v in STRATEGIES[strategy].param_grid.items() if k not in fixed}
        spec_fixed = dict(fixed)
        # Les parametres imposes par l'utilisateur entrent dans la grille avec une seule valeur.
        full_grid = {**{k: [v] for k, v in spec_fixed.items()}, **grid}
        return self.tool("backtest.run", WF.walk_forward, strategy, panel, grid=full_grid, config=cfg, benchmark=bench)

    def significance(self, r: pd.Series) -> dict:
        return {"newey_west": self.tool("stats.mean_test", stats.mean_return_test, r),
                "bootstrap_sharpe": self.tool("stats.bootstrap", stats.bootstrap_sharpe_ci, r, n_boot=500),
                "psr": self.tool("stats.psr", stats.probabilistic_sharpe, r)}


class MLResearchAgent(Agent):
    name = "ml"

    def experiment(self, df: pd.DataFrame, model: str, market: pd.Series | None, horizon: int = 5, seed: int = 0,
                   cfg: BacktestConfig | None = None) -> dict:
        return self.tool("ml.experiment", run_ml_experiment, df, model, horizon=horizon, market=market, seed=seed,
                         cost_config=cfg)


class PortfolioManagerAgent(Agent):
    name = "portfolio"

    def optimize(self, returns: pd.DataFrame, method: str, **kw) -> dict:
        w = self.tool("portfolio.optimize", O.optimize, method, returns, **kw)
        return {"weights": w, "stats": O.portfolio_stats(w, returns)}

    def compare_methods(self, panel: pd.DataFrame, methods: list[str] | None = None, lookback: int = 252,
                        cfg: BacktestConfig | None = None, split: str | None = None, max_weight: float = 0.35) -> dict:
        """Backtest de chaque methode avec poids recalcules mensuellement sur une fenetre passee (pas de look-ahead)."""
        methods = methods or ["equal_weight", "min_variance", "max_sharpe", "risk_parity", "hrp"]
        out = {}
        cfg = cfg or BacktestConfig(rebalance="D")
        for m in methods:
            W = self.tool("portfolio.rolling", O.rolling_optimization_weights, panel, m, lookback, "M", max_weight=max_weight)
            res = self.tool("backtest.run", run_backtest, panel, W, cfg)
            out[m] = {"result": res, "metrics": res.split_metrics(split) if split else res.metrics(),
                      "attribution": attribution(res, panel), "failed_rebalances": W.attrs.get("failed", [])}
        return out
