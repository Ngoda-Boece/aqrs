"""Tests d'integration : workflow complet, veto, kill-switch, IA (repli), permissions, paper trading, API."""
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from aqrs.agents.base import Agent, PermissionDenied
from aqrs.ai.providers import LLMResponse, ProviderError
from aqrs.ai.registry import ModelRegistry
from aqrs.ai.router import ModelRouter
from aqrs.core import killswitch
from aqrs.core.audit import verify_chain
from aqrs.paper.broker import LiveBrokerDisabled, PaperBroker
from aqrs.research.workflow import ResearchRequest, run_research


@pytest.fixture(scope="module")
def momentum_run():
    return run_research(ResearchRequest(question="Le momentum en serie temporelle est-il rentable ?", strategy="ts_momentum"))


def test_workflow_runs_13_steps(momentum_run):
    e = momentum_run["experiment"]
    assert e["status"] in ("completed", "vetoed")
    assert [s["n"] for s in e["steps"]] == list(range(1, 14))
    assert e["data_hash"] and e["result_hash"] and e["conclusion"]
    assert e["metrics_is"]["end"] < "2021-01-01" <= e["metrics_oos"]["start"]
    assert "reproducibility" in [c["check"] for c in e["compliance"]["checks"]]
    assert e["report_path"].endswith(".html")


def test_experiment_is_reproducible(momentum_run):
    again = run_research(ResearchRequest(question="Le momentum en serie temporelle est-il rentable ?", strategy="ts_momentum"))
    assert again["experiment"]["result_hash"] == momentum_run["experiment"]["result_hash"]
    assert again["experiment"]["data_hash"] == momentum_run["experiment"]["data_hash"]


def test_cheating_strategy_is_vetoed_by_compliance():
    e = run_research(ResearchRequest(question="Piege : lecture du futur", strategy="lookahead_cheat", walk_forward=False,
                                     robustness=False))["experiment"]
    assert e["status"] == "vetoed"
    assert "lookahead_truncation" in e["compliance"]["blocking"]


def test_risk_manager_blocks_concentrated_pair():
    e = run_research(ResearchRequest(question="Paire cointegree a pleine taille", strategy="pairs_trading",
                                     strategy_params={"gross": 1.0}, walk_forward=False, robustness=False))["experiment"]
    assert e["status"] == "vetoed"
    assert "max_single_weight" in e["risk"]["decision"]["breaches"]


def test_invalid_split_fails_cleanly():
    e = run_research(ResearchRequest(question="Date de separation hors periode", strategy="ts_momentum", split_date="2030-01-01",
                                     walk_forward=False))["experiment"]
    assert e["status"] == "failed" and e["errors"]


def test_killswitch_blocks_workflow_and_orders(panel):
    killswitch.engage("test")
    with pytest.raises(killswitch.KillSwitchEngaged):
        run_research(ResearchRequest(question="doit etre refuse", strategy="ts_momentum"))
    with pytest.raises(PermissionError):
        killswitch.release(actor="quant")  # un agent ne peut pas relacher l'arret d'urgence
    killswitch.release("human")
    assert not killswitch.is_engaged()


def test_live_broker_is_disabled():
    with pytest.raises(PermissionError):
        LiveBrokerDisabled()


def test_paper_broker_orders_and_limits(panel):
    P = panel[["SYN_UTIL1", "SYN_ETF_BOND"]]
    b = PaperBroker.open_account("test", 100_000, P, start_index=2000)
    o = b.submit("SYN_UTIL1", "buy", 100)
    assert o["status"] == "filled" and o["fill_price"] > P["SYN_UTIL1"].iloc[2000]  # paie le demi-spread
    big = b.submit("SYN_UTIL1", "buy", 1e7)
    assert big["status"] == "rejected" and "limite" in big["reason"]
    killswitch.engage("test")
    assert b.submit("SYN_ETF_BOND", "buy", 10)["status"] == "rejected"
    killswitch.release("human")
    eq = b.step(5)
    assert eq["positions"]["SYN_UTIL1"]["quantity"] == 100
    assert eq["equity"] == pytest.approx(eq["cash"] + eq["market_value"])


def test_paper_simulation_trades_and_tracks_pnl(panel):
    from aqrs.paper.broker import account_history
    from aqrs.paper.simulation import run_paper_simulation

    P = panel[["SYN_UTIL1", "SYN_ETF_BOND", "SYN_ETF_GOLD", "SYN_EURUSD"]]
    sim = run_paper_simulation(P, "risk_parity", "2024-01-02", initial_cash=200_000)
    h = account_history(sim["account_id"])
    assert sum(o["status"] == "filled" for o in h["orders"]) >= 4
    assert sim["final"]["gross_exposure"] > 0.5 * sim["final"]["equity"]
    assert sim["final"]["equity"] != 200_000


def test_audit_chain_intact():
    ok, n = verify_chain()
    assert ok and n > 0


# ---------- IA : routage et repli ----------
class Out(BaseModel):
    value: str


class FailingProvider:
    kind, name, base_url = "fake", "fake", ""

    def list_models(self):
        return [{"name": "m1"}, {"name": "m2"}]

    def chat(self, model, messages, **kw):
        if model == "m1":
            raise ProviderError("timeout simule")
        return LLMResponse(text='{"value": "pas du json"', model=model, provider="fake")


class GoodProvider(FailingProvider):
    def chat(self, model, messages, **kw):
        return LLMResponse(text='<think>...</think>{"value": "ok"}', model=model, provider="fake", tokens_in=10, tokens_out=3)


