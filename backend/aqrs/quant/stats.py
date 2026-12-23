"""Tests statistiques : stationnarite, cointegration, autocorrelation, significativite, tests multiples."""
from __future__ import annotations

import math
import warnings

import numpy as np
import pandas as pd
from scipy import stats as sps
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.stats.multitest import multipletests
from statsmodels.tsa.stattools import adfuller, coint, kpss
from statsmodels.tsa.vector_ar.vecm import coint_johansen


def adf_test(x: pd.Series, regression: str = "c") -> dict:
    """Augmented Dickey-Fuller. H0 : racine unitaire (NON stationnaire). p < 0,05 => on rejette H0."""
    x = pd.Series(x).dropna()
    stat, p, lags, nobs, crit, _ = adfuller(x, regression=regression, autolag="AIC")
    return {"test": "ADF", "statistic": float(stat), "p_value": float(p), "lags": int(lags), "nobs": int(nobs),
            "critical_values": {k: float(v) for k, v in crit.items()}, "stationary_5pct": bool(p < 0.05)}


def kpss_test(x: pd.Series, regression: str = "c") -> dict:
    """KPSS. H0 : stationnaire. p < 0,05 => on rejette la stationnarite. Complementaire de l'ADF."""
    x = pd.Series(x).dropna()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # statsmodels avertit quand p est hors table (borne 0,01 / 0,10)
        stat, p, lags, crit = kpss(x, regression=regression, nlags="auto")
    return {"test": "KPSS", "statistic": float(stat), "p_value": float(p), "lags": int(lags),
            "critical_values": {k: float(v) for k, v in crit.items()}, "stationary_5pct": bool(p >= 0.05)}


def stationarity_report(x: pd.Series) -> dict:
    a, k = adf_test(x), kpss_test(x)
    if a["stationary_5pct"] and k["stationary_5pct"]:
        verdict = "stationnaire (ADF et KPSS concordent)"
    elif not a["stationary_5pct"] and not k["stationary_5pct"]:
        verdict = "non stationnaire (ADF et KPSS concordent)"
    else:
        verdict = "ambigu (ADF et KPSS divergent : tendance deterministe ou memoire longue possible)"
    return {"adf": a, "kpss": k, "verdict": verdict}


def half_life(spread: pd.Series) -> float:
    """Demi-vie de retour a la moyenne d'un processus AR(1) : dx = a + b x(t-1) ; hl = -ln 2 / ln(1 + b)."""
    s = pd.Series(spread).dropna()
    lag = s.shift(1).dropna()
    dx = s.diff().dropna().loc[lag.index]
    b = np.polyfit(lag.to_numpy(), dx.to_numpy(), 1)[0]
    if b >= 0:
        return float("inf")
    return float(-math.log(2) / math.log(1 + b))


def hurst_exponent(x: pd.Series, max_lag: int = 100) -> float:
    """Exposant de Hurst par variance des increments : H<0,5 retour a la moyenne, ~0,5 marche aleatoire, >0,5 tendance."""
    x = np.asarray(pd.Series(x).dropna(), dtype=float)
    lags = np.unique(np.logspace(0.3, math.log10(max_lag), 20).astype(int))
    tau = [np.std(x[lag:] - x[:-lag]) for lag in lags]
    return float(np.polyfit(np.log(lags), np.log(tau), 1)[0])


def engle_granger(y: pd.Series, x: pd.Series) -> dict:
    """Cointegration en deux etapes. y = alpha + beta x + e ; test ADF (valeurs critiques MacKinnon) sur e."""
    df = pd.concat([y, x], axis=1).dropna()
    yy, xx = df.iloc[:, 0], df.iloc[:, 1]
    t, p, crit = coint(yy, xx)
    beta, alpha = np.polyfit(xx, yy, 1)
    spread = yy - (alpha + beta * xx)
    return {"test": "Engle-Granger", "statistic": float(t), "p_value": float(p),
            "critical_values": {"1%": float(crit[0]), "5%": float(crit[1]), "10%": float(crit[2])},
            "hedge_ratio": float(beta), "intercept": float(alpha), "half_life_days": half_life(spread),
            "cointegrated_5pct": bool(p < 0.05)}


def johansen(df: pd.DataFrame, det_order: int = 0, k_ar_diff: int = 1) -> dict:
    """Test de Johansen (trace) : nombre de relations de cointegration dans un systeme de n series."""
    data = df.dropna()
    res = coint_johansen(data.to_numpy(), det_order, k_ar_diff)
    rank = int(sum(res.lr1 > res.cvt[:, 1]))
    return {"test": "Johansen", "trace_stats": res.lr1.tolist(), "crit_95": res.cvt[:, 1].tolist(),
            "rank_5pct": rank, "eigenvector_0": res.evec[:, 0].tolist(), "columns": list(df.columns)}


def ljung_box(x: pd.Series, lags: int = 10) -> dict:
    r = acorr_ljungbox(pd.Series(x).dropna(), lags=[lags], return_df=True)
    return {"test": "Ljung-Box", "lags": lags, "statistic": float(r["lb_stat"].iloc[0]),
            "p_value": float(r["lb_pvalue"].iloc[0]), "autocorrelated_5pct": bool(r["lb_pvalue"].iloc[0] < 0.05)}


