"use client";
import { useState } from "react";
import Plot, { toXY } from "@/components/Plot";
import { Badge, ErrorBox, PageHeader, Panel, Stat, SyntheticNote } from "@/components/ui";
import { post } from "@/lib/api";
import { num, pct } from "@/lib/fmt";

const DEFAULT: Record<string, number> = { SYN_TECH1: 0.15, SYN_BANK1: 0.1, SYN_UTIL1: 0.1, SYN_ENER1: 0.05, SYN_ETF_EQ: 0.2, SYN_ETF_BOND: 0.25, SYN_ETF_GOLD: 0.1, SYN_EURUSD: 0.05 };
const CONCENTRATED: Record<string, number> = { SYN_TECH1: 0.7, SYN_BANK1: 0.3 };

export default function Risk() {
  const [w, setW] = useState<Record<string, number>>(DEFAULT);
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const run = async (weights = w) => {
    setBusy(true); setErr(null);
    try { setRes(await post("/api/risk/evaluate", { weights })); } catch (e) { setErr(e); } finally { setBusy(false); }
  };
  const total = Object.values(w).reduce((a, b) => a + b, 0);
  const r = res?.report;
  const d = res?.decision;
  return (
    <>
      <PageHeader kicker="10 · Risque" title="Risk Management Center" />
      <SyntheticNote>Évaluation sur 2021-2024. Le Risk Manager est indépendant : sa décision est une règle chiffrée (config/risk_limits.yaml), pas un avis de LLM.</SyntheticNote>
      <div className="grid gap-4 xl:grid-cols-[360px_1fr]">
        <Panel title="Portefeuille à évaluer" kicker="Poids">
          <div className="space-y-1.5">
            {Object.entries(w).map(([k, v]) => (
              <div key={k} className="flex items-center gap-2">
                <span className="num w-28 text-[12px]">{k}</span>
                <input type="range" min={0} max={1} step={0.01} value={v} className="flex-1 accent-[#d9a441]" onChange={(e) => setW({ ...w, [k]: Number(e.target.value) })} />
                <span className="num w-12 text-right text-[12px]">{pct(v, 0)}</span>
              </div>
            ))}
          </div>
          <div className={`num mt-2 text-[12px] ${Math.abs(total - 1) > 0.001 ? "text-warn" : "text-muted"}`}>Levier brut : {pct(total, 0)}</div>
          <div className="mt-3 flex flex-wrap gap-2">
            <button className="btn btn-primary" disabled={busy} onClick={() => run()}>{busy ? "Calcul…" : "Évaluer le risque"}</button>
            <button className="btn" onClick={() => { setW(DEFAULT); run(DEFAULT); }}>Diversifié</button>
            <button className="btn" onClick={() => { setW(CONCENTRATED); run(CONCENTRATED); }}>Concentré (veto attendu)</button>
          </div>
          {err && <div className="mt-3"><ErrorBox error={err} /></div>}
        </Panel>
        <div className="space-y-4">
          {d && (
            <div className={`panel border-l-4 px-4 py-3 ${d.approved ? "border-l-pos" : "border-l-neg"}`}>
              <div className="flex items-center gap-2"><Badge tone={d.approved ? "approved" : "vetoed"}>{d.approved ? "approuvé" : "veto"}</Badge><span className="text-[14px] text-ink-strong">{d.summary}</span></div>
              <table className="data mt-2">
                <thead><tr><th>Limite</th><th className="text-right">Valeur</th><th className="text-right">Seuil</th><th>Résultat</th></tr></thead>
                <tbody>{d.checks.map((c: any) => (
                  <tr key={c.limit}><td className="num text-[12px]">{c.limit}</td><td className="num text-right">{c.value === null ? "n/d" : num(c.value, 4)}</td>
                    <td className="num text-right text-muted">{c.comparison} {c.threshold}</td><td><Badge tone={c.breached ? "error" : "ok"}>{c.breached ? "dépassée" : "ok"}</Badge></td></tr>))}</tbody>
              </table>
            </div>
          )}
          {r && (
            <>
              <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                <Stat label="VaR 95 % historique (1 j)" value={pct(r.var_95_hist, 2)} />
                <Stat label="VaR 99 % Cornish-Fisher" value={pct(r.var_99_cornish_fisher, 2)} />
                <Stat label="VaR 99 % Monte Carlo (t)" value={pct(r.monte_carlo_99.var, 2)} sub={`ES ${pct(r.monte_carlo_99.es, 2)}`} />
                <Stat label="ES 97,5 % (1 j)" value={pct(r.es_975, 2)} />
                <Stat label="Drawdown max" value={pct(r.max_drawdown)} tone="text-neg" />
                <Stat label="Volatilité ann." value={pct(r.ann_vol)} />
                <Stat label="Bêta vs indice" value={num(r.beta)} />
                <Stat label="Test de Kupiec (VaR 99 %)" value={`${r.var_backtest_kupiec_99.exceptions} / ${num(r.var_backtest_kupiec_99.expected, 1)}`}
                  sub={r.var_backtest_kupiec_99.model_rejected_5pct ? "modèle VaR rejeté" : "dépassements compatibles"} tone={r.var_backtest_kupiec_99.model_rejected_5pct ? "text-neg" : "text-pos"} />
              </div>
              <div className="grid gap-4 lg:grid-cols-2">
                <Panel title="Rendements et VaR 99 % glissante (connue la veille)" kicker="Backtest de la VaR">
                  <Plot watermark height={260} data={[{ ...toXY(r.returns), type: "scatter", mode: "lines", name: "Rendement", line: { color: "#5d6776", width: 0.8 } },
                    { x: toXY(r.rolling_var_99).x, y: toXY(r.rolling_var_99).y.map((v: any) => (v === null ? null : -v)), type: "scatter", mode: "lines", name: "−VaR 99 %", line: { color: "#e5484d", width: 1.2 } }]}
                    layout={{ yaxis: { tickformat: ".1%" } }} />
                </Panel>
                <Panel title="Scénarios de stress (chocs instantanés hypothétiques)" kicker="Stress testing">
                  <Plot height={260} data={[{ type: "bar", orientation: "h", y: r.stress.map((s: any) => s.scenario), x: r.stress.map((s: any) => s.portfolio_return),
                    marker: { color: r.stress.map((s: any) => (s.portfolio_return < -0.2 ? "#e5484d" : "#d9a441")) }, text: r.stress.map((s: any) => pct(s.portfolio_return)), textposition: "auto" }]}
                    layout={{ xaxis: { tickformat: ".0%" }, margin: { l: 130, r: 10, t: 10, b: 30 } }} />
                  <ul className="mt-2 space-y-0.5 text-[11.5px] text-faint">{r.stress.map((s: any) => <li key={s.scenario}>{s.scenario} : {s.description}</li>)}</ul>
                </Panel>
                <Panel title="Pires séquences historiques" kicker="Analyse de scénarios historiques">
                  <table className="data"><thead><tr><th>Fenêtre</th><th>Fin</th><th className="text-right">Rendement</th></tr></thead>
                    <tbody>{["1d", "5d", "21d"].flatMap((k) => r.historical[`worst_${k}`].slice(0, 3).map((x: any, i: number) => (
                      <tr key={k + i}><td>{k}</td><td className="num">{x.end}</td><td className="num text-right text-neg">{pct(x.return, 2)}</td></tr>)))}</tbody></table>
                  {r.historical.by_regime && <p className="mt-2 text-[12px] text-muted">Par régime : {Object.entries(r.historical.by_regime).map(([k, v]: any) => `${k === "1" ? "stress" : "calme"} → vol ${pct(v.ann_vol)} (${pct(v.share)} du temps)`).join(" · ")}</p>}
                </Panel>
                <Panel title="Corrélations des actifs" kicker="Diversification">
                  <Plot height={280} data={[{ z: r.correlation, x: r.labels, y: r.labels, type: "heatmap", colorscale: [[0, "#5b8def"], [0.5, "#11151a"], [1, "#d9a441"]], zmin: -1, zmax: 1 }]}
                    layout={{ margin: { l: 100, r: 10, t: 10, b: 90 } }} />
                </Panel>
              </div>
              <Plot height={160} data={[{ ...toXY(r.drawdown), type: "scatter", mode: "lines", fill: "tozeroy", line: { color: "#e5484d", width: 1 }, fillcolor: "rgba(229,72,77,0.15)" }]} layout={{ yaxis: { tickformat: ".0%" }, showlegend: false }} />
            </>
          )}
        </div>
      </div>
    </>
  );
}
