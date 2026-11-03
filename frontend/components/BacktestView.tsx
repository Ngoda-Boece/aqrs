"use client";
import Plot, { PALETTE, toXY } from "@/components/Plot";
import { MetricsTable, Panel } from "@/components/ui";
import { num, pct } from "@/lib/fmt";

export const SPLIT_LINE = (split: string) => ({
  shapes: [{ type: "line", x0: split, x1: split, yref: "paper", y0: 0, y1: 1, line: { color: "#e5484d", dash: "dash", width: 1 } }],
  annotations: [{ x: split, y: 1, yref: "paper", text: "hors échantillon →", showarrow: false, xanchor: "left", font: { color: "#e5484d", size: 10.5 } }],
});

export default function BacktestView({ res, split }: { res: any; split: string }) {
  const m = res.metrics;
  return (
    <div className="space-y-4">
      <Panel title="Courbe de capital (nette de coûts) et drawdown" kicker="Simulation">
        <Plot watermark height={300} data={[
          { ...toXY(res.equity), type: "scatter", mode: "lines", name: "Stratégie", line: { color: "#d9a441", width: 1.8 } },
          ...(res.benchmark ? [{ ...toXY(res.benchmark), type: "scatter", mode: "lines", name: "Benchmark (indice)", line: { color: "#7d8aa0", width: 1, dash: "dot" } }] : []),
        ]} layout={SPLIT_LINE(split)} />
        <Plot height={150} data={[{ ...toXY(res.drawdown), type: "scatter", mode: "lines", fill: "tozeroy", line: { color: "#e5484d", width: 1 }, fillcolor: "rgba(229,72,77,0.15)", name: "Drawdown" }]}
          layout={{ yaxis: { tickformat: ".0%" }, showlegend: false, margin: { l: 48, r: 14, t: 4, b: 28 } }} />
      </Panel>
      <div className="grid gap-4 lg:grid-cols-2">
        <Panel title="Métriques in-sample / out-of-sample" kicker={`Séparation au ${split}`}>
          <MetricsTable is={m.in_sample} oos={m.out_of_sample} />
        </Panel>
        <div className="space-y-4">
          <Panel title="Sensibilité aux coûts" kicker="Étape 10">
            <table className="data">
              <thead><tr><th>Coûts</th><th className="text-right">pb / transaction</th><th className="text-right">Sharpe</th><th className="text-right">CAGR</th></tr></thead>
              <tbody>{res.cost_sensitivity.map((r: any) => (
                <tr key={r.cost_multiplier}><td>×{r.cost_multiplier}</td><td className="num text-right">{num(r.total_bps_per_side, 1)}</td>
                  <td className="num text-right">{num(r.sharpe)}</td><td className="num text-right">{pct(r.cagr, 2)}</td></tr>))}</tbody>
            </table>
          </Panel>
          <Panel title="Attribution de performance (contribution brute)" kicker="Par actif">
            <div className="max-h-[230px] overflow-auto">
              <table className="data">
                <thead><tr><th>Actif</th><th className="text-right">Contribution</th><th className="text-right">Poids moyen</th></tr></thead>
                <tbody>{res.attribution.filter((r: any) => Math.abs(r.avg_abs_weight) > 1e-4).map((r: any) => (
                  <tr key={r.index}><td className="num">{r.index}</td><td className={`num text-right ${r.contribution >= 0 ? "text-pos" : "text-neg"}`}>{pct(r.contribution, 2)}</td>
                    <td className="num text-right">{pct(r.avg_weight)}</td></tr>))}</tbody>
              </table>
            </div>
          </Panel>
        </div>
      </div>
      {res.weights && Object.keys(res.weights).length > 0 && (
        <Panel title="Poids détenus dans le temps" kicker="Exposition">
          <Plot height={240} data={Object.entries(res.weights).map(([k, v]: any, i) => ({ ...toXY(v), type: "scatter", mode: "lines", name: k, line: { width: 1, color: PALETTE[i % PALETTE.length] } }))}
            layout={{ yaxis: { tickformat: ".0%" } }} />
        </Panel>
      )}
    </div>
  );
}
