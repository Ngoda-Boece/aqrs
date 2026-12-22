"""Suivi des experiences : base relationnelle (table experiments) + MLflow (parametres, metriques, artefacts).

Si le serveur MLflow est indisponible, on bascule sur un stockage MLflow local (dossier var/mlruns) ;
si MLflow echoue completement, l'experience reste enregistree en base (mode degrade journalise).
"""
from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select

from ..core.logs import get_logger
from ..core.settings import get_settings
from ..db.models import Experiment
from ..db.session import init_db, session_scope

log = get_logger("research.tracker")


def _clean(obj):
    """Rend un objet serialisable JSON (NaN/inf -> None, types numpy -> Python)."""
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    if hasattr(obj, "tolist"):  # scalaire ou tableau numpy
        return _clean(obj.tolist())
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    return obj if obj is None or isinstance(obj, (str, int)) else str(obj)


def _mlflow_uri() -> str:
    s = get_settings()
    if s.mlflow_uri:
        try:
            import httpx

            if httpx.get(s.mlflow_uri.rstrip("/") + "/health", timeout=2).status_code == 200:
                return s.mlflow_uri
            log.warning("MLflow %s ne repond pas : repli sur le stockage local", s.mlflow_uri)
        except Exception:
            log.warning("MLflow %s injoignable : repli sur le stockage local", s.mlflow_uri)
    # MLflow 3 refuse le stockage "fichier" : repli sur une base SQLite locale.
    return f"sqlite:///{(s.data_dir / 'mlflow.db').resolve().as_posix()}"


def log_to_mlflow(exp: dict, artifacts: list[Path]) -> tuple[str | None, str]:
    import os
    import sys

    os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
    # MLflow ecrit un emoji dans la console : sous Windows (cp1252) cela leve une erreur d'encodage.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
        except Exception:
            pass
    try:
        import mlflow

        uri = _mlflow_uri()
        mlflow.set_tracking_uri(uri)
        mlflow.set_experiment("AQRS")
        with mlflow.start_run(run_name=exp["name"][:200]) as run:
            mlflow.set_tags({"aqrs.experiment_id": exp["id"], "data_source": exp["data_source"],
                             "data_hash": exp["data_hash"][:16], "code_version": exp["code_version"],
                             "status": exp["status"], "synthetic": str(exp["data_source"] == "synthetic")})
            flat = {k: (json.dumps(v) if not isinstance(v, (int, float, str)) else v) for k, v in exp["params"].items()}
            mlflow.log_params({k: str(v)[:500] for k, v in flat.items()})
            for prefix, d in (("is", exp["metrics_is"]), ("oos", exp["metrics_oos"])):
                for k, v in d.items():
                    if isinstance(v, (int, float)) and v is not None and math.isfinite(v):
                        mlflow.log_metric(f"{prefix}_{k}", float(v))
            for a in artifacts:
                if a.exists():
                    mlflow.log_artifact(str(a))
            return run.info.run_id, uri
    except Exception as exc:
        log.warning("Journalisation MLflow impossible : %s", exc)
        return None, "indisponible"


def save_experiment(exp: dict) -> None:
    init_db()
    exp = _clean(exp)
    with session_scope() as s:
        row = s.get(Experiment, exp["id"]) or Experiment(id=exp["id"])
        for k, v in exp.items():
            if k in ("id", "created_at"):
                continue
            if hasattr(row, k):
                setattr(row, k, v)
        if not row.created_at:
            row.created_at = datetime.now(UTC)
        s.merge(row)


def list_experiments(limit: int = 200) -> list[dict]:
    init_db()
    with session_scope() as s:
        rows = s.execute(select(Experiment).order_by(Experiment.created_at.desc()).limit(limit)).scalars().all()
        return [{c.name: getattr(r, c.name) for c in Experiment.__table__.columns} for r in rows]


def get_experiment(exp_id: str) -> dict | None:
    init_db()
    with session_scope() as s:
        r = s.get(Experiment, exp_id)
        return {c.name: getattr(r, c.name) for c in Experiment.__table__.columns} if r else None
