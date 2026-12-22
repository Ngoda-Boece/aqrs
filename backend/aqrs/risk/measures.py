"""Mesures de risque : VaR (historique, parametrique, Monte Carlo), ES, drawdown, beta, stress tests."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats as sps

from ..backtest import metrics as M


def var_historical(r: pd.Series, level: float = 0.95, horizon: int = 1) -> float:
    return M.historical_var(r, level) * math.sqrt(horizon)


def var_parametric(r: pd.Series, level: float = 0.95, horizon: int = 1, dist: str = "normal") -> float:
    """VaR gaussienne : -(mu h - z sigma sqrt(h)). Avec dist='cornish_fisher', le quantile est corrige
    de l'asymetrie et de l'aplatissement (queues epaisses)."""
    x = r.dropna()
    mu, sd = x.mean(), x.std(ddof=1)
    z = sps.norm.ppf(1 - level)
    if dist == "cornish_fisher":
        s, k = sps.skew(x), sps.kurtosis(x)
        z = z + (z**2 - 1) * s / 6 + (z**3 - 3 * z) * k / 24 - (2 * z**3 - 5 * z) * s**2 / 36
    return float(-(mu * horizon + z * sd * math.sqrt(horizon)))


def var_monte_carlo(returns: pd.DataFrame, weights: pd.Series, level: float = 0.95, horizon: int = 1,
                    n_sims: int = 20000, seed: int = 0, dist: str = "t", dof: int = 5) -> dict:
    """Simule des rendements multivaries (normale ou Student-t de meme covariance) et calcule VaR/ES du portefeuille."""
    X = returns[weights.index].dropna()
    mu, cov = X.mean().to_numpy(), X.cov().to_numpy()
    rng = np.random.default_rng(seed)
    L = np.linalg.cholesky(cov + 1e-12 * np.eye(len(mu)))
    z = rng.standard_normal((n_sims, len(mu)))
    if dist == "t":
        chi = rng.chisquare(dof, (n_sims, 1))
        z = z / np.sqrt(chi / dof) * np.sqrt((dof - 2) / dof)
    sims = (mu * horizon) + (z @ L.T) * math.sqrt(horizon)
    pnl = sims @ weights.to_numpy()
    q = np.quantile(pnl, 1 - level)
    return {"var": float(-q), "es": float(-pnl[pnl <= q].mean()), "n_sims": n_sims, "dist": dist, "horizon": horizon}


def expected_shortfall(r: pd.Series, level: float = 0.975) -> float:
    return M.expected_shortfall(r, level)


def rolling_var(r: pd.Series, window: int = 250, level: float = 0.99) -> pd.Series:
    return -r.rolling(window).quantile(1 - level).shift(1)  # VaR connue la veille


def var_backtest_kupiec(r: pd.Series, var_series: pd.Series, level: float = 0.99) -> dict:
    """Test de Kupiec (POF) : le nombre de depassements de la VaR est-il compatible avec le niveau annonce ?"""
    d = pd.concat([r.rename("r"), var_series.rename("v")], axis=1).dropna()
    exc = (d["r"] < -d["v"]).astype(int)
    n, x = len(exc), int(exc.sum())
    p = 1 - level
    if n == 0:
        return {"n": 0}
    phat = x / n
    def ll(pp):
        pp = min(max(pp, 1e-12), 1 - 1e-12)
        return (n - x) * math.log(1 - pp) + x * math.log(pp)
    lr = -2 * (ll(p) - ll(phat))
    pval = 1 - sps.chi2.cdf(lr, 1)
    return {"n": n, "exceptions": x, "expected": n * p, "exception_rate": phat, "lr_stat": lr, "p_value": float(pval),
            "model_rejected_5pct": bool(pval < 0.05)}


def beta(r: pd.Series, bench: pd.Series) -> float:
    return M.beta_alpha(r, bench)["beta"]


# Scenarios de stress : chocs instantanes en rendement par classe d'actif (hypotheses illustratives,
# calibrees sur des ordres de grandeur historiques publics, a adapter).
STRESS_SCENARIOS: dict[str, dict] = {
    "krach_actions_2008": {"description": "Choc type crise financiere : actions -40 %, credit/obligations +5 %, or +10 %",
                           "shocks": {"equity": -0.40, "index": -0.40, "etf_equity": -0.38, "etf_bond": 0.05,
                                      "etf_gold": 0.10, "fx": -0.08, "crypto": -0.60}},
    "covid_mars_2020": {"description": "Choc pandemique : actions -30 % en un mois, crypto -45 %, or -3 %",
                        "shocks": {"equity": -0.30, "index": -0.30, "etf_equity": -0.30, "etf_bond": 0.02,
                                   "etf_gold": -0.03, "fx": -0.04, "crypto": -0.45}},
    "choc_taux_2022": {"description": "Hausse brutale des taux : obligations -15 %, actions tech -25 %, autres -15 %",
                       "shocks": {"equity": -0.18, "index": -0.18, "etf_equity": -0.18, "etf_bond": -0.15,
                                  "etf_gold": -0.05, "fx": -0.10, "crypto": -0.55, "sector_tech": -0.25}},
    "flash_crash": {"description": "Krach eclair : -10 % sur tous les actifs risques",
                    "shocks": {"equity": -0.10, "index": -0.10, "etf_equity": -0.10, "etf_bond": 0.0, "etf_gold": 0.0,
                               "fx": -0.02, "crypto": -0.20}},
}


def classify_asset(symbol: str, asset_class: str, sector: str = "none") -> list[str]:
    tags = [asset_class]
    if asset_class == "etf":
        s = symbol.upper()
        tags.append("etf_bond" if "BOND" in s else "etf_gold" if "GOLD" in s else "etf_equity")
    if sector != "none":
        tags.append(f"sector_{sector}")
    return tags


def stress_test(weights: pd.Series, asset_info: dict[str, dict], scenarios: dict | None = None) -> pd.DataFrame:
    """Perte du portefeuille sous chaque scenario. Le choc le plus specifique (secteur > sous-classe > classe) s'applique."""
    scenarios = scenarios or STRESS_SCENARIOS
    rows = []
    for name, sc in scenarios.items():
        pnl = 0.0
        for sym, w in weights.items():
            info = asset_info.get(sym, {"asset_class": "equity", "sector": "none"})
            tags = classify_asset(sym, info.get("asset_class", "equity"), info.get("sector", "none"))
            shock = 0.0
            for tag in tags:  # du plus general au plus specifique
                if tag in sc["shocks"]:
                    shock = sc["shocks"][tag]
            pnl += w * shock
        rows.append({"scenario": name, "description": sc["description"], "portfolio_return": pnl})
    return pd.DataFrame(rows).set_index("scenario")


