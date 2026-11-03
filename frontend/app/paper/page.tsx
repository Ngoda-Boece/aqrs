"use client";
import { useState } from "react";
import Plot, { toXY } from "@/components/Plot";
import { Badge, ErrorBox, JobState, PageHeader, Panel, Stat, SyntheticNote } from "@/components/ui";
import { post, useApi, useJob } from "@/lib/api";
import { money, num, pct, signClass } from "@/lib/fmt";

const ASSETS = ["SYN_TECH1", "SYN_BANK1", "SYN_UTIL1", "SYN_ENER1", "SYN_ETF_EQ", "SYN_ETF_BOND", "SYN_ETF_GOLD", "SYN_EURUSD"];

function Terminal() {
  const [acc, setAcc] = useState<any>(null);
  const [order, setOrder] = useState({ symbol: "SYN_ETF_EQ", side: "buy", quantity: 100 });
  const [log, setLog] = useState<any[]>([]);
  const [err, setErr] = useState<any>(null);
  const act = async (fn: () => Promise<any>) => { setErr(null); try { await fn(); } catch (e) { setErr(e); } };
  const open = () => act(async () => { const r = await post("/api/paper/manual", { initial_cash: 100000 }); setAcc(r); setLog([]); });
  const send = () => act(async () => { const r = await post(`/api/paper/accounts/${acc.account_id}/orders`, order); setAcc({ ...acc, state: r.state }); setLog([r.order, ...log]); });
  const step = (days: number) => act(async () => { const r = await post(`/api/paper/accounts/${acc.account_id}/step?days=${days}`, {}); setAcc({ ...acc, state: r.state, date: r.date }); });
  const s = acc?.state;
  return (
    <Panel title="Terminal manuel" kicker="Ordres simulés au prix de la barre courante (± demi-spread + glissement)">
      {!acc ? <button className="btn btn-primary" onClick={open}>Ouvrir un compte simulé (100 000)</button> : (
        <>
          <div className="num mb-3 flex flex-wrap gap-4 text-[12.5px]">
            <span>Compte <span className="text-brass">{acc.account_id}</span></span><span>Date simulée {acc.date ?? s?.ts?.slice(0, 10)}</span>
            <span>Valeur {money(s?.equity)}</span><span>Cash {money(s?.cash)}</span><span>Levier {num(s?.leverage, 2)}</span>
          </div>
          <div className="flex flex-wrap items-end gap-2">
            <select className="input" value={order.symbol} onChange={(e) => setOrder({ ...order, symbol: e.target.value })}>{ASSETS.map((a) => <option key={a}>{a}</option>)}</select>
            <select className="input" value={order.side} onChange={(e) => setOrder({ ...order, side: e.target.value })}><option value="buy">Achat</option><option value="sell">Vente</option></select>
            <input className="input w-28" type="number" min={1} value={order.quantity} onChange={(e) => setOrder({ ...order, quantity: Number(e.target.value) })} />
            <button className="btn btn-primary" onClick={send}>Envoyer l'ordre simulé</button>
            <button className="btn" onClick={() => step(1)}>+1 jour</button><button className="btn" onClick={() => step(21)}>+1 mois</button>
          </div>
          {err && <div className="mt-3"><ErrorBox error={err} /></div>}
          <div className="mt-3 grid gap-4 lg:grid-cols-2">
            <table className="data"><thead><tr><th>Position</th><th className="text-right">Qté</th><th className="text-right">Prix moyen</th><th className="text-right">Poids</th><th className="text-right">P&L latent</th></tr></thead>
              <tbody>{Object.entries(s?.positions ?? {}).map(([k, p]: any) => (
                <tr key={k}><td className="num">{k}</td><td className="num text-right">{num(p.quantity, 0)}</td><td className="num text-right">{num(p.avg_price)}</td>
                  <td className="num text-right">{pct(p.weight)}</td><td className={`num text-right ${signClass(p.unrealized_pnl)}`}>{money(p.unrealized_pnl)}</td></tr>))}</tbody></table>
            <table className="data"><thead><tr><th>Ordre</th><th>Statut</th><th className="text-right">Prix</th><th>Motif</th></tr></thead>
              <tbody>{log.map((o) => (
                <tr key={o.id}><td className="num text-[12px]">{o.side} {o.quantity} {o.symbol}</td><td><Badge tone={o.status === "filled" ? "ok" : "error"}>{o.status}</Badge></td>
                  <td className="num text-right">{num(o.fill_price)}</td><td className="text-[12px] text-muted">{o.reason ?? ""}</td></tr>))}</tbody></table>
          </div>
        </>
      )}
    </Panel>
  );
}

