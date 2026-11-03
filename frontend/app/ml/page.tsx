"use client";
import { useState } from "react";
import Plot, { toXY } from "@/components/Plot";
import { Badge, ErrorBox, JobState, PageHeader, Panel, Stat, SyntheticNote } from "@/components/ui";
import { useApi, useJob } from "@/lib/api";
import { num, pct, signClass } from "@/lib/fmt";

const SYMBOLS = ["SYN_TREND", "SYN_MEANREV", "SYN_TECH1", "SYN_BANK1", "SYN_IDX", "SYN_ETF_EQ"];

export default function MLLab() {
  const models = useApi<any>("/api/ml/models");
  const [model, setModel] = useState("lightgbm");
  const [symbol, setSymbol] = useState("SYN_TREND");
  const [horizon, setHorizon] = useState(5);
  const job = useJob<any>();
  const r = job.result;
  return (
    <>
      <PageHeader kicker="08 · Recherche" title="Machine Learning Lab" />
      <SyntheticNote />
      <Panel title="Expérience walk-forward avec purge et embargo" kicker="ML Researcher">
        <div className="flex flex-wrap items-end gap-3">
          <div><label className="kicker block">Modèle</label>
            <select className="input mt-1" value={model} onChange={(e) => setModel(e.target.value)}>{models.data?.models.map((m: string) => <option key={m}>{m}</option>)}</select></div>
          <div><label className="kicker block">Actif</label>
            <select className="input mt-1" value={symbol} onChange={(e) => setSymbol(e.target.value)}>{SYMBOLS.map((s) => <option key={s}>{s}</option>)}</select></div>
          <div><label className="kicker block">Horizon (jours)</label>
            <input className="input mt-1 w-20" type="number" min={1} max={21} value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} /></div>
          <button className="btn btn-primary" disabled={job.running} onClick={() => job.start("/api/ml/run", { model, symbol, horizon })}>Entraîner et valider</button>
          <JobState status={job.status} elapsed={job.elapsed} error={job.error} />
        </div>
        <p className="mt-2 text-[12px] text-faint">Cible : direction du rendement de t+1 à t+1+h. Entraînement sur le passé uniquement, purge de h jours + embargo de h jours avant chaque pli de test. MLP et LSTM : 30 s à 1 min sur CPU.</p>
      </Panel>
      {job.error && <div className="mt-3"><ErrorBox error={job.error} /></div>}
      {r && (
        <>
          <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-5">
            <Stat label="AUC hors échantillon" value={num(r.oos_scores.auc, 3)} sub="0,5 = hasard" />
            <Stat label="IC de Spearman" value={num(r.oos_scores.ic_spearman, 3)} tone={signClass(r.oos_scores.ic_spearman)} />
            <Stat label="AUC train − test" value={num(r.overfitting.gap, 3)} sub={r.overfitting.flag ? "surapprentissage signalé" : "écart acceptable"} tone={r.overfitting.flag ? "text-neg" : "text-pos"} />
            <Stat label="Sharpe stratégie" value={num(r.strategy_metrics.sharpe)} sub={`achat-conservation : ${num(r.buy_hold_metrics.sharpe)}`} tone={signClass(r.strategy_metrics.sharpe)} />
            <Stat label="Fuite de données" value={r.leakage_checks.every((c: any) => c.passed) ? "aucune" : "DÉTECTÉE"} tone={r.leakage_checks.every((c: any) => c.passed) ? "text-pos" : "text-neg"} sub={`${r.folds.length} plis contrôlés`} />
          </div>
          <div className="mt-4 grid gap-4 xl:grid-cols-2">
            <Panel title="Stratégie « long si p > 0,55 » vs achat-conservation" kicker="Nette de coûts">
              <Plot watermark height={280} data={[{ ...toXY(r.equity), type: "scatter", mode: "lines", name: "Signal ML", line: { color: "#d9a441" } },
                { ...toXY(r.buy_hold), type: "scatter", mode: "lines", name: "Achat-conservation", line: { color: "#7d8aa0", dash: "dot" } }]} />
            </Panel>
            <Panel title="Plis walk-forward" kicker="Train vs test">
              <table className="data">
                <thead><tr><th>Pli</th><th>Entraînement</th><th>Test</th><th className="text-right">AUC train</th><th className="text-right">AUC test</th><th className="text-right">Précision test</th></tr></thead>
                <tbody>{r.folds.map((f: any) => (
                  <tr key={f.fold}><td>{f.fold}</td><td className="num text-[11.5px]">{f.train[0]} → {f.train[1]}</td><td className="num text-[11.5px]">{f.test[0]} → {f.test[1]}</td>
                    <td className="num text-right">{num(f.train_scores.auc, 3)}</td><td className="num text-right">{num(f.test_scores.auc, 3)}</td><td className="num text-right">{pct(f.test_scores.accuracy)}</td></tr>))}</tbody>
              </table>
            </Panel>
            {Object.keys(r.feature_importance ?? {}).length > 0 && (
              <Panel title="Importance par permutation (pli 0, AUC)" kicker="Feature importance">
                <Plot height={300} data={[{ type: "bar", orientation: "h", y: Object.keys(r.feature_importance).slice(0, 12).reverse(),
                  x: Object.values(r.feature_importance).slice(0, 12).reverse(), marker: { color: "#d9a441" } }]} layout={{ margin: { l: 110, r: 10, t: 10, b: 30 } }} />
              </Panel>
            )}
            <Panel title="Dérive des features (PSI : 1re moitié vs 252 derniers jours)" kicker="Model drift">
              <div className="max-h-[300px] overflow-auto">
                <table className="data">
                  <thead><tr><th>Feature</th><th className="text-right">PSI</th><th className="text-right">KS</th><th>Statut</th></tr></thead>
                  <tbody>{r.drift.map((d: any) => (
                    <tr key={d.feature}><td className="num text-[12px]">{d.feature}</td><td className="num text-right">{num(d.psi, 3)}</td><td className="num text-right">{num(d.ks_stat, 3)}</td>
                      <td><Badge tone={d.status === "forte" ? "error" : d.status === "moderee" ? "warning" : "ok"}>{d.status}</Badge></td></tr>))}</tbody>
                </table>
              </div>
            </Panel>
          </div>
        </>
      )}
    </>
  );
}