def _registry(provider):
    cfg = {"providers": {"fake": {"kind": "null"}, "none": {"kind": "null"}},
           "models": {"m1": {"provider": "fake", "name": "m1"}, "m2": {"provider": "fake", "name": "m2"},
                      "none": {"provider": "none", "name": "deterministic-templates"}},
           "agents": {"quant": ["m1", "m2", "none"]}}
    reg = ModelRegistry(cfg)
    reg.providers["fake"] = provider
    return reg


def test_router_falls_back_to_deterministic_mode(monkeypatch):
    monkeypatch.setattr("aqrs.core.settings.get_settings", lambda: type("S", (), {"ai_mode": "auto", "data_dir": __import__("pathlib").Path(__import__("os").environ["AQRS_DATA_DIR"])})())
    from aqrs.ai import router as router_mod

    monkeypatch.setattr(router_mod, "get_settings", lambda: type("S", (), {"ai_mode": "auto"})())
    r = ModelRouter(_registry(FailingProvider()))
    res = r.structured("quant", "sys", "prompt", Out, lambda: Out(value="gabarit"))
    assert res.model == "none" and res.output.value == "gabarit" and not res.used_llm
    assert [a["model"] for a in res.attempts] == ["m1", "m2", "none"]
    assert r._in_quarantine("m1") and r._in_quarantine("m2")


def test_router_parses_valid_json_and_strips_thinking(monkeypatch):
    from aqrs.ai import router as router_mod

    monkeypatch.setattr(router_mod, "get_settings", lambda: type("S", (), {"ai_mode": "auto"})())
    res = ModelRouter(_registry(GoodProvider())).structured("quant", "s", "p", Out, lambda: Out(value="x"))
    assert res.used_llm and res.output.value == "ok" and res.model == "m1"


def test_no_ai_mode_never_calls_llm():
    res = ModelRouter(_registry(GoodProvider())).structured("quant", "s", "p", Out, lambda: Out(value="sans IA"))
    assert res.model == "none"  # AQRS_AI_MODE=none dans les tests


def test_agent_permissions_enforced():
    class Rogue(Agent):
        name = "technical"

    with pytest.raises(PermissionDenied):
        Rogue().tool("risk.veto", lambda: None)


# ---------- API ----------
@pytest.fixture(scope="module")
def client():
    from aqrs.api.app import app

    with TestClient(app) as c:
        yield c


def test_api_health_and_status(client):
    assert client.get("/health").json()["status"] == "ok"
    st = client.get("/api/system/status").json()
    assert st["live_trading"] is False and st["audit"]["intact"]


def test_api_market_and_backtest(client):
    ov = client.get("/api/market/overview").json()
    assert ov["synthetic"] and len(ov["assets"]) == 18
    bt = client.post("/api/backtest", json={"strategy": "ts_momentum"}).json()
    assert "out_of_sample" in bt["metrics"] and bt["equity"]
    assert client.post("/api/backtest", json={"strategy": "ts_momentum", "execution_lag": 0}).status_code == 422


def test_api_portfolio_and_risk(client):
    opt = client.post("/api/portfolio/optimize", json={}).json()
    assert abs(sum(opt["methods"]["risk_parity"]["weights"].values()) - 1) < 1e-6
    rk = client.post("/api/risk/evaluate", json={"weights": {"SYN_TECH1": 0.9, "SYN_ETF_BOND": 0.1}}).json()
    assert rk["decision"]["approved"] is False  # concentration 90 % > 35 %


def test_api_killswitch_and_live_endpoint(client):
    assert client.post("/api/system/killswitch/engage", json={"reason": "test"}).json()["engaged"]
    assert client.post("/api/research", json={"question": "doit etre refuse", "strategy": "ts_momentum"}).status_code == 423
    assert client.post("/api/system/killswitch/release", json={"confirm": True}).json()["engaged"] is False
    assert client.post("/api/paper/live").status_code == 403


def test_api_killswitch_release_resists_cross_site_requests(client):
    """Regression CSRF : une page web d'une autre origine ne doit pas pouvoir relacher l'arret d'urgence."""
    url = "/api/system/killswitch/release"
    client.post("/api/system/killswitch/engage", json={"reason": "test csrf"})
    # Formulaire HTML "simple" (sans corps JSON) : refuse
    form = client.post(url, content=b"", headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert form.status_code == 422
    assert client.post(url, json={"confirm": False}).status_code == 422
    # JSON envoye depuis une origine etrangere : refuse
    evil = client.post(url, json={"confirm": True}, headers={"Origin": "https://site-quelconque.example"})
    assert evil.status_code == 403
    assert client.get("/api/system/status").json()["killswitch"]["engaged"] is True
    # Depuis l'interface AQRS (origine autorisee) : accepte
    ok = client.post(url, json={"confirm": True}, headers={"Origin": "http://127.0.0.1:3100"})
    assert ok.status_code == 200 and ok.json()["engaged"] is False


def test_api_experiments_listing(client, momentum_run):
    exps = client.get("/api/experiments").json()["experiments"]
    assert any(x["id"] == momentum_run["experiment"]["id"] for x in exps)
    one = client.get(f"/api/experiments/{momentum_run['experiment']['id']}").json()
    assert one["equity_curve"]
    assert client.get(f"/api/reports/{momentum_run['experiment']['id']}.html").status_code == 200
    assert client.get("/api/reports/..%2F..%2Fsecret.html").status_code == 404
