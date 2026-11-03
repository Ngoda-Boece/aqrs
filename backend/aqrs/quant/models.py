"""Modeles econometriques : regressions, ARIMA, GARCH, PCA, modeles factoriels."""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import statsmodels.api as sm


def linear_regression(y: pd.Series, X: pd.DataFrame, hac_lags: int = 5) -> dict:
    """MCO avec erreurs-types de Newey-West. Retourne coefficients, t, p, R2."""
    df = pd.concat([y.rename("y"), X], axis=1).dropna()
    Xc = sm.add_constant(df[X.columns])
    m = sm.OLS(df["y"], Xc).fit(cov_type="HAC", cov_kwds={"maxlags": hac_lags})
    return {"coef": m.params.to_dict(), "t": m.tvalues.to_dict(), "p": m.pvalues.to_dict(),
            "r2": float(m.rsquared), "r2_adj": float(m.rsquared_adj), "nobs": int(m.nobs),
            "resid_std": float(np.std(m.resid, ddof=len(m.params)))}


def logistic_regression(y: pd.Series, X: pd.DataFrame) -> dict:
    """Logit binaire (ex. probabilite d'un rendement positif). Coefficients en log-odds."""
    df = pd.concat([y.rename("y"), X], axis=1).dropna()
    Xc = sm.add_constant(df[X.columns])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        m = sm.Logit(df["y"].astype(int), Xc).fit(disp=False)
    return {"coef": m.params.to_dict(), "p": m.pvalues.to_dict(), "pseudo_r2": float(m.prsquared),
            "odds_ratios": np.exp(m.params).to_dict(), "nobs": int(m.nobs)}


def fit_arima(x: pd.Series, max_p: int = 3, max_q: int = 3, d: int = 0, horizon: int = 5) -> dict:
    """Selection ARIMA(p,d,q) par AIC sur une petite grille, puis prevision avec intervalle a 95 %."""
    from statsmodels.tsa.arima.model import ARIMA

    s = pd.Series(x).dropna().reset_index(drop=True)
    best = None
    grid = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for p in range(max_p + 1):
            for q in range(max_q + 1):
                try:
                    res = ARIMA(s, order=(p, d, q)).fit()
                except Exception:
                    continue
                grid.append({"order": [p, d, q], "aic": float(res.aic)})
                if best is None or res.aic < best.aic:
                    best = res
    if best is None:
        raise RuntimeError("Aucun modele ARIMA n'a converge")
    fc = best.get_forecast(horizon)
    ci = fc.conf_int(alpha=0.05)
    return {"order": list(best.model.order), "aic": float(best.aic), "bic": float(best.bic),
            "params": {k: float(v) for k, v in best.params.items()},
            "forecast": fc.predicted_mean.tolist(), "ci_low": ci.iloc[:, 0].tolist(), "ci_high": ci.iloc[:, 1].tolist(),
            "grid": sorted(grid, key=lambda g: g["aic"])[:5]}


def fit_garch(returns: pd.Series, p: int = 1, q: int = 1, dist: str = "t", horizon: int = 10,
              periods: int = 252) -> dict:
    """GARCH(p,q) : sigma2_t = omega + alpha e2_{t-1} + beta sigma2_{t-1}. Rendements en %, pour la stabilite."""
    from arch import arch_model

    r = pd.Series(returns).dropna() * 100
    am = arch_model(r, mean="Constant", vol="GARCH", p=p, q=q, dist=dist)
    res = am.fit(disp="off")
    params = res.params.to_dict()
    alpha = sum(v for k, v in params.items() if k.startswith("alpha"))
    beta = sum(v for k, v in params.items() if k.startswith("beta"))
    persistence = alpha + beta
    omega = params.get("omega", np.nan)
    long_run = np.sqrt(omega / (1 - persistence) * periods) / 100 if persistence < 1 else float("nan")
    fc = res.forecast(horizon=horizon, reindex=False).variance.iloc[-1].to_numpy()
    cond_vol = (res.conditional_volatility / 100 * np.sqrt(periods))
    return {"params": {k: float(v) for k, v in params.items()}, "persistence": float(persistence),
            "half_life_days": float(np.log(0.5) / np.log(persistence)) if 0 < persistence < 1 else float("inf"),
            "long_run_vol_ann": float(long_run), "forecast_vol_ann": (np.sqrt(fc) / 100 * np.sqrt(periods)).tolist(),
            "aic": float(res.aic), "conditional_vol_ann": cond_vol}


