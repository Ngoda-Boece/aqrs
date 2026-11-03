"use client";
import Link from "next/link";
import { useState } from "react";
import { Badge, ErrorBox, JobState, PageHeader, Panel, SyntheticNote } from "@/components/ui";
import { useApi, useJob } from "@/lib/api";

const PRESETS = [
  { q: "Le momentum en série temporelle (12-1) est-il rentable après coûts ?", s: "ts_momentum" },
  { q: "La paire SYN_PAIR_A / SYN_PAIR_B est-elle cointégrée et exploitable ?", s: "pairs_trading" },
  { q: "Une stratégie de retour à la moyenne par z-score bat-elle l'indice ?", s: "mean_reversion_z" },
  { q: "Le momentum transversal (top 3) apporte-t-il un rendement ajusté du risque positif ?", s: "cs_momentum" },
  { q: "PIÈGE pédagogique : une stratégie qui lit le futur est-elle détectée ?", s: "lookahead_cheat" },
];

const STEPS = ["Question", "Hypothèse", "Sélection des données", "Validation des données", "Feature engineering", "Construction du modèle",
  "Entraînement (walk-forward)", "Validation OOS", "Backtest", "Coûts", "Risque", "Robustesse & conformité", "Rapport"];

export default function ResearchLab() {
  const strategies = useApi<any>("/api/strategies");
  const [question, setQuestion] = useState(PRESETS[0].q);
  const [strategy, setStrategy] = useState<string>(PRESETS[0].s);
  const [split, setSplit] = useState("2021-01-01");
  const [useLlm, setUseLlm] = useState(false);
  const [wf, setWf] = useState(true);
  const [costs, setCosts] = useState({ commission_bps: 1, spread_bps: 2, slippage_bps: 1 });
  const job = useJob<any>();
  const agents = useApi<any>(job.running ? "/api/agents" : null, { refreshInterval: 1500 });
  const exp = useApi<any>(job.result?.experiment_id ? `/api/experiments/${job.result.experiment_id}` : null);
  const orch = agents.data?.agents?.find((a: any) => a.agent === "orchestrator");
  const currentStep = orch?.task?.match(/etape (\d+)/)?.[1];
  const e = exp.data;

  const launch = () => job.start("/api/research", {
    question, strategy: strategy || null, split_date: split, use_llm: useLlm, walk_forward: wf, costs,
  });

  return (
    <>
      <PageHeader kicker="05 · Recherche" title="Quant Research Lab" />
      <SyntheticNote />
      <div className="grid gap-4 xl:grid-cols-[440px_1fr]">
        <Panel title="Définir une recherche" kicker="Étapes 1-2 : question et hypothèse">
          <label className="kicker">Question de recherche</label>
          <textarea className="input mt-1 h-20 w-full" value={question} onChange={(e) => setQuestion(e.target.value)} />
          <div className="mt-2 flex flex-wrap gap-1.5">
            {PRESETS.map((p) => (
              <button key={p.q} className="rounded border border-line-2 px-2 py-0.5 text-[11.5px] text-muted hover:text-ink"
                onClick={() => { setQuestion(p.q); setStrategy(p.s); }}>{p.s}</button>
            ))}
          </div>
          <div className="mt-3 grid grid-cols-2 gap-3">
            <div>
              <label className="kicker">Stratégie</label>
              <select className="input mt-1 w-full" value={strategy} onChange={(e) => setStrategy(e.target.value)}>
                <option value="">Choisie par l'agent Quant (LLM)</option>
                {strategies.data?.strategies.map((s: any) => <option key={s.name} value={s.name}>{s.name}</option>)}
              </select>
            </div>
            <div>
              <label className="kicker">Début hors échantillon</label>
              <input className="input mt-1 w-full" type="date" value={split} min="2017-01-01" max="2024-06-30" onChange={(e) => setSplit(e.target.value)} />
            </div>
            {(["commission_bps", "spread_bps", "slippage_bps"] as const).map((k) => (
              <div key={k}>
                <label className="kicker">{k.replace("_bps", "")} (pb)</label>
                <input className="input mt-1 w-full" type="number" step="0.5" min="0" value={costs[k]}
                  onChange={(e) => setCosts({ ...costs, [k]: Number(e.target.value) })} />
              </div>
            ))}
          </div>
          <label className="mt-3 flex items-center gap-2 text-[13px]"><input type="checkbox" checked={wf} onChange={(e) => setWf(e.target.checked)} /> Walk-forward des paramètres (in-sample uniquement)</label>
          <label className="mt-1.5 flex items-center gap-2 text-[13px]"><input type="checkbox" checked={useLlm} onChange={(e) => setUseLlm(e.target.checked)} />
            Commentaires par les LLM locaux <span className="text-faint">(lent sur CPU : 1 à 5 min)</span></label>
          <div className="mt-4 flex items-center gap-3">
            <button className="btn btn-primary" onClick={launch} disabled={job.running || question.length < 8}>Lancer le workflow</button>
            <JobState status={job.status} elapsed={job.elapsed} error={job.error} />
          </div>
          {job.error && <div className="mt-3"><ErrorBox error={job.error} /></div>}
        </Panel>

        <div className="space-y-4">
          <Panel title="Progression" kicker="Orchestrateur LangGraph">
            <ol className="grid gap-1 sm:grid-cols-2 lg:grid-cols-3">
              {STEPS.map((s, i) => {
                const n = i + 1;
                const done = e?.steps?.some((x: any) => x.n === n && !x.error);
                const err = e?.steps?.some((x: any) => x.n === n && x.error);
                const cur = job.running && Number(currentStep) === n;
                return (
                  <li key={s} className={`flex items-center gap-2 rounded border px-2.5 py-1.5 text-[12.5px] ${cur ? "border-brass/70 bg-brass/10 text-ink-strong" : err ? "border-neg/50 text-neg" : done ? "border-pos/30 text-ink" : "border-line text-faint"}`}>
                    <span className="num w-5 text-[11px]">{String(n).padStart(2, "0")}</span>{s}{cur && <span className="pulse ml-auto h-1.5 w-1.5 rounded-full bg-brass" />}
                  </li>
                );
              })}
            </ol>
          </Panel>
          {e && (
            <Panel title={e.name} kicker={e.id} right={<Badge>{e.status}</Badge>}>
              <p className="text-[13.5px] leading-relaxed text-ink">{e.conclusion}</p>
              <div className="mt-3 grid gap-3 text-[12.5px] md:grid-cols-2">
                <div><div className="kicker">Hypothèse H1</div><p className="mt-1 text-muted">{e.hypothesis}</p></div>
                <div><div className="kicker">Hypothèse nulle H0</div><p className="mt-1 text-muted">{e.params?.null_hypothesis}</p></div>
              </div>
              {(e.compliance?.blocking?.length > 0 || e.risk?.decision?.breaches?.length > 0) && (
                <div className="mt-3 rounded border border-neg/40 bg-neg/10 px-3 py-2 text-[12.5px] text-[#f3b3b5]">
                  Veto : {[...(e.compliance?.blocking ?? []), ...(e.risk?.decision?.breaches ?? [])].join(", ")}
                </div>
              )}
              <div className="mt-3 flex gap-2">
                <Link className="btn" href={`/experiments/${e.id}`}>Détail de l'expérience</Link>
                <a className="btn" href={`/api/reports/${e.id}.html`} target="_blank">Rapport HTML</a>
                <a className="btn" href={`/api/reports/${e.id}.md`} target="_blank">Markdown</a>
              </div>
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}
