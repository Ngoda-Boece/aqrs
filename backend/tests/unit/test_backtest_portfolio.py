"""Moteur de backtest et optimiseurs de portefeuille."""
import numpy as np
import pandas as pd
import pytest

from aqrs.backtest import walkforward as WF
from aqrs.backtest.engine import ZERO_COST, BacktestConfig, CostModel, run_backtest
from aqrs.backtest.strategies import STRATEGIES, build_weights
from aqrs.portfolio import optimizers as O


def prices_frame(rng, n=600, k=3):
    idx = pd.bdate_range("2018-01-01", periods=n, tz="UTC")
    return pd.DataFrame(100 * np.exp(rng.normal(0.0003, 0.01, (n, k)).cumsum(0)), idx, [f"A{i}" for i in range(k)])


def test_lag_zero_is_forbidden(rng):
    P = prices_frame(rng)
    with pytest.raises(ValueError, match="look-ahead"):
        run_backtest(P, P * 0 + 1 / 3, BacktestConfig(execution_lag=0))


def test_full_allocation_reproduces_asset_returns(rng):
    P = prices_frame(rng)
    w = pd.DataFrame(0.0, P.index, P.columns)
    w["A0"] = 1.0
    res = run_backtest(P, w, BacktestConfig(costs=ZERO_COST))
    r = P["A0"].pct_change()
    # poids decide en t0, execute a la cloture de t1, premier rendement gagne en t2
    np.testing.assert_allclose(res.returns.iloc[2:].to_numpy(), r.iloc[2:].to_numpy(), atol=1e-12)
    assert res.returns.iloc[:2].abs().sum() == 0


def test_costs_reduce_returns_and_scale_with_turnover(rng):
    P = prices_frame(rng)
    w = build_weights("mean_reversion_z", P)
    free = run_backtest(P, w, BacktestConfig(costs=ZERO_COST))
    paid = run_backtest(P, w, BacktestConfig(costs=CostModel(5, 10, 5)))
    assert paid.returns.sum() < free.returns.sum()
    np.testing.assert_allclose((free.returns - paid.returns).sum(), paid.costs.sum(), rtol=1e-9)
    expected = (paid.turnover * CostModel(5, 10, 5).rate()).sum()
    assert paid.costs.sum() == pytest.approx(expected)


def test_buy_and_hold_drifts_without_rebalancing(rng):
    P = prices_frame(rng)
    res = run_backtest(P, build_weights("buy_and_hold", P), BacktestConfig(costs=ZERO_COST))
    assert (res.turnover > 0).sum() == 1  # un seul ordre initial
    eq = res.equity / res.equity.iloc[0]
    manual = (P.iloc[-1] / P.iloc[1]).mean()  # 1/3 de chaque actif achete a la cloture de t1
    assert eq.iloc[-1] == pytest.approx(manual, rel=1e-9)


def test_delisted_asset_is_liquidated(market, panel):
    P = panel[["SYN_DLST", "SYN_UTIL1"]]
    w = pd.DataFrame(0.5, P.index, P.columns)
    res = run_backtest(P, w, BacktestConfig())
    last = market.prices["SYN_DLST"].index.max()
    assert res.weights.loc[res.weights.index > last, "SYN_DLST"].abs().sum() == 0
    assert np.isfinite(res.returns).all()


def test_mixed_calendars_do_not_liquidate_weekday_assets(market):
    """Regression : une crypto cotee 7 j/7 dans l'univers ne doit pas faire solder les actifs cotes en semaine
    chaque vendredi (prix absent le samedi != radiation)."""
    mixed = market.close_panel(symbols=["SYN_ETF_EQ", "SYN_BTC"])
    w = pd.DataFrame(0.5, mixed.index, mixed.columns)
    res = run_backtest(mixed, w, BacktestConfig(rebalance="M"))
    business = res.weights.index.dayofweek < 5
    held = res.weights.loc[business, "SYN_ETF_EQ"].iloc[30:]
    assert (held.abs() < 1e-12).mean() < 0.01  # avant correction : 0 sur ~94 % des jours ouvres
    assert held.mean() == pytest.approx(0.5, abs=0.15)
    # La rotation reste du meme ordre que pour un univers a calendrier unique
    same = market.close_panel(symbols=["SYN_ETF_EQ", "SYN_ETF_BOND"])
    ref = run_backtest(same, pd.DataFrame(0.5, same.index, same.columns), BacktestConfig(rebalance="M"))
    assert res.metrics()["annual_turnover"] < 3 * ref.metrics()["annual_turnover"] + 0.5


def test_quote_gap_freezes_position_and_keeps_return():
    """Un jour ferie propre a un actif : position gelee, puis rendement depuis le dernier prix connu."""
    idx = pd.date_range("2024-01-01", periods=8, freq="D", tz="UTC")
    P = pd.DataFrame({"A": [100, 101, 102, np.nan, 104, 105, 106, 107.0],
                      "B": [50, 50, 50, 50, 50, 50, 50, 50.0]}, idx)
    w = pd.DataFrame({"A": 1.0, "B": 0.0}, idx)
    res = run_backtest(P, w, BacktestConfig(costs=ZERO_COST))
    assert res.weights["A"].iloc[2:].min() > 0.99  # jamais solde pendant le trou
    assert res.gross_returns.iloc[3] == 0.0  # pas de prix : pas de rendement ce jour-la
    assert res.gross_returns.iloc[4] == pytest.approx(104 / 102 - 1)  # reprise depuis le dernier prix connu
    assert (res.turnover > 0).sum() == 1  # un seul achat, aucun aller-retour