export default function Paper() {
  const accounts = useApi<any>("/api/paper/accounts");
  const [sel, setSel] = useState<string | null>(null);
  const detail = useApi<any>(sel ? `/api/paper/accounts/${sel}` : null);
  const sim = useJob<any>();
  const [method, setMethod] = useState("risk_parity");
  const eq = detail.data?.equity ?? [];
  return (
    <>
      <PageHeader kicker="11 · Exécution simulée" title="Paper Trading Terminal">
        <Badge tone="error">aucune transaction réelle</Badge>
      </PageHeader>
      <SyntheticNote>Capital virtuel. Les ordres sont exécutés par un courtier simulé ; l'adaptateur de courtier réel est désactivé dans le code (LiveBrokerDisabled). L'arrêt général bloque tous les ordres.</SyntheticNote>
      <div className="grid gap-4 xl:grid-cols-[1fr_1.2fr]">
        <Panel title="Simulation pilotée par une allocation" kicker="Portfolio Manager + contrôles pré-négociation">
          <div className="flex flex-wrap items-end gap-2">
            <select className="input" value={method} onChange={(e) => setMethod(e.target.value)}>{["risk_parity", "min_variance", "hrp", "equal_weight", "max_sharpe"].map((m) => <option key={m}>{m}</option>)}</select>
            <button className="btn btn-primary" disabled={sim.running} onClick={() => sim.start("/api/paper/simulate", { method, start: "2023-01-02" })}>Simuler 2023-2024</button>
            <JobState status={sim.status} elapsed={sim.elapsed} error={sim.error} />
          </div>
          {sim.result && (
            <div className="mt-3 grid grid-cols-2 gap-3">
              <Stat label="Valeur finale" value={money(sim.result.final.equity)} sub={`P&L ${money(sim.result.final.equity - 1_000_000)}`} tone={signClass(sim.result.final.equity - 1_000_000)} />
              <Stat label="Rebalancements" value={sim.result.events.length} sub={`${sim.result.alerts.length} alertes`} />
            </div>
          )}
          <div className="kicker mt-4">Comptes simulés</div>
          <div className="mt-1 max-h-[260px] overflow-auto">
            <table className="data"><thead><tr><th>Compte</th><th>Nom</th><th>Stratégie</th><th className="text-right">Capital initial</th></tr></thead>
              <tbody>{(accounts.data?.accounts ?? []).map((a: any) => (
                <tr key={a.id} className={`cursor-pointer ${sel === a.id ? "bg-panel-2" : ""}`} onClick={() => setSel(a.id)}>
                  <td className="num text-[12px] text-brass">{a.id}</td><td>{a.name}</td><td className="text-muted">{a.strategy}</td><td className="num text-right">{money(a.initial_cash)}</td></tr>))}</tbody></table>
          </div>
          <button className="btn mt-2" onClick={() => accounts.mutate()}>Rafraîchir</button>
        </Panel>
        <Panel title={sel ? `Historique ${sel}` : "Historique du compte"} kicker="P&L, ordres">
          {!detail.data ? <p className="text-[13px] text-muted">Sélectionnez un compte.</p> : (
            <>
              <div className="num mb-2 text-[13px]">P&L simulé : <span className={signClass(detail.data.pnl)}>{money(detail.data.pnl)}</span></div>
              <Plot watermark height={220} data={[{ x: eq.map((e: any) => e.ts.slice(0, 10)), y: eq.map((e: any) => e.equity), type: "scatter", mode: "lines", line: { color: "#d9a441" }, name: "Valeur" }]} />
              <div className="max-h-[220px] overflow-auto">
                <table className="data"><thead><tr><th>Date</th><th>Ordre</th><th>Statut</th><th className="text-right">Prix</th><th className="text-right">Frais</th></tr></thead>
                  <tbody>{detail.data.orders.slice(-80).reverse().map((o: any) => (
                    <tr key={o.id}><td className="num text-[12px]">{o.ts.slice(0, 10)}</td><td className="num text-[12px]">{o.side} {num(o.quantity, 0)} {o.symbol}</td>
                      <td><Badge tone={o.status === "filled" ? "ok" : "error"}>{o.status}</Badge></td><td className="num text-right">{num(o.fill_price)}</td><td className="num text-right">{num(o.fees)}</td></tr>))}</tbody></table>
              </div>
            </>
          )}
        </Panel>
      </div>
      <div className="mt-4"><Terminal /></div>
    </>
  );
}
