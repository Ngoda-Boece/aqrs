"""Generation des rapports de recherche (Markdown + HTML autonome avec graphiques Plotly)."""
from __future__ import annotations

import html
import math
from pathlib import Path

import markdown as md
import pandas as pd
import plotly.graph_objects as go

PCT = {"total_return", "cagr", "ann_vol", "max_drawdown", "win_rate", "var_95", "es_975", "annual_cost_drag",
       "bench_cagr", "bench_alpha_ann", "bench_tracking_error", "var_95_hist", "var_99_hist", "var_95_param", "var_99_cornish_fisher", "worst_stress_loss"}
LABELS = {"total_return": "Rendement total", "cagr": "CAGR", "ann_vol": "Volatilite annualisee", "sharpe": "Sharpe",
          "sortino": "Sortino", "calmar": "Calmar", "max_drawdown": "Drawdown max", "max_dd_duration": "Duree DD max (j)",
          "win_rate": "Taux de reussite", "profit_factor": "Profit factor", "var_95": "VaR 95 % (1 j)",
          "es_975": "ES 97,5 % (1 j)", "annual_turnover": "Rotation annuelle (x)", "annual_cost_drag": "Cout annuel",
          "bench_beta": "Beta vs benchmark", "bench_alpha_ann": "Alpha annualise", "bench_information_ratio": "Ratio d'information",
          "bench_cagr": "CAGR benchmark", "bench_sharpe": "Sharpe benchmark"}


def fmt(k: str, v) -> str:
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "n/d"
    if isinstance(v, bool):
        return "oui" if v else "non"
    if isinstance(v, (int, float)):
        return f"{v:.2%}" if k in PCT else f"{v:,.3f}" if abs(v) < 1000 else f"{v:,.0f}"
    return str(v)


def metrics_table(is_m: dict, oos_m: dict) -> str:
    keys = [k for k in LABELS if k in oos_m or k in is_m]
    lines = ["| Metrique | In-sample | Out-of-sample |", "|---|---:|---:|"]
    lines += [f"| {LABELS[k]} | {fmt(k, is_m.get(k))} | {fmt(k, oos_m.get(k))} |" for k in keys]
    return "\n".join(lines)


def equity_figure(strategy: pd.Series, benchmark: pd.Series | None, split: str, synthetic: bool) -> go.Figure:
    eq = (1 + strategy.fillna(0)).cumprod()
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=eq.index, y=eq, name="Strategie (nette de couts)", line={"color": "#d9a441", "width": 2}))
    if benchmark is not None:
        be = (1 + benchmark.reindex(eq.index).fillna(0)).cumprod()
        fig.add_trace(go.Scatter(x=be.index, y=be, name="Benchmark", line={"color": "#7d8aa0", "width": 1.4, "dash": "dot"}))
    fig.add_vline(x=pd.Timestamp(split, tz="UTC"), line={"color": "#e5484d", "dash": "dash"})
    fig.add_annotation(x=pd.Timestamp(split, tz="UTC"), y=1, yref="paper", text="debut hors echantillon", showarrow=False,
                       font={"color": "#e5484d"}, xanchor="left")
    title = "Courbe de capital simulee" + (" - DONNEES SYNTHETIQUES" if synthetic else "")
    fig.update_layout(title=title, template="plotly_dark", paper_bgcolor="#0f1216", plot_bgcolor="#0f1216",
                      height=420, margin={"l": 40, "r": 20, "t": 50, "b": 40}, legend={"orientation": "h"})
    if synthetic:
        fig.add_annotation(text="SIMULATION - DONNEES SYNTHETIQUES", x=0.5, y=0.5, xref="paper", yref="paper",
                           showarrow=False, font={"size": 34, "color": "rgba(255,255,255,0.06)"})
    return fig


def drawdown_figure(strategy: pd.Series) -> go.Figure:
    eq = (1 + strategy.fillna(0)).cumprod()
    dd = eq / eq.cummax() - 1
    fig = go.Figure(go.Scatter(x=dd.index, y=dd, fill="tozeroy", line={"color": "#e5484d", "width": 1}, name="Drawdown"))
    fig.update_layout(title="Drawdown", template="plotly_dark", paper_bgcolor="#0f1216", plot_bgcolor="#0f1216",
                      height=260, margin={"l": 40, "r": 20, "t": 40, "b": 30}, yaxis={"tickformat": ".0%"})
    return fig


