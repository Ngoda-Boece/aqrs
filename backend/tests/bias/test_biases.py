"""Tests anti-biais : la strategie qui triche DOIT etre detectee ; les strategies honnetes doivent passer."""
import numpy as np
import pandas as pd

from aqrs.backtest.engine import BacktestConfig, run_backtest
from aqrs.backtest.strategies import build_weights
from aqrs.compliance import checks as C
from aqrs.data.universe import survivors_only
from aqrs.ml.validation import walk_forward_splits

HONEST = ["ts_momentum", "cs_momentum", "ma_crossover", "mean_reversion_z", "rsi_reversion", "pairs_trading", "inverse_vol"]


def test_cheat_is_caught_by_truncation(panel):
    chk = C.truncation_lookahead_test(lambda p: build_weights("lookahead_cheat", p), panel)
    assert not chk.passed and chk.severity == "blocking"


def test_cheat_is_caught_by_future_correlation(panel):
    w = build_weights("lookahead_cheat", panel)
    assert not C.future_correlation_test(w, panel, BacktestConfig()).passed


def test_cheat_is_too_good_to_be_true(panel):
    res = run_backtest(panel, build_weights("lookahead_cheat", panel), BacktestConfig())
    assert not C.suspicious_performance_check(res.metrics()["sharpe"]).passed


def test_honest_strategies_pass_lookahead_checks(panel):
    for name in HONEST:
        assert C.truncation_lookahead_test(lambda p, n=name: build_weights(n, p), panel, n_points=3).passed, name
        assert C.future_correlation_test(build_weights(name, panel), panel, BacktestConfig()).passed, name


def test_survivorship_bias_detected(market):
    start_universe = list(market.prices)
    biased = survivors_only(market.prices, "2024-12-31")
    assert "SYN_DLST" in start_universe and "SYN_DLST" not in biased
    assert not C.survivorship_check(biased, ["SYN_DLST"]).passed
    assert C.survivorship_check(start_universe, ["SYN_DLST"]).passed


def test_survivorship_bias_inflates_performance(market, panel):
    """Demonstration chiffree : retirer le titre radie ameliore artificiellement un portefeuille equipondere."""
    cols = ["SYN_TECH1", "SYN_BANK1", "SYN_BANK2", "SYN_DLST", "SYN_UTIL1"]
    with_dead = run_backtest(panel[cols], build_weights("equal_weight", panel[cols]), BacktestConfig(rebalance="M"))
    survivors = [c for c in cols if c != "SYN_DLST"]
    without = run_backtest(panel[survivors], build_weights("equal_weight", panel[survivors]), BacktestConfig(rebalance="M"))
    assert without.metrics()["cagr"] > with_dead.metrics()["cagr"]


def test_ml_folds_are_purged():
    idx = pd.bdate_range("2015-01-01", periods=2000, tz="UTC")
    for fold in walk_forward_splits(idx, n_splits=4, label_horizon=5, embargo=5):
        assert fold.train_idx.max() < fold.test_idx.min()
        gap = idx.get_loc(fold.test_idx.min()) - idx.get_loc(fold.train_idx.max()) - 1
        assert gap >= 10
        chk = C.leakage_check(fold.train_idx, fold.test_idx, 5, 5, full_index=idx)
        assert chk.passed and chk.value == gap  # l'ecart est mesure, pas seulement annonce


def test_leakage_check_flags_overlap():
    idx = pd.bdate_range("2020-01-01", periods=100, tz="UTC")
    assert not C.leakage_check(idx[:60], idx[50:]).passed


def test_ml_features_are_causal(market):
    from aqrs.ml.features import make_features

    df = market.prices["SYN_TREND"]
    full = make_features(df)
    part = make_features(df.iloc[:1801])
    np.testing.assert_allclose(full.iloc[1800].to_numpy(), part.iloc[1800].to_numpy(), equal_nan=True)


def test_zero_cost_backtest_flagged(panel):
    from aqrs.backtest.engine import ZERO_COST

    cfg = BacktestConfig(costs=ZERO_COST)
    res = run_backtest(panel, build_weights("ts_momentum", panel), cfg)
    assert not C.cost_check(cfg, res.gross_returns, res.returns).passed
