"""Configuration des tests : base SQLite et dossier de donnees temporaires, aucun service externe requis.

Les variables sont fixees AVANT tout import d'aqrs (les parametres sont mis en cache)."""
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="aqrs_tests_")
os.environ["AQRS_DATA_DIR"] = _TMP
os.environ["AQRS_REPORTS_DIR"] = os.path.join(_TMP, "reports")
os.environ["AQRS_DATABASE_URL"] = f"sqlite:///{_TMP.replace(os.sep, '/')}/test.db"
os.environ["AQRS_REDIS_URL"] = ""
os.environ["AQRS_MLFLOW_URI"] = ""
os.environ["AQRS_AI_MODE"] = "none"
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402


@pytest.fixture(scope="session")
def market():
    from aqrs.data.connectors import cached_market

    return cached_market(42)


@pytest.fixture(scope="session")
def panel(market):
    return market.close_panel()


@pytest.fixture
def rng():
    return np.random.default_rng(0)


@pytest.fixture(autouse=True)
def _release_killswitch():
    from aqrs.core import killswitch

    yield
    if killswitch.is_engaged():
        killswitch.release("human")


def make_ohlcv(close: np.ndarray, start: str = "2020-01-01") -> pd.DataFrame:
    idx = pd.bdate_range(start, periods=len(close), tz="UTC", name="ts")
    c = pd.Series(close, idx)
    return pd.DataFrame({"open": c.shift(1).fillna(c.iloc[0]), "high": np.maximum(c, c.shift(1).fillna(c.iloc[0])) * 1.001,
                         "low": np.minimum(c, c.shift(1).fillna(c.iloc[0])) * 0.999, "close": c, "adj_close": c,
                         "volume": 1000.0, "dividend": 0.0, "split": 1.0, "source": "TEST"})
