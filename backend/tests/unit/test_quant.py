"""Indicateurs, tests statistiques et modeles : valeurs de reference et proprietes connues des donnees synthetiques."""
import math

import numpy as np
import pandas as pd
import pytest

from aqrs.quant import indicators as ind
from aqrs.quant import models, regimes, stats
from tests.conftest import make_ohlcv


def test_rsi_extremes_and_range(rng):
    up = pd.Series(np.arange(1, 60, dtype=float))
    assert ind.rsi(up).iloc[-1] == pytest.approx(100.0)
    x = pd.Series(100 + rng.normal(0, 1, 500).cumsum())
    r = ind.rsi(x).dropna()
    assert ((r >= 0) & (r <= 100)).all()


def test_sma_ema_bollinger_values():
    x = pd.Series([1.0, 2, 3, 4, 5])
    assert ind.sma(x, 3).iloc[-1] == pytest.approx(4.0)
    assert ind.ema(x, 3).iloc[-1] == pytest.approx(4.0625)  # alpha = 0,5 (span 3), sans ajustement
    bb = ind.bollinger(pd.Series([2.0, 4, 4, 4, 5, 5, 7, 9]), n=8, k=2)
    assert bb["mid"].iloc[-1] == pytest.approx(5.0)
    assert bb["upper"].iloc[-1] == pytest.approx(9.0)  # ecart-type population = 2


def test_indicators_are_causal(market):
    df = market.prices["SYN_TECH1"]
    full = ind.compute_all(df)
    cut = 1500
    part = ind.compute_all(df.iloc[: cut + 1])
    pd.testing.assert_series_equal(full.iloc[cut], part.iloc[cut], check_names=False)


def test_atr_true_range():
    df = make_ohlcv(np.array([10.0, 11, 10.5, 12]))
    tr = ind.true_range(df)
    assert tr.iloc[1] == pytest.approx(max(df.high.iloc[1] - df.low.iloc[1], abs(df.high.iloc[1] - 10), abs(df.low.iloc[1] - 10)))


def test_adf_random_walk_vs_noise(rng):
    rw = pd.Series(rng.normal(0, 1, 1500).cumsum())
    noise = pd.Series(rng.normal(0, 1, 1500))
    assert not stats.adf_test(rw)["stationary_5pct"]
    assert stats.adf_test(noise)["stationary_5pct"]
    assert stats.stationarity_report(noise)["verdict"].startswith("stationnaire")


def test_half_life_of_known_ar1(rng):
    phi = 0.9  # x_t = 0.9 x_{t-1} + e -> demi-vie = ln 0,5 / ln 0,9 = 6,58
    x = np.zeros(20000)
    for t in range(1, len(x)):
        x[t] = phi * x[t - 1] + rng.normal()
    assert stats.half_life(pd.Series(x)) == pytest.approx(math.log(0.5) / math.log(phi), rel=0.1)


def test_cointegration_found_on_planted_pair(panel):
    res = stats.engle_granger(np.log(panel.SYN_PAIR_B), np.log(panel.SYN_PAIR_A))
    assert res["cointegrated_5pct"] and res["p_value"] < 1e-6
    assert res["hedge_ratio"] == pytest.approx(1.0, abs=0.05)  # verite terrain : beta = 1
    assert res["half_life_days"] == pytest.approx(math.log(2) / 0.08, rel=0.25)  # OU kappa = 0,08
    assert not stats.engle_granger(np.log(panel.SYN_TECH1), np.log(panel.SYN_BANK1))["cointegrated_5pct"]
    assert stats.johansen(np.log(panel[["SYN_PAIR_A", "SYN_PAIR_B"]]))["rank_5pct"] >= 1


def test_hurst_distinguishes_mean_reversion(panel):
    assert stats.hurst_exponent(np.log(panel.SYN_MEANREV)) < 0.4
    assert stats.hurst_exponent(np.log(panel.SYN_TECH1)) == pytest.approx(0.5, abs=0.1)


