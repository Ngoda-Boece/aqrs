"""Analyse fondamentale : ratios, DCF, comparables, qualite des resultats. Montants en millions."""
from __future__ import annotations

import numpy as np
import pandas as pd


def ratios(fin: pd.DataFrame, price: float | None = None) -> pd.DataFrame:
    """Ratios par annee. fin : colonnes revenue, ebit, net_income, total_assets, total_debt, equity, cash,
    cfo, capex, shares, current_assets, current_liabilities, interest_expense."""
    r = pd.DataFrame(index=fin.index)
    r["revenue_growth"] = fin["revenue"].pct_change()
    r["ebit_margin"] = fin["ebit"] / fin["revenue"]
    r["net_margin"] = fin["net_income"] / fin["revenue"]
    r["roe"] = fin["net_income"] / fin["equity"]
    r["roa"] = fin["net_income"] / fin["total_assets"]
    r["debt_to_equity"] = fin["total_debt"] / fin["equity"]
    r["net_debt_to_ebit"] = (fin["total_debt"] - fin["cash"]) / fin["ebit"]
    r["interest_coverage"] = fin["ebit"] / fin["interest_expense"]
    r["current_ratio"] = fin["current_assets"] / fin["current_liabilities"]
    r["fcf"] = fin["cfo"] - fin["capex"]
    r["fcf_margin"] = r["fcf"] / fin["revenue"]
    if price is not None:
        mcap = price * fin["shares"]
        r["pe"] = mcap / fin["net_income"]
        r["ev_ebit"] = (mcap + fin["total_debt"] - fin["cash"]) / fin["ebit"]
        r["fcf_yield"] = r["fcf"] / mcap
        r["pb"] = mcap / fin["equity"]
    return r


def dcf(fcf0: float, growth: float, years: int, wacc: float, terminal_growth: float, net_debt: float,
        shares: float) -> dict:
    """DCF a deux phases. Valeur terminale de Gordon : FCF_{N+1} / (WACC - g). Exige WACC > g."""
    if wacc <= terminal_growth:
        raise ValueError("Le WACC doit etre superieur a la croissance terminale")
    flows = [fcf0 * (1 + growth) ** t for t in range(1, years + 1)]
    disc = [f / (1 + wacc) ** t for t, f in enumerate(flows, start=1)]
    tv = flows[-1] * (1 + terminal_growth) / (wacc - terminal_growth)
    tv_disc = tv / (1 + wacc) ** years
    ev = sum(disc) + tv_disc
    equity = ev - net_debt
    return {"enterprise_value": ev, "equity_value": equity, "value_per_share": equity / shares,
            "pv_explicit": sum(disc), "pv_terminal": tv_disc, "terminal_share": tv_disc / ev, "flows": flows}


def dcf_sensitivity(base: dict, waccs: list[float], tgs: list[float]) -> pd.DataFrame:
    grid = {}
    for w in waccs:
        grid[w] = {}
        for g in tgs:
            try:
                grid[w][g] = dcf(**{**base, "wacc": w, "terminal_growth": g})["value_per_share"]
            except ValueError:
                grid[w][g] = np.nan
    return pd.DataFrame(grid).T


def comparables(peers: pd.DataFrame, target: str, metric: str = "ev_ebit") -> dict:
    """Valorisation relative : multiple median des pairs applique au denominateur de la cible."""
    others = peers.drop(index=target)
    med = float(others[metric].median())
    tgt = float(peers.loc[target, metric])
    return {"metric": metric, "peer_median": med, "target": tgt, "premium_vs_peers": tgt / med - 1,
            "peers": others[metric].to_dict()}


def earnings_quality(fin: pd.DataFrame) -> pd.DataFrame:
    """Accruals de Sloan : (Resultat net - CFO) / actif moyen. Des accruals eleves = resultat moins 'cash'."""
    q = pd.DataFrame(index=fin.index)
    avg_assets = (fin["total_assets"] + fin["total_assets"].shift(1)) / 2
    q["accruals_ratio"] = (fin["net_income"] - fin["cfo"]) / avg_assets
    q["cash_conversion"] = fin["cfo"] / fin["net_income"]
    q["flag_low_quality"] = (q["accruals_ratio"] > 0.10) | (q["cash_conversion"] < 0.8)
    return q
