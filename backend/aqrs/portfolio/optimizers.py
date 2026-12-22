"""Optimisation de portefeuille : Markowitz, variance minimale, Sharpe maximal, parite de risque,
Black-Litterman, Hierarchical Risk Parity. Implementations propres (CVXPY / SciPy / NumPy) ;
PyPortfolioOpt sert uniquement de reference de controle dans les tests.
"""
from __future__ import annotations

import cvxpy as cp
import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import leaves_list, linkage
from scipy.optimize import minimize
from scipy.spatial.distance import squareform

from ..core.logs import get_logger

log = get_logger("portfolio.optimizers")


# ---------- estimation ----------
def sample_cov(returns: pd.DataFrame, periods: int = 252) -> pd.DataFrame:
    return returns.cov() * periods


def ledoit_wolf_cov(returns: pd.DataFrame, periods: int = 252) -> pd.DataFrame:
    """Covariance retrecie (Ledoit-Wolf) : plus stable que la covariance empirique quand N/T est grand."""
    from sklearn.covariance import LedoitWolf

    X = returns.dropna()
    lw = LedoitWolf().fit(X.to_numpy())
    return pd.DataFrame(lw.covariance_ * periods, index=X.columns, columns=X.columns)


def mean_returns(returns: pd.DataFrame, periods: int = 252) -> pd.Series:
    return returns.mean() * periods


def _psd(S: np.ndarray) -> np.ndarray:
    S = (S + S.T) / 2
    vals, vecs = np.linalg.eigh(S)
    return vecs @ np.diag(np.clip(vals, 1e-10, None)) @ vecs.T


def _solve(prob: cp.Problem) -> None:
    for solver in ("CLARABEL", "OSQP", "SCS"):
        try:
            prob.solve(solver=solver)
            if prob.status in ("optimal", "optimal_inaccurate"):
                return
        except Exception:
            continue
    raise RuntimeError(f"Optimisation non resolue (statut {prob.status})")


# ---------- optimiseurs ----------
def markowitz(mu: pd.Series, cov: pd.DataFrame, risk_aversion: float = 3.0, long_only: bool = True,
              max_weight: float = 1.0) -> pd.Series:
    """max_w  mu'w - (lambda/2) w'Σw   s.c. somme(w) = 1, 0 <= w <= max_weight (si long_only)."""
    n = len(mu)
    w = cp.Variable(n)
    S = _psd(cov.to_numpy())
    cons = [cp.sum(w) == 1]
    if long_only:
        cons += [w >= 0, w <= max_weight]
    _solve(cp.Problem(cp.Maximize(mu.to_numpy() @ w - risk_aversion / 2 * cp.quad_form(w, cp.psd_wrap(S))), cons))
    return pd.Series(np.round(w.value, 10), index=mu.index, name="markowitz")


def min_variance(cov: pd.DataFrame, long_only: bool = True, max_weight: float = 1.0) -> pd.Series:
    n = cov.shape[0]
    w = cp.Variable(n)
    S = _psd(cov.to_numpy())
    cons = [cp.sum(w) == 1]
    if long_only:
        cons += [w >= 0, w <= max_weight]
    _solve(cp.Problem(cp.Minimize(cp.quad_form(w, cp.psd_wrap(S))), cons))
    return pd.Series(np.round(w.value, 10), index=cov.index, name="min_variance")


def max_sharpe(mu: pd.Series, cov: pd.DataFrame, rf: float = 0.0, max_weight: float = 1.0) -> pd.Series:
    """Portefeuille tangent (long-only) par le changement de variable de Cornuejols-Tutuncu :
    min y'Σy  s.c. (mu-rf)'y = 1, y >= 0, puis w = y / somme(y). Exige au moins un mu > rf."""
    ex = (mu - rf).to_numpy()
    if (ex <= 0).all():
        raise ValueError("Aucun actif n'a de rendement espere superieur au taux sans risque")
    n = len(mu)
    y = cp.Variable(n)
    k = cp.Variable()
    S = _psd(cov.to_numpy())
    cons = [ex @ y == 1, y >= 0, k >= 0, cp.sum(y) == k, y <= max_weight * k]
    _solve(cp.Problem(cp.Minimize(cp.quad_form(y, cp.psd_wrap(S))), cons))
    w = y.value / y.value.sum()
    return pd.Series(np.round(w, 10), index=mu.index, name="max_sharpe")


