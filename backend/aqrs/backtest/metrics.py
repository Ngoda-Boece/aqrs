"""Metriques de performance et de risque d'une serie de rendements simples (periodiques)."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd


def equity_curve(r: pd.Series, start: float = 1.0) -> pd.Series:
    return start * (1 + r.fillna(0)).cumprod()


def drawdown(r: pd.Series) -> pd.Series:
    eq = equity_curve(r)
    return eq / eq.cummax() - 1


def max_drawdown(r: pd.Series) -> float:
    return float(drawdown(r).min()) if len(r) else 0.0


def max_drawdown_duration(r: pd.Series) -> int:
    """Plus longue periode (en barres) passee sous un precedent sommet."""
    dd = drawdown(r)
    longest = cur = 0
    for v in dd.to_numpy():
        cur = cur + 1 if v < 0 else 0
        longest = max(longest, cur)
    return int(longest)


def cagr(r: pd.Series, periods: int = 252) -> float:
    r = r.dropna()
    if len(r) == 0:
        return 0.0
    total = float((1 + r).prod())
    years = len(r) / periods
    return total ** (1 / years) - 1 if total > 0 else -1.0


def ann_vol(r: pd.Series, periods: int = 252) -> float:
    return float(r.dropna().std(ddof=1) * math.sqrt(periods))


def sharpe(r: pd.Series, periods: int = 252, rf: float = 0.0) -> float:
    x = r.dropna() - rf / periods
    sd = x.std(ddof=1)
    return float(x.mean() / sd * math.sqrt(periods)) if sd and sd > 0 else 0.0


def sortino(r: pd.Series, periods: int = 252, mar: float = 0.0) -> float:
    """Ecart-type des seules pertes sous le rendement minimal acceptable (downside deviation)."""
    x = r.dropna() - mar / periods
    downside = np.sqrt((np.minimum(x, 0) ** 2).mean())
    return float(x.mean() / downside * math.sqrt(periods)) if downside > 0 else 0.0


def calmar(r: pd.Series, periods: int = 252) -> float:
    mdd = abs(max_drawdown(r))
    return float(cagr(r, periods) / mdd) if mdd > 0 else 0.0


def win_rate(r: pd.Series) -> float:
    x = r.dropna()
    x = x[x != 0]
    return float((x > 0).mean()) if len(x) else 0.0


def profit_factor(r: pd.Series) -> float:
    x = r.dropna()
    gains, losses = x[x > 0].sum(), -x[x < 0].sum()
    return float(gains / losses) if losses > 0 else float("inf") if gains > 0 else 0.0


def historical_var(r: pd.Series, level: float = 0.95) -> float:
    """VaR historique, exprimee en perte positive : quantile (1-level) des rendements, change de signe."""
    x = r.dropna()
    return float(-np.quantile(x, 1 - level)) if len(x) else 0.0


def expected_shortfall(r: pd.Series, level: float = 0.975) -> float:
    """ES (CVaR) : perte moyenne au-dela de la VaR au meme niveau."""
    x = r.dropna().to_numpy()
    if len(x) == 0:
        return 0.0
    q = np.quantile(x, 1 - level)
    tail = x[x <= q]
    return float(-tail.mean()) if len(tail) else 0.0


def beta_alpha(r: pd.Series, bench: pd.Series, periods: int = 252) -> dict:
    d = pd.concat([r.rename("r"), bench.rename("b")], axis=1).dropna()
    if len(d) < 10 or d["b"].var() == 0:
        return {"beta": float("nan"), "alpha_ann": float("nan"), "tracking_error": float("nan"), "information_ratio": float("nan")}
    beta = float(d.cov().loc["r", "b"] / d["b"].var())
    alpha = float((d["r"].mean() - beta * d["b"].mean()) * periods)
    active = d["r"] - d["b"]
    te = float(active.std() * math.sqrt(periods))
    ir = float(active.mean() * periods / te) if te > 0 else 0.0
    return {"beta": beta, "alpha_ann": alpha, "tracking_error": te, "information_ratio": ir,
            "correlation": float(d.corr().loc["r", "b"])}


def summary(r: pd.Series, bench: pd.Series | None = None, turnover: pd.Series | None = None,
            costs: pd.Series | None = None, periods: int = 252) -> dict:
    r = r.dropna()
    out = {
        "n_periods": int(len(r)),
        "start": str(r.index[0].date()) if len(r) else None,
        "end": str(r.index[-1].date()) if len(r) else None,
        "total_return": float((1 + r).prod() - 1) if len(r) else 0.0,
        "cagr": cagr(r, periods),
        "ann_vol": ann_vol(r, periods),
        "sharpe": sharpe(r, periods),
        "sortino": sortino(r, periods),
        "calmar": calmar(r, periods),
        "max_drawdown": max_drawdown(r),
        "max_dd_duration": max_drawdown_duration(r),
        "win_rate": win_rate(r),
        "profit_factor": profit_factor(r),
        "var_95": historical_var(r, 0.95),
        "es_975": expected_shortfall(r, 0.975),
        "skew": float(r.skew()) if len(r) > 2 else 0.0,
        "kurtosis": float(r.kurt()) if len(r) > 3 else 0.0,
    }
    if turnover is not None:
        t = turnover.loc[r.index[0]: r.index[-1]] if len(r) else turnover
        out["annual_turnover"] = float(t.sum() / max(len(t), 1) * periods)
    if costs is not None:
        c = costs.loc[r.index[0]: r.index[-1]] if len(r) else costs
        out["annual_cost_drag"] = float(c.sum() / max(len(c), 1) * periods)
    if bench is not None:
        out.update({f"bench_{k}": v for k, v in beta_alpha(r, bench, periods).items()})
        b = bench.loc[r.index[0]: r.index[-1]].dropna()
        out["bench_cagr"] = cagr(b, periods)
        out["bench_sharpe"] = sharpe(b, periods)
    return {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in out.items()}
