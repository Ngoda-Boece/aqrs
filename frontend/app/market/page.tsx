"use client";
import { useMemo, useState } from "react";
import CandleChart from "@/components/CandleChart";
import Plot from "@/components/Plot";
import { Badge, ErrorBox, Loading, PageHeader, Panel, SyntheticNote } from "@/components/ui";
import { useApi } from "@/lib/api";
import { num, pct, signClass } from "@/lib/fmt";

function Spark({ values }: { values: number[] }) {
  if (!values?.length) return null;
  const min = Math.min(...values), max = Math.max(...values);
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * 80},${22 - ((v - min) / (max - min || 1)) * 20}`).join(" ");
  const up = values[values.length - 1] >= values[0];
  return <svg width="80" height="24"><polyline points={pts} fill="none" stroke={up ? "#3fb68b" : "#e5484d"} strokeWidth="1.2" /></svg>;
}

export default function Market() {
  const { data, error } = useApi<any>("/api/market/overview");
  const [sym, setSym] = useState("SYN_TECH1");
  const bars = useApi<any>(`/api/data/ohlcv/${sym}`);
  const overlays = useMemo(() => bars.data?.indicators ? [
    { name: "SMA 50", color: "#d9a441", data: bars.data.indicators.sma_50 },
    { name: "SMA 200", color: "#5b8def", data: bars.data.indicators.sma_200 },
  ] : [], [bars.data]);
  const st = bars.data?.state;

  return (
    <>
      <PageHeader kicker="04 · Recherche" title="Market Overview" />
      <SyntheticNote />
      {error && <ErrorBox error={error} />}
      <div className="grid gap-4 xl:grid-cols-[1.25fr_1fr]">
        <Panel title="Univers" kicker={data ? `Au ${data.as_of}` : ""}>
          {!data ? <Loading /> : (
            <div className="max-h-[560px] overflow-auto">
              <table className="data">
                <thead><tr><th>Actif</th><th>Classe</th><th className="text-right">Dernier</th><th className="text-right">1 j</th><th className="text-right">1 mois</th><th className="text-right">1 an</th><th className="text-right">Vol 1 an</th><th>120 j</th></tr></thead>
                <tbody>
                  {data.assets.map((a: any) => (
                    <tr key={a.symbol} onClick={() => setSym(a.symbol)} className={`cursor-pointer ${sym === a.symbol ? "bg-panel-2" : ""}`}>
                      <td><div className="num text-[12.5px] text-ink-strong">{a.symbol}</div><div className="text-[11px] text-faint">{a.name}</div></td>
                      <td className="text-muted">{a.asset_class}{a.delisted && <span className="ml-1"><Badge tone="error">radié</Badge></span>}</td>
                      <td className="num text-right">{num(a.last, a.last > 100 ? 0 : 2)}</td>
                      <td className={`num text-right ${signClass(a.chg_1d)}`}>{a.asset_class === "rate" ? num(a.chg_1d * 100, 2) : pct(a.chg_1d, 2)}</td>
                      <td className={`num text-right ${signClass(a.chg_1m)}`}>{a.asset_class === "rate" ? `${num(a.chg_1m, 2)} pt` : pct(a.chg_1m)}</td>
                      <td className={`num text-right ${signClass(a.chg_1y)}`}>{pct(a.chg_1y)}</td>
                      <td className="num text-right text-muted">{pct(a.vol_1y)}</td>
                      <td><Spark values={a.sparkline} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
        <div className="space-y-4">
          <Panel title={`${sym} — chandeliers, SMA 50 / 200`} kicker="Lightweight Charts">
            {bars.error && <ErrorBox error={bars.error} />}
            {!bars.data ? <Loading /> : <CandleChart bars={bars.data.bars} overlays={overlays} height={330} />}
          </Panel>
          {st && (
            <Panel title="État technique (descriptif, non prédictif)" kicker="Technical Research Agent">
              <div className="grid grid-cols-2 gap-x-6 gap-y-1.5 text-[13px] sm:grid-cols-4">
                <div><div className="kicker">RSI 14</div><div className="num">{num(st.rsi_14, 1)}</div></div>
                <div><div className="kicker">%B Bollinger</div><div className="num">{num(st.bb_pct_b, 2)}</div></div>
                <div><div className="kicker">Momentum 12-1</div><div className={`num ${signClass(st.mom_12_1)}`}>{pct(st.mom_12_1)}</div></div>
                <div><div className="kicker">Vol 21 j ann.</div><div className="num">{pct(st.vol_21_ann)}</div></div>
                <div><div className="kicker">ATR / prix</div><div className="num">{pct(st.atr_pct, 2)}</div></div>
                <div><div className="kicker">MACD hist.</div><div className={`num ${signClass(st.macd_hist)}`}>{num(st.macd_hist, 3)}</div></div>
                <div><div className="kicker">Au-dessus SMA 200</div><div className="num">{st.above_sma200 ? "oui" : "non"}</div></div>
              </div>
            </Panel>
          )}
        </div>
      </div>
      {data && (
        <div className="mt-4 grid gap-4 lg:grid-cols-[1.3fr_1fr]">
          <Panel title="Corrélations des rendements journaliers (252 dernières séances)" kicker="Structure du marché">
            <Plot height={430} data={[{ z: data.correlation.matrix, x: data.correlation.labels, y: data.correlation.labels, type: "heatmap",
              colorscale: [[0, "#5b8def"], [0.5, "#11151a"], [1, "#d9a441"]], zmin: -1, zmax: 1 }]}
              layout={{ margin: { l: 100, r: 10, t: 10, b: 100 }, xaxis: { tickangle: -45 } }} />
          </Panel>
          <Panel title="Régimes de volatilité (HMM sur l'indice)" kicker={data.regime.method}>
            <table className="data">
              <thead><tr><th>État</th><th className="text-right">Part du temps</th><th className="text-right">Rendement ann.</th><th className="text-right">Vol ann.</th><th className="text-right">Durée moy.</th></tr></thead>
              <tbody>
                {data.regime.states.map((s: any) => (
                  <tr key={s.state}><td>{s.state === 0 ? "Calme" : "Stress"}</td><td className="num text-right">{pct(s.share)}</td>
                    <td className={`num text-right ${signClass(s.ann_return)}`}>{pct(s.ann_return)}</td><td className="num text-right">{pct(s.ann_vol)}</td>
                    <td className="num text-right">{num(s.expected_duration_days, 0)} j</td></tr>
                ))}
              </tbody>
            </table>
            <p className="mt-3 text-[12.5px] leading-relaxed text-muted">
              Le HMM « lissé » utilise toute la série pour étiqueter chaque jour : utile pour décrire le passé, interdit en backtest.
              La version filtrée (causale) est utilisée dans les études de cas.
            </p>
          </Panel>
        </div>
      )}
    </>
  );
}