def risk_contributions(w: pd.Series, cov: pd.DataFrame) -> pd.Series:
    """Contribution de chaque actif au risque total : RC_i = w_i (Σw)_i / sigma_p ; somme = sigma_p."""
    S = cov.loc[w.index, w.index].to_numpy()
    wv = w.to_numpy()
    sigma = np.sqrt(wv @ S @ wv)
    return pd.Series(wv * (S @ wv) / sigma, index=w.index, name="risk_contribution")


def risk_parity(cov: pd.DataFrame, budget: pd.Series | None = None) -> pd.Series:
    """Parite de risque (Equal Risk Contribution) par la formulation convexe de Spinu :
    min 0.5 y'Σy - somme(b_i ln y_i), puis w = y / somme(y)."""
    S = _psd(cov.to_numpy())
    n = S.shape[0]
    b = np.full(n, 1 / n) if budget is None else budget.reindex(cov.index).to_numpy()

    def f(y):
        return 0.5 * y @ S @ y - b @ np.log(y)

    def g(y):
        return S @ y - b / y

    y0 = 1 / np.sqrt(np.diag(S))
    res = minimize(f, y0, jac=g, method="L-BFGS-B", bounds=[(1e-10, None)] * n, options={"maxiter": 5000, "ftol": 1e-15, "gtol": 1e-12})
    w = res.x / res.x.sum()
    return pd.Series(w, index=cov.index, name="risk_parity")


def black_litterman(cov: pd.DataFrame, market_weights: pd.Series, P: np.ndarray, Q: np.ndarray,
                    omega: np.ndarray | None = None, tau: float = 0.05, risk_aversion: float = 2.5) -> dict:
    """Black-Litterman.
    Rendements d'equilibre implicites : Pi = delta Σ w_mkt.
    Posterieur : mu_BL = [(tau Σ)^-1 + P' Ω^-1 P]^-1 [(tau Σ)^-1 Pi + P' Ω^-1 Q].
    Ω par defaut (He-Litterman) : diag(P tau Σ P')."""
    S = cov.to_numpy()
    w = market_weights.reindex(cov.index).fillna(0).to_numpy()
    pi = risk_aversion * S @ w
    tS = tau * S
    if omega is None:
        omega = np.diag(np.diag(P @ tS @ P.T))
    inv_tS = np.linalg.inv(tS)
    inv_om = np.linalg.inv(omega)
    post_cov = np.linalg.inv(inv_tS + P.T @ inv_om @ P)
    mu_bl = post_cov @ (inv_tS @ pi + P.T @ inv_om @ Q)
    mu_s = pd.Series(mu_bl, index=cov.index, name="mu_bl")
    weights = markowitz(mu_s, cov + pd.DataFrame(post_cov, cov.index, cov.columns), risk_aversion=risk_aversion)
    return {"equilibrium_returns": pd.Series(pi, index=cov.index), "posterior_returns": mu_s, "weights": weights}


def hrp(returns: pd.DataFrame) -> pd.Series:
    """Hierarchical Risk Parity (Lopez de Prado, 2016) :
    1) distance d = sqrt((1 - rho)/2) et classification hierarchique ;
    2) quasi-diagonalisation (ordre des feuilles) ;
    3) bissection recursive : chaque moitie recoit un poids inversement proportionnel a sa variance."""
    X = returns.dropna()
    corr = X.corr().to_numpy()
    cov = X.cov().to_numpy()
    dist = np.sqrt(np.clip((1 - corr) / 2, 0, None))
    np.fill_diagonal(dist, 0)
    link = linkage(squareform(dist, checks=False), method="single")
    order = list(leaves_list(link))
    w = np.ones(len(order))

    def cluster_var(items):
        c = cov[np.ix_(items, items)]
        ivp = 1 / np.diag(c)
        ivp /= ivp.sum()
        return ivp @ c @ ivp

    clusters = [order]
    while clusters:
        nxt = []
        for c in clusters:
            if len(c) <= 1:
                continue
            half = len(c) // 2
            left, right = c[:half], c[half:]
            vl, vr = cluster_var(left), cluster_var(right)
            alpha = 1 - vl / (vl + vr)
            w[left] *= alpha
            w[right] *= 1 - alpha
            nxt += [left, right]
        clusters = nxt
    return pd.Series(w / w.sum(), index=X.columns, name="hrp")


