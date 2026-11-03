"""Interface en ligne de commande : uv run aqrs --help"""
from __future__ import annotations

import json
import sys

import typer

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")  # type: ignore[attr-defined]
    except Exception:
        pass

app = typer.Typer(help="AQRS - Autonomous Quant Research System (aucune execution reelle d'ordres)")
models_app = typer.Typer(help="Modeles IA locaux")
ks_app = typer.Typer(help="Arret d'urgence")
db_app = typer.Typer(help="Base de donnees")
app.add_typer(models_app, name="models")
app.add_typer(ks_app, name="killswitch")
app.add_typer(db_app, name="db")


@app.command()
def demo(llm: bool = typer.Option(False, help="Utiliser les LLM locaux pour les commentaires"),
         quick: bool = typer.Option(False, help="Version courte")):
    """Lance la demonstration complete (donnees synthetiques) et ecrit demo/outputs/."""
    from .demo import run_demo

    res = run_demo(use_llm=llm, quick=quick)
    typer.echo(json.dumps({"fingerprint": res["manifest"]["fingerprint"], "duration_s": res["summary"]["duration_s"]}, indent=2))


@app.command()
def research(question: str, strategy: str = typer.Option(None), llm: bool = False, source: str = "synthetic",
             split: str = "2021-01-01"):
    """Lance une recherche complete (13 etapes)."""
    from .research.workflow import ResearchRequest, run_research

    e = run_research(ResearchRequest(question=question, strategy=strategy, use_llm=llm, source=source, split_date=split))["experiment"]
    typer.echo(f"{e['id']} [{e['status']}] {e['conclusion']}\nRapport : {e.get('report_path')}")


@app.command()
def serve(port: int = 8100, reload: bool = False):
    """Demarre l'API (http://127.0.0.1:8100/docs)."""
    import uvicorn

    # keep-alive > celui du relais Node (sinon ECONNRESET intermittents)
    uvicorn.run("aqrs.api.app:app", host="127.0.0.1", port=port, reload=reload, timeout_keep_alive=65)


@models_app.command("probe")
def probe():
    """Detecte les modeles reellement disponibles (Ollama, LM Studio). Aucun telechargement."""
    from .ai.registry import get_registry

    reg = get_registry()
    out = reg.probe(force=True)
    for p, v in out.items():
        typer.echo(f"[{p}] {'OK' if v['reachable'] else 'INJOIGNABLE'} {v['base_url']} {v.get('version') or ''} {v.get('error') or ''}")
        for mm in v["models"]:
            typer.echo(f"    - {mm['name']}")
        if v.get("undeclared"):
            typer.echo(f"    presents mais non declares dans config/models.yaml : {v['undeclared']}")
    typer.echo("\nAffectation des agents :")
    for a, chain in reg.agent_chains.items():
        typer.echo(f"  {a:13s} " + " -> ".join(f"{c}{'' if reg.models[c].available else ' (indispo)'}" for c in chain))


@ks_app.command("engage")
def ks_engage(reason: str = "Arret manuel (CLI)"):
    from .core import killswitch

    typer.echo(killswitch.engage(reason))


@ks_app.command("release")
def ks_release():
    from .core import killswitch

    typer.echo(killswitch.release("human"))


@ks_app.command("status")
def ks_status():
    from .core import killswitch

    typer.echo(killswitch.status())


@db_app.command("init")
def db_init():
    from .db.session import init_db

    typer.echo(init_db())


@app.command("audit-verify")
def audit_verify():
    """Verifie l'integrite de la piste d'audit chainee."""
    from .core.audit import verify_chain

    ok, n = verify_chain()
    typer.echo(f"Piste d'audit {'INTACTE' if ok else 'ALTEREE'} ({n} enregistrements verifies)")
    raise typer.Exit(0 if ok else 1)


if __name__ == "__main__":
    app()
