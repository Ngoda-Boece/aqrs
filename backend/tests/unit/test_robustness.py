"""Pannes, donnees incompletes et calculs faux sans alerte : chaque test correspond a un defaut corrige."""
import json
import os
import subprocess
import sys
import types

import numpy as np
import pandas as pd
import pytest

from aqrs.backtest import walkforward as WF
from aqrs.backtest.engine import ZERO_COST, BacktestConfig, run_backtest
from aqrs.backtest.strategies import inverse_vol
from aqrs.compliance.checks import leakage_check
from aqrs.core import audit as A
from aqrs.core import killswitch
from aqrs.core.settings import get_settings
from aqrs.core.state import get_store, reset_store
from aqrs.data.connectors import CSVConnector, FredConnector, YahooConnector
from aqrs.data.validation import clean_ohlcv, validate_ohlcv
from aqrs.risk import limits as L
from aqrs.risk import measures as R
from tests.conftest import make_ohlcv


def days(n, start="2020-01-01"):
    return pd.bdate_range(start, periods=n, tz="UTC", name="ts")


# ---------------- arret d'urgence ----------------
class FakeRedis:
    def __init__(self):
        self.data, self.down = {}, False

    def _check(self):
        if self.down:
            raise ConnectionError("redis arrete")

    def get(self, key):
        self._check()
        return self.data.get(key)

    def set(self, key, value):
        self._check()
        self.data[key] = value


@pytest.fixture
def redis_store():
    reset_store()
    store = get_store()
    store._redis = FakeRedis()
    yield store
    reset_store()


def test_killswitch_engaged_while_redis_is_down_stays_engaged_when_it_returns(redis_store):
    killswitch.release("human")
    redis_store._redis.down = True
    killswitch.engage("panne")
    redis_store._redis.down = False  # Redis revient avec l'ancienne valeur "engaged: False"
    assert killswitch.is_engaged()
    killswitch.release("human")
    assert not killswitch.is_engaged()


def test_unreadable_state_file_keeps_the_killswitch_engaged():
    path = get_settings().data_dir / "state.json"
    killswitch.release("human")
    path.write_text('{"killswitch": {"enga', encoding="utf-8")
    assert killswitch.is_engaged()
    killswitch.release("human")
    assert not killswitch.is_engaged()
    assert list(path.parent.glob("state.damaged-*.json"))


# ---------------- piste d'audit ----------------
@pytest.fixture
def audit_file(tmp_path, monkeypatch):
    path = tmp_path / "audit.jsonl"
    monkeypatch.setattr(A, "_path", lambda: path)
    return path


def test_audit_survives_a_line_cut_by_a_crash(audit_file):
    A.audit("un", "test")
    A.audit("deux", "test")
    with open(audit_file, "ab") as fh:
        fh.write(b'{"ts": "2026-01-01", "event": "cou')
    A.audit("trois", "test")
    assert [r["event"] for r in A.read_audit()] == ["un", "deux", "audit.recovered", "trois"]
    assert A.verify_chain() == (True, 4)
    assert b'"cou' in (audit_file.parent / "audit.damaged.txt").read_bytes()


def test_audit_still_detects_tampering_and_garbage(audit_file):
    for name in ("un", "deux", "trois"):
        A.audit(name, "test")
    good = audit_file.read_text(encoding="utf-8")
    audit_file.write_text(good.replace('"deux"', '"faux"'), encoding="utf-8")
    assert A.verify_chain() == (False, 1)
    audit_file.write_text(good + "pas du json\n", encoding="utf-8")
    assert A.verify_chain() == (False, 3)


def test_audit_chain_holds_with_several_processes(tmp_path):
    code = ("import sys; from aqrs.core.audit import audit\n"
            "for i in range(25): audit('e', sys.argv[1], {'i': i})")
    env = {**os.environ, "AQRS_DATA_DIR": str(tmp_path)}
    procs = [subprocess.Popen([sys.executable, "-c", code, str(k)], env=env) for k in range(3)]
    assert [p.wait(timeout=120) for p in procs] == [0, 0, 0]
    check = "from aqrs.core.audit import verify_chain; print(verify_chain())"
    out = subprocess.run([sys.executable, "-c", check], env=env, capture_output=True, text=True, timeout=60).stdout
    assert out.strip() == "(True, 75)"


