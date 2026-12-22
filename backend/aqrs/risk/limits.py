"""Controle des limites de risque et VETO. Regles codees : aucun agent (ni LLM) ne peut les lever.

Le veto est deterministe : il compare des chiffres calcules par le moteur aux seuils de config/risk_limits.yaml.
"""
from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel

from ..core.audit import audit
from ..core.config import load_yaml


class LimitCheck(BaseModel):
    limit: str
    value: float | None
    threshold: float
    breached: bool
    comparison: str


class RiskDecision(BaseModel):
    approved: bool
    checks: list[LimitCheck]
    breaches: list[str]
    summary: str


def get_limits() -> dict[str, Any]:
    return load_yaml("risk_limits.yaml")


def evaluate(metrics_oos: dict, risk: dict, limits: dict | None = None, subject: str = "strategie") -> RiskDecision:
    L = limits or get_limits()
    checks: list[LimitCheck] = []

    def chk(name: str, value, thr: float, cmp: str) -> None:
        if value is None or not math.isfinite(float(value)):
            # Valeur manquante ou NaN (NaN > seuil est toujours faux) : on bloque par prudence (on ne peut pas prouver le respect de la limite).
            checks.append(LimitCheck(limit=name, value=None, threshold=thr, breached=True, comparison=cmp))
            return
        v = float(value)
        breached = (v > thr) if cmp == "<=" else (v < thr)
        checks.append(LimitCheck(limit=name, value=v, threshold=thr, breached=breached, comparison=cmp))

    mdd = metrics_oos.get("max_drawdown")
    chk("max_drawdown", abs(mdd) if mdd is not None else None, L["max_drawdown"], "<=")
    chk("var_95_daily", risk.get("var_95_hist"), L["var_95_daily"], "<=")
    chk("es_975_daily", risk.get("es_975"), L["es_975_daily"], "<=")
    chk("annual_volatility", metrics_oos.get("ann_vol"), L["annual_volatility"], "<=")
    if "gross_leverage" in risk:
        chk("max_gross_leverage", risk["gross_leverage"], L["max_gross_leverage"], "<=")
    if "max_single_weight" in risk:
        chk("max_single_weight", risk["max_single_weight"], L["max_single_weight"], "<=")
    if "annual_turnover" in metrics_oos:
        chk("max_annual_turnover", metrics_oos["annual_turnover"], L["max_annual_turnover"], "<=")
    chk("min_oos_sharpe", metrics_oos.get("sharpe"), L["min_oos_sharpe"], ">=")
    if "worst_stress_loss" in risk:
        chk("max_stress_loss", abs(risk["worst_stress_loss"]), L["max_stress_loss"], "<=")

    breaches = [c.limit for c in checks if c.breached]
    approved = not breaches
    summary = (f"{subject} APPROUVEE : toutes les limites respectees ({len(checks)} controles)." if approved else
               f"{subject} BLOQUEE par le Risk Manager : limite(s) depassee(s) : {', '.join(breaches)}.")
    decision = RiskDecision(approved=approved, checks=checks, breaches=breaches, summary=summary)
    audit("risk.decision", actor="risk_manager", details={"subject": subject, "approved": approved, "breaches": breaches})
    return decision


def pre_trade_check(order_notional: float, daily_orders: int, limits: dict | None = None) -> tuple[bool, str]:
    P = (limits or get_limits())["paper"]
    if order_notional > P["max_order_notional"]:
        return False, f"Montant d'ordre {order_notional:,.0f} > limite {P['max_order_notional']:,.0f}"
    if daily_orders >= P["max_daily_orders"]:
        return False, f"Nombre d'ordres du jour >= {P['max_daily_orders']}"
    return True, "ok"