def historical_stress(r: pd.Series, regimes: pd.Series | None = None, worst_n: int = 5) -> dict:
    """Pires fenetres historiques (1 jour, 1 semaine, 1 mois) et performance en regime de stress."""
    out = {}
    for label, w in [("1d", 1), ("5d", 5), ("21d", 21)]:
        roll = (1 + r).rolling(w).apply(np.prod, raw=True) - 1
        worst = roll.nsmallest(worst_n)
        out[f"worst_{label}"] = [{"end": str(i.date()), "return": float(v)} for i, v in worst.items()]
    if regimes is not None:
        d = pd.concat([r.rename("r"), regimes.rename("g")], axis=1).dropna()
        out["by_regime"] = {int(k): {"ann_return": float(g["r"].mean() * 252), "ann_vol": float(g["r"].std() * np.sqrt(252)),
                                     "share": float(len(g) / len(d))} for k, g in d.groupby("g")}
    return out


def risk_report(r: pd.Series, bench: pd.Series | None = None, weights: pd.Series | None = None,
                asset_info: dict | None = None) -> dict:
    rep = {
        "var_95_hist": var_historical(r, 0.95), "var_99_hist": var_historical(r, 0.99),
        "var_95_param": var_parametric(r, 0.95), "var_99_cornish_fisher": var_parametric(r, 0.99, dist="cornish_fisher"),
        "es_975": expected_shortfall(r, 0.975), "max_drawdown": M.max_drawdown(r),
        "max_dd_duration": M.max_drawdown_duration(r), "ann_vol": M.ann_vol(r),
    }
    rv = rolling_var(r, 250, 0.99)
    rep["var_backtest_kupiec_99"] = var_backtest_kupiec(r, rv, 0.99)
    if bench is not None:
        rep["beta"] = beta(r, bench)
        rep["correlation_bench"] = float(pd.concat([r, bench], axis=1).dropna().corr().iloc[0, 1])
    if weights is not None and asset_info is not None:
        rep["stress"] = stress_test(weights, asset_info).reset_index().to_dict(orient="records")
        # np.min propage un NaN ; min(0.0, nan) rendrait 0, donc "aucune perte".
        rep["worst_stress_loss"] = float(np.min([0.0, *(s["portfolio_return"] for s in rep["stress"])]))
        rep["gross_leverage"] = float(weights.abs().sum())
        rep["max_single_weight"] = float(weights.abs().max())
    return rep
