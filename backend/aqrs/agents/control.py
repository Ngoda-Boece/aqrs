"""Agents 9 et 10 - Risk Manager (independant, droit de veto) et Compliance & Audit."""
from __future__ import annotations

import pandas as pd

from ..backtest.engine import BacktestConfig, BacktestResult
from ..compliance import checks as C
from ..risk import limits as L
from ..risk import measures as R
from .base import Agent
from .schemas import RiskOpinion


class RiskManagerAgent(Agent):
    name = "risk"

    def assess(self, result: BacktestResult, oos_metrics: dict, asset_info: dict, split: str,
               use_llm: bool = False, regimes: pd.Series | None = None) -> dict:
        split_ts = pd.Timestamp(split, tz="UTC")
        r_oos = result.returns[result.returns.index >= split_ts]
        # Exposition representative : poids moyens absolus OOS + pic de levier observe
        w_oos = result.weights[result.weights.index >= split_ts]
        typical = w_oos.abs().mean()
        typical = typical[typical > 1e-6]
        report = self.tool("risk.report", R.risk_report, r_oos, result.benchmark, typical, asset_info)
        report["gross_leverage"] = float(w_oos.abs().sum(axis=1).max()) if len(w_oos) else 0.0
        report["max_single_weight"] = float(w_oos.abs().max().max()) if len(w_oos) else 0.0
        report["historical_stress"] = self.tool("risk.stress", R.historical_stress, r_oos,
                                                regimes.reindex(r_oos.index) if regimes is not None else None)
        decision = self.tool("risk.veto", L.evaluate, oos_metrics, report, subject="Strategie")

        def fb() -> RiskOpinion:
            return RiskOpinion(opinion=decision.summary,
                               main_risks=[f"{c.limit} = {'n/d' if c.value is None else format(c.value, '.4g')} (seuil {c.threshold})" for c in decision.checks
                                           if c.breached][:4] or ["Aucune limite depassee ; surveiller le drawdown et la VaR."])

        opinion = self.think("Tu es risk manager independant. Francais. Tu ne peux pas modifier la decision chiffree.",
                             f"Decision : {decision.summary}. Controles : {[c.model_dump() for c in decision.checks]}",
                             RiskOpinion, fb, use_llm=use_llm)
        return {"report": report, "decision": decision.model_dump(), "opinion": opinion.output.model_dump(),
                "opinion_model": opinion.model}


class ComplianceAgent(Agent):
    name = "compliance"

    def audit_experiment(self, *, signal_fn, panel: pd.DataFrame, weights: pd.DataFrame, cfg: BacktestConfig,
                         result: BacktestResult, universe: list[str], delisted_known: list[str], selection: str, is_sharpe, oos_sharpe,
                         dsr: float | None, quality_scores: dict[str, float], repro_hashes: tuple[str, str] | None) -> dict:
        checks = [
            self.tool("compliance.data", C.data_quality_check, quality_scores),
            self.tool("compliance.lookahead", C.truncation_lookahead_test, signal_fn, panel),
            self.tool("compliance.lookahead", C.future_correlation_test, weights, panel, cfg),
            self.tool("compliance.survivorship", C.survivorship_check, universe, delisted_known, selection),
            self.tool("compliance.costs", C.cost_check, cfg, result.gross_returns, result.returns),
            self.tool("compliance.overfitting", C.overfitting_check, is_sharpe, oos_sharpe, dsr),
            self.tool("compliance.plausibility", C.suspicious_performance_check, oos_sharpe),
        ]
        if repro_hashes:
            checks.append(self.tool("compliance.repro", C.reproducibility_check, *repro_hashes))
        rep = C.ComplianceReport(checks=checks)
        return rep.as_dict()
