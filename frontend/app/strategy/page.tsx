"use client";
import { useEffect, useState } from "react";
import BacktestView from "@/components/BacktestView";
import { ErrorBox, Loading, PageHeader, Panel, SyntheticNote } from "@/components/ui";
import { post, useApi } from "@/lib/api";

const EXPLAIN: Record<string, string> = {
  ts_momentum: "Chaque actif est acheté si son rendement 12-1 est positif (vendu sinon), avec une taille inversement proportionnelle à sa volatilité.",
  cs_momentum: "On classe les actifs par rendement 12-1 et on détient les k meilleurs.",
  ma_crossover: "Position longue quand la moyenne mobile courte est au-dessus de la longue.",
  mean_reversion_z: "Achat quand le prix s'écarte fortement sous sa moyenne mobile (z-score < −seuil), sortie au retour vers la moyenne.",
  rsi_reversion: "Achat en survente (RSI < seuil bas), sortie en surachat.",
  pairs_trading: "Écart entre deux actifs cointégrés : on vend le plus cher et on achète le moins cher quand l'écart est extrême. Le ratio de couverture est estimé sur le passé seulement.",
  inverse_vol: "Allocation inversement proportionnelle à la volatilité récente.",
  equal_weight: "Poids égaux, rebalancés.",
  buy_and_hold: "Achat initial équipondéré, aucun rebalancement.",
  lookahead_cheat: "PIÈGE : utilise le rendement futur. Montre à quoi ressemble un backtest « trop beau » et pourquoi la Compliance le bloque.",
};

export default function StrategyBuilder() {
  const { data } = useApi<any>("/api/strategies");
  const [name, setName] = useState("ts_momentum");
  const [params, setParams] = useState<Record<string, any>>({});
  const [rebalance, setRebalance] = useState("D");
  const [lag, setLag] = useState(1);
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const spec = data?.strategies.find((s: any) => s.name === name);
  useEffect(() => { setParams(spec?.params ?? {}); setRes(null); }, [name, spec]);

  const run = async () => {
    setBusy(true); setErr(null);
    try { setRes(await post("/api/backtest", { strategy: name, params, rebalance, execution_lag: lag })); }
    catch (e) { setErr(e); setRes(null); }
    finally { setBusy(false); }
  };

  return (
    <>
      <PageHeader kicker="06 · Recherche" title="Strategy Builder" />
      <SyntheticNote />
      <div className="grid gap-4 xl:grid-cols-[380px_1fr]">
        <Panel title="Construire une stratégie" kicker="Registre de stratégies causales">
          {!data ? <Loading /> : (
            <>
              <label className="kicker">Stratégie</label>
              <select className="input mt-1 w-full" value={name} onChange={(e) => setName(e.target.value)}>
                {data.strategies.map((s: any) => <option key={s.name} value={s.name}>{s.name} — {s.family}</option>)}
              </select>
              <p className="mt-2 text-[12.5px] leading-relaxed text-muted">{EXPLAIN[name]}</p>
              <div className="mt-3 grid grid-cols-2 gap-3">
                {Object.entries(params).map(([k, v]) => (
                  <div key={k}>
                    <label className="kicker">{k}</label>
                    <input className="input mt-1 w-full" value={String(v)}
                      onChange={(e) => setParams({ ...params, [k]: isNaN(Number(e.target.value)) ? e.target.value : Number(e.target.value) })} />
                  </div>
                ))}
                <div>
                  <label className="kicker">Rebalancement</label>
                  <select className="input mt-1 w-full" value={rebalance} onChange={(e) => setRebalance(e.target.value)}>
                    <option value="D">Quotidien</option><option value="W">Hebdomadaire</option><option value="M">Mensuel</option><option value="Q">Trimestriel</option>
                  </select>
                </div>
                <div>
                  <label className="kicker">Délai d'exécution (barres)</label>
                  <input className="input mt-1 w-full" type="number" min={0} value={lag} onChange={(e) => setLag(Number(e.target.value))} />
                </div>
              </div>
              {lag < 1 && <p className="mt-2 text-[12px] text-warn">Un délai de 0 signifie exécuter au prix qui a servi à calculer le signal : le moteur le refuse (look-ahead).</p>}
              {spec?.param_grid && Object.keys(spec.param_grid).length > 0 && (
                <p className="mt-3 text-[12px] text-faint">Grille explorée par le walk-forward (Research Lab) : {JSON.stringify(spec.param_grid)}</p>
              )}
              <button className="btn btn-primary mt-4" onClick={run} disabled={busy}>{busy ? "Calcul…" : "Backtester"}</button>
              {err && <div className="mt-3"><ErrorBox error={err} /></div>}
            </>
          )}
        </Panel>
        <div>{res ? <BacktestView res={res} split="2021-01-01" /> : <Panel><p className="text-[13px] text-muted">Configurez la stratégie puis lancez un backtest. Univers : {data?.default_universe?.join(", ")} (le titre radié SYN_DLST est inclus pour éviter le biais du survivant).</p></Panel>}</div>
      </div>
    </>
  );
}