def pca(returns: pd.DataFrame, n_components: int | None = None) -> dict:
    """ACP sur rendements standardises. La 1re composante d'un panel actions est generalement le 'facteur marche'."""
    X = returns.dropna()
    Z = (X - X.mean()) / X.std(ddof=1)
    cov = np.cov(Z.to_numpy(), rowvar=False)
    eigval, eigvec = np.linalg.eigh(cov)
    order = np.argsort(eigval)[::-1]
    eigval, eigvec = eigval[order], eigvec[:, order]
    # Convention de signe : la plus grande composante absolue de chaque vecteur est positive.
    signs = np.sign(eigvec[np.abs(eigvec).argmax(axis=0), range(eigvec.shape[1])])
    eigvec = eigvec * signs
    k = n_components or len(eigval)
    explained = eigval / eigval.sum()
    scores = Z.to_numpy() @ eigvec[:, :k]
    return {"explained_variance_ratio": explained[:k].tolist(), "cumulative": np.cumsum(explained[:k]).tolist(),
            "loadings": pd.DataFrame(eigvec[:, :k], index=X.columns, columns=[f"PC{i+1}" for i in range(k)]),
            "scores": pd.DataFrame(scores, index=X.index, columns=[f"PC{i+1}" for i in range(k)])}


def capm(asset: pd.Series, market: pd.Series, rf: float = 0.0, periods: int = 252) -> dict:
    """r_i - rf = alpha + beta (r_m - rf) + e. Alpha annualise."""
    reg = linear_regression(asset - rf / periods, (market - rf / periods).rename("mkt").to_frame())
    return {"alpha_ann": reg["coef"]["const"] * periods, "alpha_t": reg["t"]["const"], "beta": reg["coef"]["mkt"],
            "beta_t": reg["t"]["mkt"], "r2": reg["r2"]}


def time_series_factor_model(returns: pd.DataFrame, factors: pd.DataFrame, periods: int = 252) -> pd.DataFrame:
    """Regression de chaque actif sur des facteurs : expositions (betas), alpha, R2."""
    rows = []
    for col in returns.columns:
        reg = linear_regression(returns[col], factors)
        row = {"asset": col, "alpha_ann": reg["coef"]["const"] * periods, "alpha_t": reg["t"]["const"], "r2": reg["r2"]}
        row.update({f"beta_{f}": reg["coef"][f] for f in factors.columns})
        rows.append(row)
    return pd.DataFrame(rows).set_index("asset")


def fama_macbeth(returns: pd.DataFrame, characteristics: dict[str, pd.DataFrame]) -> dict:
    """Fama-MacBeth : regression transversale a chaque date des rendements t+1 sur les caracteristiques en t,
    puis moyenne des primes et t-stat sur la serie temporelle des primes."""
    dates = returns.index[:-1]
    names = list(characteristics)
    lambdas = []
    for i, t in enumerate(dates):
        y = returns.iloc[i + 1]
        X = pd.DataFrame({n: characteristics[n].loc[t] for n in names})
        d = pd.concat([y.rename("y"), X], axis=1).dropna()
        if len(d) < len(names) + 3:
            continue
        Xc = np.column_stack([np.ones(len(d)), d[names].to_numpy()])
        beta, *_ = np.linalg.lstsq(Xc, d["y"].to_numpy(), rcond=None)
        lambdas.append(beta)
    L = np.array(lambdas)
    if len(L) == 0:
        return {"error": "pas assez de donnees transversales"}
    mean, se = L.mean(axis=0), L.std(axis=0, ddof=1) / np.sqrt(len(L))
    labels = ["const", *names]
    return {"premia": dict(zip(labels, mean.tolist(), strict=True)), "t_stats": dict(zip(labels, (mean / se).tolist(), strict=True)),
            "n_periods": len(L)}
