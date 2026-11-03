"use client";
import { useState } from "react";
import BacktestView, { SPLIT_LINE } from "@/components/BacktestView";
import Plot, { PALETTE, toXY } from "@/components/Plot";
import { ErrorBox, PageHeader, Panel, SyntheticNote } from "@/components/ui";
import { post } from "@/lib/api";
import { num, pct, signClass } from "@/lib/fmt";

const CANDIDATES = ["buy_and_hold", "equal_weight", "inverse_vol", "ts_momentum", "cs_momentum", "ma_crossover", "mean_reversion_z", "rsi_reversion"];

export default function BacktestStudio() {
  const [picked, setPicked] = useState<string[]>(["buy_and_hold", "ts_momentum", "cs_momentum", "mean_reversion_z"]);
  const [split, setSplit] = useState("2021-01-01");
  const [mult, setMult] = useState(1);
  const [results, setResults] = useState<Record<string, any>>({});
  const [focus, setFocus] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<any>(null);

  const run = async () => {
    setBusy(true); setErr(null);
    try {
      const out: Record<string, any> = {};
      for (const s of picked) {
        out[s] = await post("/api/backtest", { strategy: s, split_date: split, commission_bps: 1 * mult, spread_bps: 2 * mult, slippage_bps: 1 * mult });
      }
      setResults(out);
      setFocus(picked[0]);
    } catch (e) { setErr(e); } finally { setBusy(false); }
  };

  const rows = Object.entries(results);
  return (
    <>
      <PageHeader kicker="07 · Recherche" title="Backtesting Studio" />
      <SyntheticNote />
      <Panel title="Comparer des stratégies sur le même univers et les mêmes coûts" kicker="Moteur multi-actifs">
        <div className="flex flex-wrap items-end gap-4">
          <div className="flex flex-wrap gap-1.5">
            {CANDIDATES.map((c) => (
              <label key={c} className={`cursor-pointer rounded border px-2 py-1 text-[12px] ${picked.includes(c) ? "border-brass/70 text-ink-strong" : "border-line-2 text-muted"}`}>
                <input type="checkbox" className="mr-1.5" checked={picked.includes(c)} onChange={(e) => setPicked(e.target.checked ? [...picked, c] : picked.filter((p) => p !== c))} />{c}
              </label>
            ))}
          </div>
          <div><label className="kicker block">Début OOS</label><input type="date" className="input mt-1" value={split} onChange={(e) => setSplit(e.target.value)} /></div>
          <div><label className="kicker block">Coûts ×</label><input type="number" min={0} step={0.5} className="input mt-1 w-20" value={mult} onChange={(e) => setMult(Number(e.target.value))} /></div>
          <button className="btn btn-primary" disabled={busy || picked.length === 0} onClick={run}>{busy ? "Calcul…" : "Lancer les backtests"}</button>
        </div>
        <p className="mt-2 text-[12px] text-faint">Base de coûts : commission 1 pb + demi-spread 1 pb + glissement 1 pb par transaction, multipliés par le facteur choisi.</p>
        {err && <div className="mt-3"><ErrorBox error={err} /></div>}
      </Panel>
      {rows.length > 0 && (
        <>
          <div className="mt-4 grid gap-4 xl:grid-cols-[1.4fr_1fr]">
            <Panel title="Courbes de capital nettes" kicker="Toutes stratégies">
              <Plot watermark height={330} data={rows.map(([k, r], i) => ({ ...toXY(r.equity), type: "scatter", mode: "lines", name: k, line: { width: 1.4, color: PALETTE[i % PALETTE.length] } }))}
                layout={{ ...SPLIT_LINE(split), yaxis: { type: "log" } }} />
            </Panel>
            <Panel title="Tableau comparatif (hors échantillon)" kicker="Après coûts">
              <table className="data">
                <thead><tr><th>Stratégie</th><th className="text-right">Sharpe IS</th><th className="text-right">Sharpe OOS</th><th className="text-right">CAGR OOS</th><th className="text-right">DD max</th><th className="text-right">Rotation</th></tr></thead>
                <tbody>{rows.map(([k, r]) => {
                  const o = r.metrics.out_of_sample, i = r.metrics.in_sample;
                  return (
                    <tr key={k} onClick={() => setFocus(k)} className={`cursor-pointer ${focus === k ? "bg-panel-2" : ""}`}>
                      <td className="num text-[12.5px]">{k}</td><td className="num text-right">{num(i.sharpe)}</td>
                      <td className={`num text-right ${signClass(o.sharpe)}`}>{num(o.sharpe)}</td><td className={`num text-right ${signClass(o.cagr)}`}>{pct(o.cagr, 2)}</td>
                      <td className="num text-right text-neg">{pct(o.max_drawdown)}</td><td className="num text-right">{num(o.annual_turnover, 1)}</td>
                    </tr>);
                })}</tbody>
              </table>
              <p className="mt-3 text-[12px] leading-relaxed text-muted">Comparer plusieurs stratégies sur la même période augmente le risque de retenir la meilleure par hasard (biais de sélection) : le Research Lab corrige ce risque avec le Deflated Sharpe Ratio.</p>
            </Panel>
          </div>
          {focus && results[focus] && <div className="mt-4"><div className="kicker mb-2">Détail : {focus}</div><BacktestView res={results[focus]} split={split} /></div>}
        </>
      )}
    </>
  );
}
