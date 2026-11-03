"""Application FastAPI d'AQRS. Lancement : uv run uvicorn aqrs.api.app:app --port 8100"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .. import __version__
from ..core.audit import audit
from ..core.config import load_yaml
from ..core.killswitch import KillSwitchEngaged
from ..core.repro import hash_obj
from ..core.settings import get_settings
from ..db.session import init_db
from .routers import agents, market, portfolio, research, system


@asynccontextmanager
async def lifespan(_app: FastAPI):
    info = init_db()
    # Journalise l'empreinte des limites de risque au demarrage : toute modification est tracee.
    audit("system.start", actor="system", details={"db": info, "risk_limits_hash": hash_obj(load_yaml("risk_limits.yaml"))[:16]})
    yield


app = FastAPI(title="AQRS - Autonomous Quant Research System", version=__version__, lifespan=lifespan,
              description="API du laboratoire de recherche quantitative. Aucune execution reelle d'ordres.")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins.split(","), allow_methods=["*"],
                   allow_headers=["*"])


_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def _same_origin_only(request: Request, call_next):
    """Refuse les requetes qui modifient l'etat quand elles viennent d'une autre origine (defense CSRF).

    Sans en-tete Origin (curl, CLI, tests), la requete passe : seul un navigateur ajoute Origin, et c'est
    lui qu'une page malveillante utiliserait. Origines admises : celles de AQRS_CORS_ORIGINS et l'API elle-meme.
    """
    origin = request.headers.get("origin")
    if request.method in _UNSAFE_METHODS and origin:
        allowed = {o.strip().rstrip("/") for o in get_settings().cors_origins.split(",") if o.strip()}
        host = request.headers.get("host", "")
        allowed |= {f"http://{host}", f"https://{host}"}
        if origin.rstrip("/") not in allowed:
            audit("api.origin_refused", actor="system", details={"origin": origin, "path": request.url.path})
            return JSONResponse(status_code=403, content={"detail": f"Origine refusee : {origin}"})
    return await call_next(request)


@app.exception_handler(KillSwitchEngaged)
async def _ks(_req: Request, exc: KillSwitchEngaged):
    return JSONResponse(status_code=423, content={"detail": str(exc)})


@app.exception_handler(PermissionError)
async def _perm(_req: Request, exc: PermissionError):
    return JSONResponse(status_code=403, content={"detail": str(exc)})


@app.get("/health")
def health():
    return {"status": "ok", "version": __version__}


for r in (system.router, market.router, research.router, portfolio.router, agents.router):
    app.include_router(r)