def build_markdown(exp: dict) -> str:
    p = exp["params"]
    synthetic = exp["data_source"] == "synthetic"
    risk = exp.get("risk", {})
    comp = exp.get("compliance", {})
    lines = [f"# Rapport de recherche - {exp['name']}", ""]
    if synthetic:
        lines += ["> **Simulation sur DONNEES SYNTHETIQUES.** Ces resultats ne sont pas des performances reelles "
                  "et ne constituent pas un conseil en investissement.", ""]
    else:
        lines += ["> **Backtest historique simule.** Les performances passees simulees ne prejugent pas des "
                  "performances futures ; ce n'est pas un conseil en investissement.", ""]
    lines += [f"- **Identifiant** : `{exp['id']}`", f"- **Date** : {exp.get('created_at', '')}",
              f"- **Statut** : **{exp['status']}**", f"- **Source des donnees** : {exp['data_source']} "
              f"(empreinte `{exp['data_hash'][:16]}`)", f"- **Version du code** : `{exp['code_version']}`",
              f"- **Graine** : {exp['seed']}", ""]
    lines += ["## 1. Question", exp["question"], "", "## 2. Hypothese", f"**H1** : {exp['hypothesis']}", "",
              f"**H0** : {p.get('null_hypothesis', '')}", "", f"Critere de succes : {p.get('success_criterion', '')}", ""]
    lines += ["## 3-4. Donnees et validation",
              f"Univers : {', '.join(p.get('universe', []))} ; periode {p.get('start')} -> {p.get('end')} ; "
              f"separation in/out-of-sample au **{p.get('split_date')}**.", ""]
    if p.get("errors"):
        lines += ["> **Incidents pendant l'experience**", ">", *(f"> - {e}" for e in p["errors"]), ""]
    if p.get("data_cleaning"):
        lines += ["Nettoyage applique : " + " ; ".join(f"{s} ({', '.join(a)})" for s, a in p["data_cleaning"].items()) + ".", ""]
    q = p.get("data_quality", {})
    if q:
        lines += ["| Actif | Score qualite | Lignes |", "|---|---:|---:|"]
        lines += [f"| {s} | {v['score']:.0f} | {v['rows']} |" for s, v in q.items()]
        lines.append("")
    lines += ["## 5-8. Modele, entrainement, validation",
              f"Strategie : `{p.get('strategy')}` ; parametres : `{p.get('strategy_params')}`.", ""]
    wf = p.get("walk_forward")
    if wf:
        lines += [f"Walk-forward : {wf['n_combinations']} combinaisons testees, Sharpe moyen d'entrainement "
                  f"{wf['is_mean']:.2f} contre {wf['oos_mean']:.2f} en test ; Sharpe OOS walk-forward "
                  f"{fmt('sharpe', wf['oos_sharpe'])} ; Deflated Sharpe Ratio {wf['dsr']:.2f}.", ""]
    prof = p.get("statistical_profile")
    if prof and "cointegration" in prof:
        c = prof["cointegration"]
        lines += [f"Cointegration (Engle-Granger) : p = {c['p_value']:.2e}, ratio de couverture {c['hedge_ratio']:.3f}, "
                  f"demi-vie {c['half_life_days']:.1f} jours.", ""]
    lines += ["## 9. Backtest (net de couts)", metrics_table(exp["metrics_is"], exp["metrics_oos"]), ""]
    sig = p.get("significance", {})
    if sig:
        nw, bs = sig["newey_west"], sig["bootstrap_sharpe"]
        lines += [f"Significativite (hors echantillon) : t de Newey-West = {nw['t_stat']:.2f} (p = {nw['p_value']:.3f}) ; "
                  f"IC 95 % du Sharpe par bootstrap [{bs['ci_low']:.2f} ; {bs['ci_high']:.2f}] ; "
                  f"Probabilistic Sharpe Ratio {sig['psr']:.2f}.", ""]
    cs = p.get("cost_sensitivity")
    if cs:
        lines += ["## 10. Couts de transaction", f"Modele de couts : `{p.get('costs')}`.", "",
                  "| Multiplicateur de couts | pb par transaction | Sharpe | CAGR |", "|---:|---:|---:|---:|"]
        lines += [f"| x{r['cost_multiplier']} | {r['total_bps_per_side']:.1f} | {r['sharpe']:.2f} | {r['cagr']:.2%} |" for r in cs]
        lines.append("")
    dec = risk.get("decision", {})
    lines += ["## 11. Analyse de risque (Risk Manager independant)", f"**Decision : {dec.get('summary', 'n/d')}**", "",
              "| Limite | Valeur | Seuil | Depassee |", "|---|---:|---:|:---:|"]
    for c in dec.get("checks", []):
        lines.append(f"| {c['limit']} | {fmt('', c['value'])} | {c['comparison']} {c['threshold']} | {'OUI' if c['breached'] else 'non'} |")
    rr = risk.get("report", {})
    if rr.get("stress"):
        lines += ["", "Scenarios de stress (chocs instantanes hypothetiques) :", "", "| Scenario | Impact |", "|---|---:|"]
        lines += [f"| {s['scenario']} | {s['portfolio_return']:.2%} |" for s in rr["stress"]]
    op = risk.get("opinion", {})
    if op:
        lines += ["", f"Avis consultatif ({risk.get('opinion_model', 'none')}) : {op.get('opinion', '')}"]
    lines += ["", "## 12. Robustesse et conformite"]
    rb = p.get("robustness", {})
    if rb.get("random_benchmark"):
        r_ = rb["random_benchmark"]
        lines.append(f"- Strategies aleatoires de meme rotation : Sharpe moyen {r_['random_mean']:.2f}, "
                     f"95e centile {r_['random_p95']:.2f}, p-value empirique {r_['empirical_p_value']:.2f}.")
    if rb.get("monte_carlo"):
        mc = rb["monte_carlo"]
        lines.append(f"- Bootstrap Monte Carlo a 1 an : probabilite de perte {mc['prob_loss']:.0%}, drawdown median "
                     f"{mc['max_dd_quantiles']['0.5']:.1%}, drawdown 5 % pire {mc['max_dd_quantiles']['0.05']:.1%}.")
    if rb.get("subperiods"):
        lines.append("- Sous-periodes annuelles : " + ", ".join(f"{s['period']} {s['sharpe']:+.2f}" for s in rb["subperiods"]))
    lines += ["", "| Controle | Resultat | Gravite | Detail |", "|---|:---:|---|---|"]
    for c in comp.get("checks", []):
        lines.append(f"| {c['check']} | {'OK' if c['passed'] else 'ECHEC'} | {c['severity']} | {c['detail']} |")
    lines += ["", "## 13. Conclusion", exp.get("conclusion", ""), ""]
    cm = p.get("commentary")
    if cm:
        lines += [f"### Commentaire ({p.get('commentary_model', 'none')})", cm.get("summary", ""), "", "Reserves :"]
        lines += [f"- {x}" for x in cm.get("caveats", [])]
        lines += ["", "Pistes :"] + [f"- {x}" for x in cm.get("next_steps", [])]
    lines += ["", "## Agents et modeles utilises", "", "| Etape | Agent | Modele |", "|---|---|---|"]
    lines += [f"| {s['step']} | {s['agent']} | {s.get('model', '-')} |" for s in exp.get("steps", [])]
    return "\n".join(lines)


