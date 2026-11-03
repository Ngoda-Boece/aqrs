"use client";
import { use } from "react";
import { SPLIT_LINE } from "@/components/BacktestView";
import Plot, { toXY } from "@/components/Plot";
import { Badge, ErrorBox, Loading, MetricsTable, PageHeader, Panel, SyntheticNote } from "@/components/ui";
import { useApi } from "@/lib/api";
import { num, pct } from "@/lib/fmt";

export default function ExperimentDetail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const { data: e, error } = useApi<any>(`/api/experiments/${id}`);
  if (error) return <ErrorBox error={error} />;
  if (!e) return <Loading />;
  const p = e.params ?? {};
  const wf = p.walk_forward;
  const sig = p.significance;
  return (
    <>
      <PageHeader kicker={`Expérience · ${e.id}`} title={e.name}>
        <Badge>{e.status}</Badge>
        <a className="btn" href={`/api/reports/${e.id}.html`} target="_blank">Rapport HTML</a>
        <a className="btn" href={`/api/reports/${e.id}.md`} target="_blank">Markdown</a>
      </PageHeader>
      {e.data_source === "synthetic" && <SyntheticNote />}
      <Panel title="Conclusion" kicker="Étape 13">
        <p className="text-[14px] leading-relaxed text-ink">{e.conclusion}</p>
        <div className="mt-3 grid gap-3 text-[12.5px] md:grid-cols-3">
          <div><div className="kicker">H1</div><p className="mt-1 text-muted">{e.hypothesis}</p></div>
          <div><div className="kicker">H0</div><p className="mt-1 text-muted">{p.null_hypothesis}</p></div>
          <div><div className="kicker">Critère de succès</div><p className="mt-1 text-muted">{p.success_criterion}</p></div>
        </div>
      </Panel>
      <div className="mt-4 grid gap-4 xl:grid-cols-[1.4fr_1fr]">
        <Panel title="Courbe de capital simulée (nette)" kicker={`Séparation IS/OOS au ${p.split_date}`}>
          <Plot watermark={e.data_source === "synthetic"} height={320} data={[
            { ...toXY(e.equity_curve), type: "scatter", mode: "lines", name: "Stratégie", line: { color: "#d9a441" } },
            ...(e.benchmark_curve ? [{ ...toXY(e.benchmark_curve), type: "scatter", mode: "lines", name: "Benchmark", line: { color: "#7d8aa0", dash: "dot" } }] : []),
          ]} layout={SPLIT_LINE(p.split_date)} />
        </Panel>
        <Panel title="Métriques nettes de coûts" kicker="In-sample / out-of-sample"><MetricsTable is={e.metrics_is} oos={e.metrics_oos} /></Panel>
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Panel title="Significativité (OOS)" kicker="Tests statistiques">
          {sig ? (
            <dl className="grid grid-cols-[1fr_auto] gap-y-1.5 text-[13px]">
              <dt className="text-muted">t de Newey-West</dt><dd className="num">{num(sig.newey_west.t_stat)} (p = {num(sig.newey_west.p_value, 3)})</dd>
              <dt className="text-muted">IC 95 % du Sharpe (bootstrap)</dt><dd className="num">[{num(sig.bootstrap_sharpe.ci_low)} ; {num(sig.bootstrap_sharpe.ci_high)}]</dd>
              <dt className="text-muted">P(Sharpe &gt; 0) bootstrap</dt><dd className="num">{pct(sig.bootstrap_sharpe.prob_positive)}</dd>
              <dt className="text-muted">Probabilistic Sharpe Ratio</dt><dd className="num">{num(sig.psr, 3)}</dd>
              {wf && <><dt className="text-muted">Deflated Sharpe ({wf.n_combinations} essais)</dt><dd className="num">{num(wf.dsr, 3)}</dd>
                <dt className="text-muted">Sharpe moyen train → test (WF)</dt><dd className="num">{num(wf.is_mean)} → {num(wf.oos_mean)}</dd></>}
            </dl>
          ) : <p className="text-muted">n/d</p>}
        </Panel>
        <Panel title="Décision du Risk Manager" kicker="Veto chiffré">
          <p className="mb-2 text-[13px]">{e.risk?.decision?.summary}</p>
          <table className="data"><tbody>{(e.risk?.decision?.checks ?? []).map((c: any) => (
            <tr key={c.limit}><td className="num text-[12px]">{c.limit}</td><td className="num text-right text-[12px]">{c.value === null ? "n/d" : num(c.value, 3)}</td>
              <td className="num text-right text-[11.5px] text-faint">{c.comparison} {c.threshold}</td><td><Badge tone={c.breached ? "error" : "ok"}>{c.breached ? "×" : "ok"}</Badge></td></tr>))}</tbody></table>
          {e.risk?.opinion && <p className="mt-2 text-[12px] text-muted">Avis ({e.risk.opinion_model}) : {e.risk.opinion.opinion}</p>}
        </Panel>
        <Panel title="Conformité et audit" kicker="Compliance Agent">
          <ul className="space-y-1.5">{(e.compliance?.checks ?? []).map((c: any) => (
            <li key={c.check} className="text-[12.5px]"><div className="flex items-center gap-2"><Badge tone={c.passed ? "ok" : c.severity}>{c.passed ? "ok" : c.severity}</Badge><span className="num">{c.check}</span></div>
              <div className="ml-1 mt-0.5 text-[11.5px] text-muted">{c.detail}</div></li>))}</ul>
        </Panel>
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        {wf?.folds && (
          <Panel title="Plis du walk-forward (in-sample)" kicker="Étape 7">
            <table className="data"><thead><tr><th>Entraînement</th><th>Test</th><th>Paramètres retenus</th><th className="text-right">Sharpe train</th><th className="text-right">Sharpe test</th></tr></thead>
              <tbody>{wf.folds.map((f: any, i: number) => (
                <tr key={i}><td className="num text-[11.5px]">{f.train_start} → {f.train_end}</td><td className="num text-[11.5px]">{f.test_start} → {f.test_end}</td>
                  <td className="num text-[11px] text-muted">{JSON.stringify(f.chosen_params)}</td><td className="num text-right">{num(f.train_sharpe)}</td><td className="num text-right">{num(f.test_sharpe)}</td></tr>))}</tbody></table>
          </Panel>
        )}
        <Panel title="Traçabilité" kicker="Agents, modèles, empreintes">
          <dl className="mb-3 grid grid-cols-[150px_1fr] gap-y-1 text-[12px]">
            <dt className="text-faint">Empreinte données</dt><dd className="num break-all">{e.data_hash}</dd>
            <dt className="text-faint">Empreinte résultat</dt><dd className="num break-all">{e.result_hash}</dd>
            <dt className="text-faint">Code / graine</dt><dd className="num">{e.code_version} · {e.seed}</dd>
            <dt className="text-faint">MLflow</dt><dd className="num">{e.mlflow_run_id ?? "—"} ({p.mlflow_uri})</dd>
            <dt className="text-faint">Durée</dt><dd className="num">{p.duration_s} s</dd>
          </dl>
          <table className="data"><thead><tr><th>Étape</th><th>Agent</th><th>Modèle</th><th className="text-right">ms</th></tr></thead>
            <tbody>{(e.steps ?? []).map((s: any, i: number) => (
              <tr key={i}><td className="text-[12px]">{s.step}</td><td className="num text-[12px]">{s.agent}</td><td className="num text-[12px] text-muted">{s.model}</td><td className="num text-right text-[12px]">{s.ms ?? (s.error ? "erreur" : "")}</td></tr>))}</tbody></table>
        </Panel>
      </div>
    </>
  );
}
