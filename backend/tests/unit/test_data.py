"""Donnees : reproductibilite du generateur, ajustements, controle qualite, stockage."""
import numpy as np
import pandas as pd
import pytest

from aqrs.core.repro import hash_frame
from aqrs.data.corporate_actions import adjust_prices, detect_unrecorded_splits
from aqrs.data.synthetic import generate_market
from aqrs.data.validation import clean_ohlcv, validate_ohlcv
from tests.conftest import make_ohlcv


def test_generator_is_reproducible():
    a, b = generate_market(7, "2020-01-01", "2021-12-31"), generate_market(7, "2020-01-01", "2021-12-31")
    assert hash_frame(a.close_panel()) == hash_frame(b.close_panel())
    c = generate_market(8, "2020-01-01", "2021-12-31")
    assert hash_frame(a.close_panel()) != hash_frame(c.close_panel())


def test_all_synthetic_series_are_labelled_and_valid(market):
    for sym, df in market.prices.items():
        assert (df["source"] == "SYNTHETIC").all()
        rep = validate_ohlcv(df, sym, calendar=market.spec(sym).calendar)
        assert rep.ok, (sym, rep.issues)


def test_split_adjustment_removes_jump(market):
    df = market.prices["SYN_TECH1"]
    raw = df["close"].pct_change()
    adj = df["adj_close"].pct_change()
    k = int(np.flatnonzero(df["split"].to_numpy() > 1)[0])
    assert raw.iloc[k] < -0.70  # le prix brut chute de ~75 % le jour du split 4:1
    assert abs(adj.iloc[k]) < 0.15  # le prix ajuste n'a pas de faux saut


def test_dividend_adjustment_gives_total_return():
    close = np.array([100.0, 100.0, 98.0, 98.0])  # dividende de 2 detache le 3e jour
    df = make_ohlcv(close)
    df["dividend"] = [0, 0, 2.0, 0]
    adj = adjust_prices(df)
    assert adj.iloc[-1] == pytest.approx(98.0)  # dernier prix ajuste = prix brut
    assert adj.pct_change().iloc[2] == pytest.approx(0.0, abs=1e-12)  # aucune perte economique pour l'actionnaire


def test_unrecorded_split_detected():
    close = np.r_[np.full(10, 100.0), np.full(10, 50.0)]
    df = make_ohlcv(close)
    assert detect_unrecorded_splits(df)[0]["nearest"] == 2


def test_quality_checks_find_injected_errors():
    df = make_ohlcv(np.linspace(100, 120, 60))
    bad = pd.concat([df, df.iloc[[10]]]).sort_index()  # doublon
    bad.iloc[20, bad.columns.get_loc("close")] = np.nan
    bad.iloc[30, bad.columns.get_loc("high")] = 1.0  # high < close
    rep = validate_ohlcv(bad, "TEST")
    checks = {i.check for i in rep.issues}
    assert {"duplicates", "nan_values", "ohlc_inconsistent"} <= checks
    assert not rep.ok
    cleaned, actions = clean_ohlcv(bad)
    assert cleaned.index.is_unique and not cleaned["close"].isna().any() and actions


def test_delisted_stock_stops_trading(market):
    df = market.prices["SYN_DLST"]
    assert df.index.max() < market.prices["SYN_TECH1"].index.max()
    assert market.spec("SYN_DLST").meta["delisted_at"]


def test_store_and_load_roundtrip(market):
    from aqrs.data.repository import load_ohlcv, store_ohlcv
    from aqrs.db.session import init_db

    init_db()
    df = market.prices["SYN_UTIL1"].iloc[:300]
    assert store_ohlcv("SYN_UTIL1", df) == 300
    assert store_ohlcv("SYN_UTIL1", df) == 300  # idempotent
    back = load_ohlcv("SYN_UTIL1")
    assert len(back) == 300
    np.testing.assert_allclose(back["adj_close"].to_numpy(), df["adj_close"].to_numpy())


def test_fred_point_in_time_shift():
    from aqrs.data.connectors.fred import FredConnector

    idx = pd.date_range("2020-01-01", periods=3, freq="MS", tz="UTC")
    df = pd.DataFrame({"CPIAUCSL": [1.0, 2.0, 3.0]}, index=idx)
    pit = FredConnector.point_in_time(df)
    # L'inflation de janvier (datee du 1er janvier par FRED) parait mi-fevrier, pas mi-janvier.
    assert pit.index[0] == pd.Timestamp("2020-02-15", tz="UTC")
