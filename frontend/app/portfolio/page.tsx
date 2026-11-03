"use client";
import { useState } from "react";
import { SPLIT_LINE } from "@/components/BacktestView";
import Plot, { PALETTE, toXY } from "@/components/Plot";
import { ErrorBox, JobState, Loading, PageHeader, Panel, SyntheticNote } from "@/components/ui";
import { post, useJob } from "@/lib/api";
import { num, pct, signClass } from "@/lib/fmt";

const LABEL: Record<string, string> = { equal_weight: "Équipondéré", min_variance: "Variance minimale", max_sharpe: "Sharpe maximal",
  markowitz: "Markowitz (λ)", risk_parity: "Parité de risque", hrp: "HRP", black_litterman: "Black-Litterman" };

export default function Portfolio() {
  const [maxW, setMaxW] = useState(0.35);
  const [ra, setRa] = useState(3);
  const [view, setView] = useState({ long: "SYN_TECH1", short: "SYN_BANK1", spread: 0.03, on: false });
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const cmp = useJob<any>();

  const run = async () => {
    setBusy(true); setErr(null);
    try { setRes(await post("/api/portfolio/optimize", { max_weight: maxW, risk_aversion: ra, views: view.on ? [view] : [] })); }
    catch (e) { setErr(e); } finally { setBusy(false); }
  };
  const methods = res ? Object.entries(res.methods).filter(([, v]: any) => !v.error) : [];
  const assets = res ? Object.keys((methods[0]?.[1] as any)?.weights ?? {}) : [];

  return (
    <>
      <PageHeader kicker="09 · Allocation" title="Portfolio Optimization" />
      <SyntheticNote>Portefeuille fictif de 8 actifs synthétiques. Estimation sur 2019-2023 avec covariance de Ledoit-Wolf.</SyntheticNote>
      <Panel title="Paramètres" kicker="Portfolio Manager">
        <div className="flex flex-wrap items-end gap-4">
          <div><label className="kicker block">Poids max par actif</label><input className="input mt-1 w-24" type="number" step={0.05} min={0.1} max={1} value={maxW} onChange={(e) => setMaxW(Number(e.target.value))} /></div>
          <div><label className="kicker block">Aversion au risque λ</label><input className="input mt-1 w-24" type="number" step={0.5} min={0.5} value={ra} onChange={(e) => setRa(Number(e.target.value))} /></div>
          <label className="flex items-center gap-2 text-[13px]"><input type="checkbox" checked={view.on} onChange={(e) => setView({ ...view, on: e.target.checked })} /> Vue Black-Litterman :</label>
          <input className="input w-28" value={view.long} onChange={(e) => setView({ ...view, long: e.target.value })} />
          <span className="text-muted">surperforme</span>
          <input className="input w-28" value={view.short} onChange={(e) => setView({ ...view, short: e.target.value })} />
          <span className="text-muted">de</span>
          <input className="input w-20" type="number" step={0.01} value={view.spread} onChange={(e) => setView({ ...view, spread: Number(e.target.value) })} />
          <span className="text-muted">/ an</span>
          <button className="btn btn-primary" onClick={run} disabled={busy}>{busy ? "Optimisation…" : "Optimiser"}</button>
        </div>
        {err && <div className="mt-3"><ErrorBox error={err} /></div>}
      </Panel>
      {busy && <Loading label="Optimisation (CVXPY)" />}
      {res && (
        <div className="mt-4 grid gap-4 xl:grid-cols-2">
          <Panel title="Frontière efficiente (long-only) et actifs" kicker="Rendement espéré vs volatilité (historiques, annualisés)">
            <Plot height={340} data={[
              { x: res.frontier.map((p: any) => p.vol), y: res.frontier.map((p: any) => p.ret), type: "scatter", mode: "lines", name: "Frontière", line: { color: "#5b8def" } },
              { x: res.assets.map((a: any) => a.vol), y: res.assets.map((a: any) => a.ret), text: res.assets.map((a: any) => a.asset), type: "scatter", mode: "markers+text", textposition: "top center", name: "Actifs", marker: { color: "#7d8aa0", size: 7 }, textfont: { size: 9.5, color: "#8b95a5" } },
              ...methods.map(([k, v]: any, i) => ({ x: [v.stats.volatility], y: [v.stats.expected_return], type: "scatter", mode: "markers", name: LABEL[k] ?? k, marker: { size: 11, symbol: "diamond", color: PALETTE[i % PALETTE.length] } })),
            ]} layout={{ xaxis: { title: { text: "Volatilité" }, tickformat: ".0%" }, yaxis: { title: { text: "Rendement" }, tickformat: ".0%" } }} />
          </Panel>
          <Panel title="Poids par méthode" kicker="Somme = 100 %">
            <Plot height={340} data={assets.map((a, i) => ({ type: "bar", name: a, x: methods.map(([k]) => LABEL[k] ?? k), y: methods.map(([, v]: any) => v.weights[a] ?? 0), marker: { color: PALETTE[i % PALETTE.length] } }))}
              layout={{ barmode: "stack", yaxis: { tickformat: ".0%" } }} />
          </Panel>
          <Panel title="Caractéristiques ex ante" kicker="Sur la fenêtre d'estimation" className="xl:col-span-2">
            <table className="data">
              <thead><tr><th>Méthode</th><th className="text-right">Rendement espéré</th><th className="text-right">Volatilité</th><th className="text-right">Sharpe ex ante</th><th className="text-right">Poids max</th><th className="text-right">N effectif</th><th>Contribution au risque</th></tr></thead>
              <tbody>{methods.map(([k, v]: any) => (
                <tr key={k}><td>{LABEL[k] ?? k}</td><td className="num text-right">{pct(v.stats.expected_return)}</td><td className="num text-right">{pct(v.stats.volatility)}</td>
                  <td className="num text-right">{num(v.stats.sharpe)}</td><td className="num text-right">{pct(v.stats.max_weight)}</td><td className="num text-right">{num(v.stats.effective_n, 1)}</td>
                  <td className="num text-[11px] text-muted">{Object.entries(v.stats.risk_contribution_pct).map(([a, c]: any) => `${a.replace("SYN_", "")} ${(c * 100).toFixed(0)}%`).join(" · ")}</td></tr>))}</tbody>
            </table>
            <p className="mt-3 text-[12px] leading-relaxed text-muted">Ces chiffres sont <b>ex ante</b> (calculés sur les données qui ont servi à optimiser) : ils surestiment la qualité réelle. Le backtest ci-dessous ré-optimise chaque mois avec le passé seulement.</p>
          </Panel>
        </div>
      )}
      <Panel title="Backtest des allocations ré-optimisées chaque mois (fenêtre glissante 252 j)" kicker="Ex post, hors échantillon après 2021" className="mt-4">
        <div className="flex items-center gap-3">
          <button className="btn" disabled={cmp.running} onClick={() => cmp.start("/api/portfolio/compare", { max_weight: maxW })}>Lancer la comparaison</button>
          <JobState status={cmp.status} elapsed={cmp.elapsed} error={cmp.error} />
        </div>
        {cmp.result && (
          <div className="mt-3 grid gap-4 xl:grid-cols-[1.4fr_1fr]">
            <Plot watermark height={300} data={Object.entries(cmp.result).map(([k, v]: any, i) => ({ ...toXY(v.equity), type: "scatter", mode: "lines", name: LABEL[k] ?? k, line: { width: 1.3, color: PALETTE[i % PALETTE.length] } }))} layout={SPLIT_LINE("2021-01-01")} />
            <table className="data">
              <thead><tr><th>Méthode</th><th className="text-right">Sharpe OOS</th><th className="text-right">Vol OOS</th><th className="text-right">DD max OOS</th><th className="text-right">Rotation</th></tr></thead>
              <tbody>{Object.entries(cmp.result).map(([k, v]: any) => {
                const o = v.metrics.out_of_sample;
                return <tr key={k}><td>{LABEL[k] ?? k}</td><td className={`num text-right ${signClass(o.sharpe)}`}>{num(o.sharpe)}</td><td className="num text-right">{pct(o.ann_vol)}</td>
                  <td className="num text-right text-neg">{pct(o.max_drawdown)}</td><td className="num text-right">{num(o.annual_turnover, 2)}</td></tr>;
              })}</tbody>
            </table>
          </div>
        )}
      </Panel>
    </>
  );
}
