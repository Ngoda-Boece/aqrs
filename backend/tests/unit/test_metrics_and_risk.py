"""Formules de performance et de risque verifiees sur des valeurs calculables a la main."""
import math

import numpy as np
import pandas as pd
import pytest
from scipy import stats as sps

from aqrs.backtest import metrics as M
from aqrs.risk import limits as L
from aqrs.risk import measures as R


def series(values, start="2020-01-01"):
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values), tz="UTC"))


def test_max_drawdown_hand_computed():
    # 100 -> 110 -> 88 -> 99 : drawdown max = 88/110 - 1 = -20 %
    r = series([0.10, -0.20, 0.125])
    assert M.max_drawdown(r) == pytest.approx(-0.20)
    assert M.max_drawdown_duration(r) == 2


def test_cagr_two_years():
    r = series([0.0] * 503 + [0.21])  # +21 % sur 504 jours = 2 ans -> CAGR 10 %
    assert M.cagr(r) == pytest.approx(0.10, abs=1e-9)


def test_sharpe_and_sortino():
    r = series([0.01, -0.01] * 50)
    assert M.sharpe(r) == pytest.approx(0.0, abs=1e-12)
    r2 = series([0.002, 0.001, -0.001, 0.003] * 30)
    expected = r2.mean() / r2.std(ddof=1) * math.sqrt(252)
    assert M.sharpe(r2) == pytest.approx(expected)
    downside = math.sqrt((np.minimum(r2, 0) ** 2).mean())
    assert M.sortino(r2) == pytest.approx(r2.mean() / downside * math.sqrt(252))


def test_win_rate_profit_factor():
    r = series([0.02, -0.01, 0.03, -0.02, 0.0])
    assert M.win_rate(r) == pytest.approx(0.5)
    assert M.profit_factor(r) == pytest.approx(0.05 / 0.03)


def test_var_es_on_known_sample():
    r = series(np.linspace(-0.10, 0.09, 20))  # 20 valeurs equireparties
    # quantile 5 % (interpolation lineaire numpy) puis signe change
    assert M.historical_var(r, 0.95) == pytest.approx(-np.quantile(r, 0.05))
    q = np.quantile(r, 0.025)
    assert M.expected_shortfall(r, 0.975) == pytest.approx(-r[r <= q].mean())


def test_parametric_var_matches_normal_formula(rng):
    r = series(rng.normal(0.0005, 0.01, 5000))
    expected = -(r.mean() + sps.norm.ppf(0.01) * r.std(ddof=1))
    assert R.var_parametric(r, 0.99) == pytest.approx(expected)
    # Cornish-Fisher ~ gaussien quand asymetrie et kurtosis ~ 0
    assert R.var_parametric(r, 0.99, dist="cornish_fisher") == pytest.approx(expected, rel=0.05)


def test_monte_carlo_var_close_to_analytic(rng):
    X = pd.DataFrame(rng.normal(0, 0.01, (3000, 2)), columns=["a", "b"])
    w = pd.Series([0.5, 0.5], index=["a", "b"])
    mc = R.var_monte_carlo(X, w, 0.99, n_sims=50000, dist="normal")
    sd = math.sqrt(w @ X.cov().to_numpy() @ w)
    assert mc["var"] == pytest.approx(-sps.norm.ppf(0.01) * sd, rel=0.05)
    assert mc["es"] > mc["var"]


def test_kupiec_accepts_correct_var(rng):
    r = series(rng.normal(0, 0.01, 3000))
    var = pd.Series(-sps.norm.ppf(0.01) * 0.01, index=r.index)
    assert not R.var_backtest_kupiec(r, var, 0.99)["model_rejected_5pct"]
    assert R.var_backtest_kupiec(r, var * 0.5, 0.99)["model_rejected_5pct"]  # VaR sous-estimee -> rejet


def test_stress_test_specific_shock_wins():
    w = pd.Series({"SYN_TECH1": 0.5, "SYN_ETF_BOND": 0.5})
    info = {"SYN_TECH1": {"asset_class": "equity", "sector": "tech"}, "SYN_ETF_BOND": {"asset_class": "etf"}}
    st = R.stress_test(w, info)
    # choc taux 2022 : tech -25 % (choc sectoriel prioritaire), obligations -15 %
    assert st.loc["choc_taux_2022", "portfolio_return"] == pytest.approx(0.5 * -0.25 + 0.5 * -0.15)


def test_risk_veto_blocks_and_approves():
    ok = L.evaluate({"max_drawdown": -0.10, "ann_vol": 0.12, "sharpe": 0.8, "annual_turnover": 5},
                    {"var_95_hist": 0.012, "es_975": 0.02, "gross_leverage": 1.0, "max_single_weight": 0.2,
                     "worst_stress_loss": -0.2})
    assert ok.approved
    bad = L.evaluate({"max_drawdown": -0.40, "ann_vol": 0.12, "sharpe": 0.8},
                     {"var_95_hist": 0.012, "es_975": 0.02})
    assert not bad.approved and "max_drawdown" in bad.breaches
    missing = L.evaluate({"max_drawdown": -0.1, "ann_vol": 0.1, "sharpe": None}, {"var_95_hist": 0.01, "es_975": 0.01})
    assert not missing.approved  # valeur manquante -> blocage par prudence
