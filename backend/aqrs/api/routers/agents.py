"""Agents (etat, evenements) et gestion des modeles IA locaux."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ...agents.base import AGENT_INFO, BOARD
from ...ai import usage
from ...ai.registry import get_registry
from ...ai.router import get_router
from ...core.audit import audit
from ...core.config import load_yaml
from .. import jobs
from ..serialize import clean

router = APIRouter(prefix="/api", tags=["agents"])


@router.get("/agents")
def agents():
    reg = get_registry()
    perms = load_yaml("agents.yaml")
    rt = get_router()
    snap = BOARD.snapshot()
    for a in snap:
        a["model_chain"] = reg.agent_chains.get(a["agent"], ["none"])
        a["permissions"] = perms.get(a["agent"], [])
        a["quarantined"] = [k for k in a["model_chain"] if rt._in_quarantine(k)]
    return {"agents": snap, "events": list(reversed(BOARD.events[-150:]))}


@router.get("/models")
def models(probe: bool = False):
    reg = get_registry()
    pr = reg.probe(force=probe) if probe or not reg.last_probe else reg.last_probe
    return clean({"registry": reg.as_dict(), "probe": pr, "usage": usage.summary(), "recent_calls": list(reversed(usage.read(50))),
                  "quarantine": {k: v for k, v in get_router().quarantine.items()}})


class ChainUpdate(BaseModel):
    agent: str
    chain: list[str] = Field(min_length=1)


@router.post("/models/assign")
def assign(body: ChainUpdate):
    if body.agent not in AGENT_INFO:
        raise HTTPException(404, "agent inconnu")
    try:
        get_registry().set_agent_chain(body.agent, body.chain)
    except KeyError as exc:
        raise HTTPException(422, str(exc)) from exc
    audit("models.assign", actor="human", details=body.model_dump())
    return {"agent": body.agent, "chain": get_registry().agent_chains[body.agent],
            "note": "Affectation en memoire (session) ; pour la rendre permanente, modifier config/models.yaml."}


class TestCall(BaseModel):
    model: str = "qwen3.5-2b"
    prompt: str = "En une phrase, qu'est-ce qu'un ratio de Sharpe ?"


def _test_call(body: TestCall) -> dict:
    from pydantic import BaseModel as BM

    class Answer(BM):
        answer: str

    reg = get_registry()
    reg.agent_chains["_test"] = [body.model]
    res = get_router().structured("_test", "Tu es un assistant de finance quantitative. Francais, concis.", body.prompt, Answer,
                                  lambda: Answer(answer="(mode sans IA : aucune reponse generee)"), timeout_s=300)
    return {"model": res.model, "used_llm": res.used_llm, "latency_s": round(res.latency_ms / 1000, 1),
            "tokens_in": res.tokens_in, "tokens_out": res.tokens_out, "answer": res.output.model_dump()["answer"],
            "attempts": res.attempts}


@router.post("/models/test")
def test_model(body: TestCall):
    if body.model not in get_registry().models:
        raise HTTPException(404, "modele inconnu")
    return {"job_id": jobs.submit("model_test", _test_call, body, label=f"test {body.model}")}