# ---------------- donnees ----------------
@pytest.mark.parametrize("series, month, expected", [("CPIAUCSL", "2020-01-01", "2020-02-15"),
                                                     ("GDP", "2020-01-01", "2020-05-01"),
                                                     ("DGS10", "2020-01-02", "2020-01-03")])
def test_fred_values_are_dated_after_the_period_they_measure(series, month, expected):
    df = pd.DataFrame({series: [1.0]}, index=pd.DatetimeIndex([month], tz="UTC"))
    assert FredConnector.point_in_time(df).index[0] == pd.Timestamp(expected, tz="UTC")


def test_fred_period_of_an_unknown_series_is_deduced():
    idx = pd.date_range("2020-01-01", periods=6, freq="QS", tz="UTC")
    pit = FredConnector.point_in_time(pd.DataFrame({"AUTRE": range(6)}, index=idx))
    assert pit.index[0] == pd.Timestamp("2020-05-01", tz="UTC")  # 3 mois + 30 jours


def test_fred_cache_of_an_open_period_is_refreshed_then_kept_if_the_network_fails(tmp_path, monkeypatch):
    old = pd.DataFrame({"UNRATE": [4.0]}, index=pd.DatetimeIndex(["2020-01-01"], tz="UTC", name="ts"))
    new = pd.DataFrame({"UNRATE": [4.0, 5.0]}, index=pd.DatetimeIndex(["2020-01-01", "2020-02-01"], tz="UTC", name="ts"))
    f = tmp_path / "UNRATE.parquet"
    old.to_parquet(f)
    os.utime(f, (1_600_000_000, 1_600_000_000))
    conn = FredConnector(tmp_path)

    def broken(sid):
        raise ConnectionError("hors ligne")

    monkeypatch.setattr(FredConnector, "_download", staticmethod(broken))
    assert len(conn.fetch_macro(["UNRATE"], "2000-01-01", "2100-01-01")) == 1
    monkeypatch.setattr(FredConnector, "_download", staticmethod(lambda sid: new))
    assert len(conn.fetch_macro(["UNRATE"], "2000-01-01", "2100-01-01")) == 2


def fake_yahoo(monkeypatch, tz, columns=("Adj Close",)):
    idx = pd.date_range("2024-01-01", "2024-12-31", freq="B", tz=tz, name="Date")
    raw = pd.DataFrame({"Open": 10.0, "High": 11.0, "Low": 9.0, "Close": 10.0, "Volume": 5, "Dividends": 0.0,
                        "Stock Splits": 0.0, **dict.fromkeys(columns, 10.0)}, index=idx)
    ticker = types.SimpleNamespace(history=lambda **kw: raw)
    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=lambda sym: ticker))


@pytest.mark.parametrize("tz", ["Europe/Paris", "America/New_York"])
def test_yahoo_bars_keep_their_trading_date(tmp_path, monkeypatch, tz):
    fake_yahoo(monkeypatch, tz)
    df = YahooConnector(tmp_path).fetch_ohlcv(["X"], "2024-01-01", "2025-01-01")["X"]
    assert df.index[0] == pd.Timestamp("2024-01-01", tz="UTC")
    assert not [i for i in validate_ohlcv(df, "X").issues if i.check == "missing_bars"]


def test_yahoo_without_adjusted_prices_is_refused(tmp_path, monkeypatch):
    fake_yahoo(monkeypatch, "UTC", columns=())
    with pytest.raises(ValueError, match="ajuste"):
        YahooConnector(tmp_path).fetch_ohlcv(["X"], "2024-01-01", "2025-01-01")


def test_a_cache_file_cut_by_a_crash_is_downloaded_again(tmp_path, monkeypatch):
    fake_yahoo(monkeypatch, "UTC")
    conn = YahooConnector(tmp_path)
    conn._cache_file("X", "2024-01-01", "2025-01-01").write_bytes(b"PAR1 coupe")
    assert len(conn.fetch_ohlcv(["X"], "2024-01-01", "2025-01-01")["X"]) > 200