def test_psr_and_dsr_behave(rng):
    good = pd.Series(rng.normal(0.001, 0.01, 2000))
    assert stats.probabilistic_sharpe(good) > 0.95
    dsr_1 = stats.deflated_sharpe(good, 1, 0.5)["dsr"]
    dsr_100 = stats.deflated_sharpe(good, 100, 0.5)["dsr"]
    assert dsr_100 < dsr_1  # plus d'essais -> seuil de hasard plus haut -> confiance plus faible


def test_multiple_testing_correction():
    out = stats.correct_pvalues([0.01, 0.04, 0.03, 0.5], "bonferroni")
    assert out["adjusted"][0] == pytest.approx(0.04)
    assert out["reject"] == [True, False, False, False]


def test_newey_west_detects_drift(rng):
    assert stats.mean_return_test(pd.Series(rng.normal(0.002, 0.01, 3000)))["significant_5pct"]
    assert not stats.mean_return_test(pd.Series(rng.normal(0.0, 0.01, 3000)))["significant_5pct"]


def test_regression_recovers_beta(rng):
    x = pd.Series(rng.normal(0, 0.01, 2000))
    y = 0.0002 + 1.3 * x + rng.normal(0, 0.005, 2000)
    out = models.linear_regression(pd.Series(y), x.rename("x").to_frame())
    assert out["coef"]["x"] == pytest.approx(1.3, abs=0.05)
    logit = models.logistic_regression((pd.Series(y) > 0).astype(int), x.rename("x").to_frame())
    assert logit["coef"]["x"] > 0


def test_garch_recovers_persistence(rng):
    from arch.univariate import GARCH, ConstantMean, Normal

    sim = ConstantMean(None, volatility=GARCH(1, 0, 1), distribution=Normal(seed=np.random.RandomState(1)))
    data = sim.simulate([0.0, 0.05, 0.08, 0.90], 4000)["data"] / 100
    res = models.fit_garch(pd.Series(data), dist="normal")
    assert res["persistence"] == pytest.approx(0.98, abs=0.04)


def test_arima_selects_ar_structure(rng):
    x = np.zeros(1500)
    for t in range(1, 1500):
        x[t] = 0.6 * x[t - 1] + rng.normal()
    res = models.fit_arima(pd.Series(x), max_p=2, max_q=1, horizon=3)
    assert res["order"][0] >= 1
    assert len(res["forecast"]) == 3


def test_pca_first_component_is_market(market, panel):
    eq = np.log(panel[["SYN_TECH1", "SYN_TECH2", "SYN_BANK1", "SYN_BANK2", "SYN_UTIL1", "SYN_ENER1"]]).diff().dropna()
    res = models.pca(eq)
    assert res["explained_variance_ratio"][0] > 0.3
    corr = np.corrcoef(res["scores"]["PC1"], market.factors["MKT"].loc[res["scores"].index])[0, 1]
    assert abs(corr) > 0.8
    assert sum(res["explained_variance_ratio"]) == pytest.approx(1.0)


def test_capm_beta_matches_specification(market, panel):
    r = panel.pct_change().dropna()
    out = models.capm(r.SYN_UTIL1, r.SYN_IDX)
    assert out["beta"] == pytest.approx(0.55, abs=0.12)  # beta declare : 0,55


def test_hmm_recovers_planted_regimes(market):
    r = np.log(market.prices["SYN_IDX"].adj_close).diff().dropna()
    res = regimes.hmm_regimes(r)
    acc = regimes.regime_accuracy(res["labels"], market.regimes)
    assert acc["accuracy"] > 0.85
    assert res["states"][1]["ann_vol"] > res["states"][0]["ann_vol"]


def test_volatility_regime_is_causal(market):
    r = np.log(market.prices["SYN_IDX"].adj_close).diff().dropna()
    full = regimes.volatility_regime(r)
    part = regimes.volatility_regime(r.iloc[:1200])
    assert full.iloc[1199] == part.iloc[1199]