def write_report(exp: dict, strategy_returns: pd.Series, benchmark: pd.Series | None, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    text = build_markdown(exp)
    md_path = out_dir / f"{exp['id']}.md"
    md_path.write_text(text, encoding="utf-8")
    synthetic = exp["data_source"] == "synthetic"
    figs = [equity_figure(strategy_returns, benchmark, exp["params"]["split_date"], synthetic), drawdown_figure(strategy_returns)]
    charts = "".join(f.to_html(full_html=False, include_plotlyjs="cdn" if i == 0 else False) for i, f in enumerate(figs))
    body = md.markdown(text, extensions=["tables"])
    page = f"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8"><title>{html.escape(exp['name'])}</title>
<style>body{{background:#0b0d10;color:#d7dce3;font:15px/1.55 'IBM Plex Sans',system-ui,sans-serif;max-width:980px;margin:32px auto;padding:0 20px}}
h1,h2,h3{{color:#f1f3f6;font-weight:600}} h1{{font-size:26px}} h2{{font-size:19px;border-bottom:1px solid #222832;padding-bottom:6px;margin-top:34px}}
table{{border-collapse:collapse;width:100%;font:13px 'IBM Plex Mono',ui-monospace,monospace;margin:10px 0}}
td,th{{border-bottom:1px solid #1d232c;padding:6px 8px;text-align:left}} th{{color:#8b95a5;font-weight:500}}
blockquote{{border-left:3px solid #d9a441;margin:0;padding:8px 14px;background:#14181e;color:#e9d9b6}}
code{{background:#151a21;padding:1px 5px;border-radius:3px}}</style></head><body>{body}<h2>Graphiques</h2>{charts}</body></html>"""
    html_path = out_dir / f"{exp['id']}.html"
    html_path.write_text(page, encoding="utf-8")
    return md_path, html_path