def test_csv_with_a_declared_split_has_no_false_crash(tmp_path):
    (tmp_path / "X.csv").write_text("date,open,high,low,close,volume,split\n"
                                    "2024-01-04,25,25,25,25,1,1\n2024-01-03,25,25,25,25,1,4\n2024-01-02,100,100,100,100,1,1\n")
    df = CSVConnector(tmp_path).fetch_ohlcv(["X"], "2024-01-01", "2024-12-31")["X"]
    assert df["adj_close"].tolist() == [25.0, 25.0, 25.0]


def test_missing_or_infinite_adjusted_prices_are_reported_and_removed():
    df = make_ohlcv(np.linspace(100, 120, 60))
    df.iloc[10, df.columns.get_loc("adj_close")] = np.nan
    df.iloc[20, df.columns.get_loc("adj_close")] = np.inf
    issue = next(i for i in validate_ohlcv(df, "X").issues if i.check == "nan_values")
    assert issue.count == 2
    assert np.isfinite(clean_ohlcv(df)[0]["adj_close"]).all()


def test_holidays_are_tolerated_but_a_long_gap_is_not():
    df = make_ohlcv(np.linspace(100, 120, 520))
    holidays = df.drop(df.index[np.arange(10, 510, 28)])  # 18 jours sur 520, soit 3,5 %
    assert validate_ohlcv(holidays, "X").ok
    assert not validate_ohlcv(df.drop(df.index[200:215]), "X").ok  # 2,9 %, mais trois semaines d'affilee


def test_crypto_and_currencies_get_their_own_stress_shock():
    from aqrs.agents.market_data import guess_asset_class

    assert [guess_asset_class(s) for s in ("BTC-USD", "EURUSD=X", "^GSPC", "AAPL")] == ["crypto", "fx", "index", "equity"]


# ---------------- calculs ----------------
def test_a_ruined_strategy_stops_instead_of_flipping_sign():
    P = pd.DataFrame({"A": [100.0, 100.0, 100.0, 250.0, 100.0, 100.0]}, index=days(6))
    W = pd.DataFrame(-1.0, index=P.index, columns=P.columns)
    res = run_backtest(P, W, BacktestConfig(costs=ZERO_COST))
    assert res.ruined_at == P.index[3]
    assert res.equity.iloc[-1] == 0
    assert (res.returns.iloc[4:] == 0).all()
    assert res.metrics()["max_drawdown"] == -1.0


def test_weights_that_match_no_price_are_refused():
    P = pd.DataFrame({"A": [1.0, 2.0, 3.0]}, index=days(3))
    W = pd.DataFrame({"A": 1.0}, index=P.index + pd.Timedelta(hours=5))
    with pytest.raises(ValueError, match="commun"):
        run_backtest(P, W)


def test_a_zero_price_is_refused():
    P = pd.DataFrame({"A": [1.0, 0.0, 3.0, 3.0]}, index=days(4))
    with pytest.raises(ValueError, match="prix nul"):
        run_backtest(P, pd.DataFrame(1.0, index=P.index, columns=P.columns))


def test_a_frozen_price_does_not_empty_the_inverse_vol_portfolio(rng):
    P = pd.DataFrame({"fige": 10.0, "a": 100 * np.exp(rng.normal(0, 0.01, 200).cumsum()),
                      "b": 100 * np.exp(rng.normal(0, 0.02, 200).cumsum())}, index=days(200))
    last = inverse_vol(P).iloc[-1]
    assert last["fige"] == 0 and last.sum() == pytest.approx(1.0)


def test_missing_or_nan_risk_values_block_the_strategy():
    ok_metrics = {"max_drawdown": -0.05, "ann_vol": 0.1, "sharpe": 1.0}
    ok_risk = {"var_95_hist": 0.01, "es_975": 0.02}
    assert L.evaluate(ok_metrics, ok_risk).approved
    assert "max_drawdown" in L.evaluate({**ok_metrics, "max_drawdown": None}, ok_risk).breaches
    assert "es_975_daily" in L.evaluate(ok_metrics, {**ok_risk, "es_975": float("nan")}).breaches


def test_a_nan_stress_loss_is_not_reported_as_no_loss(rng):
    r = pd.Series(rng.normal(0, 0.01, 300), index=days(300))
    rep = R.risk_report(r, None, pd.Series({"A": np.nan}), {"A": {"asset_class": "equity", "sector": "none"}})
    assert np.isnan(rep["worst_stress_loss"])