def test_rebalance_frequency_reduces_turnover(panel):
    w = build_weights("inverse_vol", panel)
    daily = run_backtest(panel, w, BacktestConfig(rebalance="D"))
    monthly = run_backtest(panel, w, BacktestConfig(rebalance="M"))
    assert monthly.turnover.sum() < daily.turnover.sum()


def test_split_metrics_are_disjoint(panel):
    res = run_backtest(panel, build_weights("ts_momentum", panel), BacktestConfig())
    sm = res.split_metrics("2021-01-01")
    assert sm["in_sample"]["end"] < "2021-01-01" <= sm["out_of_sample"]["start"]


def test_walk_forward_uses_only_past(panel):
    out = WF.walk_forward("ma_crossover", panel, train_days=504, test_days=252)
    for f in out["folds"]:
        assert f["train_end"] < f["test_start"]
    assert out["n_combinations"] == 4
    assert 0 <= out["deflated_sharpe"]["dsr"] <= 1


def test_registry_strategies_produce_finite_weights(panel):
    for name in STRATEGIES:
        w = build_weights(name, panel)
        assert w.shape == panel.shape
        assert np.isfinite(w.fillna(0).to_numpy()).all()


# ---------- portefeuille ----------
def returns_frame(rng, n=1500):
    cov = np.array([[0.04, 0.01, 0.0], [0.01, 0.09, 0.02], [0.0, 0.02, 0.0225]]) / 252
    X = rng.multivariate_normal([0.0004, 0.0006, 0.0002], cov, n)
    return pd.DataFrame(X, columns=["a", "b", "c"])


def test_min_variance_matches_pypfopt(rng):
    from pypfopt import EfficientFrontier

    X = returns_frame(rng)
    cov = O.sample_cov(X)
    ref = pd.Series(EfficientFrontier(None, cov).min_volatility())
    np.testing.assert_allclose(O.min_variance(cov).to_numpy(), ref.reindex(cov.index).to_numpy(), atol=1e-5)


def test_max_sharpe_beats_random_portfolios(rng):
    X = returns_frame(rng)
    mu, cov = O.mean_returns(X), O.sample_cov(X)
    w = O.max_sharpe(mu, cov)
    best = (mu @ w) / np.sqrt(w @ cov @ w)
    for _ in range(2000):
        r = rng.dirichlet(np.ones(3))
        assert (mu @ r) / np.sqrt(r @ cov @ r) <= best + 1e-6


def test_risk_parity_equal_contributions(rng):
    cov = O.sample_cov(returns_frame(rng))
    w = O.risk_parity(cov)
    rc = O.risk_contributions(w, cov)
    np.testing.assert_allclose(rc / rc.sum(), np.full(3, 1 / 3), atol=1e-6)


def test_hrp_two_assets_is_inverse_variance(rng):
    X = pd.DataFrame(rng.normal(0, [0.01, 0.02], (2000, 2)), columns=["x", "y"])
    w = O.hrp(X)
    iv = 1 / X.var()
    np.testing.assert_allclose(w.to_numpy(), (iv / iv.sum()).to_numpy(), atol=1e-9)
    w3 = O.hrp(returns_frame(rng))
    assert w3.sum() == pytest.approx(1.0) and (w3 > 0).all()


def test_black_litterman_without_confident_views_returns_equilibrium(rng):
    cov = O.sample_cov(returns_frame(rng))
    mkt = pd.Series([0.5, 0.3, 0.2], index=cov.index)
    P = np.array([[1.0, -1.0, 0.0]])
    out = O.black_litterman(cov, mkt, P, Q=np.array([0.0]), omega=np.array([[1e6]]))
    np.testing.assert_allclose(out["posterior_returns"], out["equilibrium_returns"], atol=1e-6)
    view = O.black_litterman(cov, mkt, P, Q=np.array([0.05]))
    assert (view["posterior_returns"]["a"] - view["posterior_returns"]["b"]) > (
        out["equilibrium_returns"]["a"] - out["equilibrium_returns"]["b"])


def test_markowitz_respects_bounds(rng):
    X = returns_frame(rng)
    w = O.markowitz(O.mean_returns(X), O.sample_cov(X), risk_aversion=1, max_weight=0.5)
    assert w.sum() == pytest.approx(1) and w.max() <= 0.5 + 1e-6 and w.min() >= -1e-8


def test_rolling_optimization_has_no_lookahead(panel):
    P = panel[["SYN_UTIL1", "SYN_ETF_BOND", "SYN_ETF_GOLD"]]
    full = O.rolling_optimization_weights(P, "min_variance", 252, "M")
    cut = P.index[1500]
    part = O.rolling_optimization_weights(P.loc[:cut], "min_variance", 252, "M")
    # la derniere ligne tronquee est traitee comme une fin de mois (artefact de la troncature) : on l'exclut
    common = part.dropna(how="all").index[:-1]
    np.testing.assert_allclose(full.loc[common].to_numpy(), part.loc[common].to_numpy(), atol=1e-6)