def optimize(method: str, returns: pd.DataFrame, **kw) -> pd.Series:
    """Point d'entree unique utilise par l'agent Portfolio Manager et l'API."""
    cov = ledoit_wolf_cov(returns) if kw.pop("shrink", True) else sample_cov(returns)
    mu = mean_returns(returns)
    max_w = kw.pop("max_weight", 1.0)
    if method == "markowitz":
        return markowitz(mu, cov, kw.get("risk_aversion", 3.0), max_weight=max_w)
    if method == "min_variance":
        return min_variance(cov, max_weight=max_w)
    if method == "max_sharpe":
        return max_sharpe(mu, cov, kw.get("rf", 0.0), max_weight=max_w)
    if method == "risk_parity":
        return risk_parity(cov)
    if method == "hrp":
        return hrp(returns)
    if method == "equal_weight":
        return pd.Series(1 / returns.shape[1], index=returns.columns, name="equal_weight")
    if method == "black_litterman":
        mw = kw.get("market_weights", pd.Series(1 / returns.shape[1], index=returns.columns))
        return black_litterman(cov, mw, kw["P"], kw["Q"], tau=kw.get("tau", 0.05))["weights"]
    raise KeyError(f"Methode inconnue : {method}")


METHODS = ["equal_weight", "min_variance", "max_sharpe", "markowitz", "risk_parity", "hrp", "black_litterman"]


def portfolio_stats(w: pd.Series, returns: pd.DataFrame, periods: int = 252) -> dict:
    cov = returns[w.index].cov() * periods
    mu = returns[w.index].mean() * periods
    vol = float(np.sqrt(w @ cov @ w))
    rc = risk_contributions(w, cov)
    return {"expected_return": float(mu @ w), "volatility": vol, "sharpe": float(mu @ w / vol) if vol else 0.0,
            "max_weight": float(w.max()), "effective_n": float(1 / (w**2).sum()),
            "risk_contribution_pct": (rc / rc.sum()).round(4).to_dict()}


def rolling_optimization_weights(prices: pd.DataFrame, method: str, lookback: int = 252, rebalance: str = "M",
                                 **kw) -> pd.DataFrame:
    """Poids cibles recalcules a chaque fin de periode avec les `lookback` derniers rendements uniquement.

    Une optimisation en echec laisse les poids precedents ; les dates concernees sont dans `attrs["failed"]`.
    """
    failed: list[dict] = []
    rets = prices.pct_change(fill_method=None)
    W = pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
    ends = prices.groupby(pd.Grouper(freq={"M": "ME", "Q": "QE", "W": "W"}[rebalance])).tail(1).index
    for t in ends:
        i = prices.index.get_loc(t)
        if i < lookback:
            continue
        window = rets.iloc[i - lookback + 1: i + 1].dropna(axis=1, how="any")
        if window.shape[1] < 2:
            continue
        try:
            w = optimize(method, window, **dict(kw))
        except Exception as exc:
            failed.append({"date": str(t.date()), "error": str(exc)[:200]})
            continue
        W.loc[t] = 0.0
        W.loc[t, w.index] = w.to_numpy()
    if failed:
        log.warning("%s : %d rebalancement(s) sans solution, poids precedents gardes (1er : %s)", method, len(failed), failed[0])
        if W.isna().all(axis=None):
            raise RuntimeError(f"{method} : aucune optimisation n'a abouti ({failed[0]['error']})")
    W.attrs["failed"] = failed
    return W