def normality(x: pd.Series) -> dict:
    x = pd.Series(x).dropna()
    jb, p = sps.jarque_bera(x)
    return {"test": "Jarque-Bera", "statistic": float(jb), "p_value": float(p), "skew": float(sps.skew(x)),
            "excess_kurtosis": float(sps.kurtosis(x)), "normal_5pct": bool(p >= 0.05)}


def mean_return_test(r: pd.Series, hac_lags: int | None = None) -> dict:
    """H0 : rendement moyen = 0. t de Newey-West (robuste a l'autocorrelation et l'heteroscedasticite)."""
    import statsmodels.api as sm

    r = pd.Series(r).dropna()
    lags = hac_lags if hac_lags is not None else int(4 * (len(r) / 100) ** (2 / 9))
    model = sm.OLS(r.to_numpy(), np.ones(len(r))).fit(cov_type="HAC", cov_kwds={"maxlags": lags})
    return {"test": "t Newey-West", "mean": float(r.mean()), "t_stat": float(model.tvalues[0]),
            "p_value": float(model.pvalues[0]), "hac_lags": lags, "significant_5pct": bool(model.pvalues[0] < 0.05)}


def sharpe_ratio(r: pd.Series, periods: int = 252, rf: float = 0.0) -> float:
    r = pd.Series(r).dropna() - rf / periods
    sd = r.std(ddof=1)
    return float(r.mean() / sd * math.sqrt(periods)) if sd > 0 else 0.0


def bootstrap_sharpe_ci(r: pd.Series, n_boot: int = 2000, block: int = 20, periods: int = 252,
                        seed: int = 0, alpha: float = 0.05) -> dict:
    """Intervalle de confiance du Sharpe par bootstrap en blocs (preserve l'autocorrelation de court terme)."""
    x = pd.Series(r).dropna().to_numpy()
    n = len(x)
    if n < 2:
        raise ValueError("Pas assez de rendements pour un intervalle de confiance par bootstrap")
    block = min(block, n // 2) if n <= block else block
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block))
    out = np.empty(n_boot)
    for i in range(n_boot):
        starts = rng.integers(0, n - block, n_blocks)
        sample = np.concatenate([x[s: s + block] for s in starts])[:n]
        sd = sample.std(ddof=1)
        out[i] = sample.mean() / sd * math.sqrt(periods) if sd > 0 else 0.0
    lo, hi = np.quantile(out, [alpha / 2, 1 - alpha / 2])
    return {"sharpe": sharpe_ratio(pd.Series(x), periods), "ci_low": float(lo), "ci_high": float(hi),
            "prob_positive": float((out > 0).mean()), "n_boot": n_boot, "block": block}


def probabilistic_sharpe(r: pd.Series, benchmark_sr: float = 0.0, periods: int = 252) -> float:
    """PSR (Bailey & Lopez de Prado) : P(vrai Sharpe > benchmark) en tenant compte asymetrie/kurtosis et taille."""
    x = pd.Series(r).dropna()
    n = len(x)
    sr = x.mean() / x.std(ddof=1)  # Sharpe par periode
    sk, ku = sps.skew(x), sps.kurtosis(x, fisher=False)
    bench = benchmark_sr / math.sqrt(periods)
    denom = math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr**2))
    return float(sps.norm.cdf((sr - bench) * math.sqrt(n - 1) / denom))


def deflated_sharpe(r: pd.Series, n_trials: int, trials_sr_std: float, periods: int = 252) -> dict:
    """DSR : PSR avec un seuil = Sharpe maximal attendu par hasard apres n_trials essais (correction du data-snooping).

    trials_sr_std = ecart-type des Sharpe annualises observes sur l'ensemble des essais.
    """
    emc = 0.5772156649
    n_trials = max(n_trials, 1)
    if n_trials == 1:
        sr0 = 0.0
    else:
        sr0 = trials_sr_std * ((1 - emc) * sps.norm.ppf(1 - 1 / n_trials) + emc * sps.norm.ppf(1 - 1 / (n_trials * math.e)))
    return {"expected_max_sharpe_by_chance": float(sr0), "dsr": probabilistic_sharpe(r, sr0, periods),
            "n_trials": n_trials}


def correct_pvalues(pvals: list[float], method: str = "fdr_bh") -> dict:
    """Correction des tests multiples (Bonferroni, Holm, Benjamini-Hochberg)."""
    reject, adj, _, _ = multipletests(pvals, alpha=0.05, method=method)
    return {"method": method, "adjusted": adj.tolist(), "reject": reject.tolist()}


def correlation_matrix(returns: pd.DataFrame, method: str = "pearson") -> pd.DataFrame:
    return returns.corr(method=method)


def rolling_correlation(a: pd.Series, b: pd.Series, n: int = 63) -> pd.Series:
    return a.rolling(n).corr(b)