def test_leakage_check_measures_the_real_gap():
    idx = days(100)
    assert leakage_check(idx[:50], idx[60:], 5, 5, full_index=idx).value == 10
    chk = leakage_check(idx[:58], idx[60:], 5, 5, full_index=idx)
    assert not chk.passed and chk.value == 2


def test_rolling_optimisation_that_never_works_is_an_error(panel):
    from aqrs.portfolio.optimizers import rolling_optimization_weights

    P = panel[["SYN_TECH1", "SYN_BANK1"]].iloc[:400]
    with pytest.raises(RuntimeError, match="aucune optimisation"):
        rolling_optimization_weights(P, "min_variance", 252, "M", max_weight=0.35)  # 2 x 35 % < 100 %


def test_bootstrap_works_on_a_short_series(rng):
    r = pd.Series(rng.normal(0, 0.01, 15), index=days(15))
    assert 0 <= WF.monte_carlo_bootstrap(r, n_sims=20, horizon=30)["prob_loss"] <= 1


# ---------------- paper trading ----------------
def test_paper_account_refuses_nan_orders_and_time_travel(panel):
    from aqrs.paper.broker import PaperBroker

    b = PaperBroker.open_account("t", 10_000, panel, start_index=300)
    assert b.submit("SYN_TECH1", "buy", float("nan"))["status"] == "rejected"
    assert b.cash() == 10_000
    with pytest.raises(ValueError, match="recule"):
        b.step(-5)
    with pytest.raises(ValueError, match="dehors"):
        PaperBroker.open_account("t", 10_000, panel, start_index=len(panel))


# ---------------- suivi des experiences ----------------
def test_saved_text_is_not_rewritten():
    from aqrs.research.tracker import _clean

    obj = {"detail": "Valeurs NaN, -Infinity", 1: [np.float64("nan"), np.int64(3), float("inf")], "a": np.array([1.0, np.nan])}
    out = _clean(obj)
    assert out == {"detail": "Valeurs NaN, -Infinity", "1": [None, 3, None], "a": [1.0, None]}
    json.dumps(out, allow_nan=False)


def test_ai_usage_with_a_cut_line_is_still_readable(tmp_path, monkeypatch):
    from aqrs.ai import usage

    monkeypatch.setattr(usage, "_path", lambda: tmp_path / "u.jsonl")
    usage.record("a", "m", "p", True)
    with open(tmp_path / "u.jsonl", "a", encoding="utf-8") as fh:
        fh.write('{"ts": "20\n')
    assert usage.summary()["by_agent"] == {"a": 1}


@pytest.fixture
def short_request():
    from aqrs.research.workflow import ResearchRequest

    return ResearchRequest(question="Une question de test", strategy="buy_and_hold", walk_forward=False, robustness=False,
                           universe=["SYN_TECH1", "SYN_BANK1", "SYN_UTIL1", "SYN_DLST"])


def test_killswitch_during_a_run_keeps_the_partial_experiment(short_request, monkeypatch):
    from aqrs.agents.researchers import QuantResearchAgent
    from aqrs.research import tracker
    from aqrs.research.workflow import run_research

    original = QuantResearchAgent.statistical_profile

    def engage_then_continue(self, *args):
        out = original(self, *args)
        killswitch.engage("pendant l'experience")
        return out

    monkeypatch.setattr(QuantResearchAgent, "statistical_profile", engage_then_continue)
    exp = run_research(short_request)["experiment"]
    assert exp["status"] == "failed" and "arret d'urgence" in exp["conclusion"]
    saved = tracker.get_experiment(exp["id"])
    assert saved["status"] == "failed" and saved["params"]["errors"]


def test_results_are_saved_even_if_the_report_cannot_be_written(short_request, monkeypatch):
    from aqrs.research import tracker, workflow

    def disk_full(*args):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(workflow, "write_report", disk_full)
    exp = workflow.run_research(short_request)["experiment"]
    saved = tracker.get_experiment(exp["id"])
    assert saved["metrics_oos"]["sharpe"] is not None
    assert any("Rapport non ecrit" in e for e in saved["params"]["errors"])
