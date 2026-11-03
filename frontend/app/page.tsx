"use client";
import Link from "next/link";
import Plot, { toXY } from "@/components/Plot";
import { Badge, Empty, ErrorBox, Loading, PageHeader, Panel, Stat, SyntheticNote } from "@/components/ui";
import { useApi } from "@/lib/api";
import { num, pct, signClass } from "@/lib/fmt";

export default function Dashboard() {
  const exps = useApi<any>("/api/experiments");
  const agents = useApi<any>("/api/agents", { refreshInterval: 4000 });
  const models = useApi<any>("/api/models");
  const mkt = useApi<any>("/api/market/overview");

  const list: any[] = exps.data?.experiments ?? [];
  const completed = list.filter((e) => e.status === "completed").length;
  const vetoed = list.filter((e) => e.status === "vetoed").length;
  const active = (agents.data?.agents ?? []).filter((a: any) => a.status !== "idle").length;
  const avail = (models.data?.registry?.models ?? []).filter((m: any) => m.available && m.provider !== "none").length;
  const best = [...list].filter((e) => e.status === "completed" && e.sharpe_oos != null).sort((a, b) => b.sharpe_oos - a.sharpe_oos)[0];
  const idx = mkt.data?.assets?.find((a: any) => a.symbol === "SYN_IDX");
  const regime = mkt.data?.regime;

  return (
    <>
      <PageHeader kicker="01 · Pilotage" title="Executive Dashboard">
        <Link href="/research" className="btn btn-primary">Nouvelle recherche</Link>
      </PageHeader>
      <SyntheticNote />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <Stat label="Expériences" value={list.length} sub={`${completed} validées · ${vetoed} bloquées`} />
        <Stat label="Meilleur Sharpe OOS validé" value={best ? num(best.sharpe_oos) : "—"} sub={best?.strategy ?? "aucune expérience validée"} tone={signClass(best?.sharpe_oos)} />
        <Stat label="Agents actifs" value={`${active} / 10`} sub="mise à jour toutes les 4 s" />
        <Stat label="Modèles locaux détectés" value={avail} sub="Ollama + LM Studio" />
        <Stat label="Indice synthétique" value={idx ? num(idx.last, 0) : "—"} sub={idx ? `1 an : ${pct(idx.chg_1y)}` : ""} tone={signClass(idx?.chg_1y)} />
        <Stat label="Régime de volatilité" value={regime ? (regime.current === 1 ? "Stress" : "Calme") : "—"}
          sub="HMM 2 états sur l'indice" tone={regime?.current === 1 ? "text-neg" : "text-pos"} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-[1.6fr_1fr]">
        <Panel title="Dernières expériences" kicker="Traçabilité" right={<Link href="/experiments" className="text-[12px] text-brass">Tout voir →</Link>}>
          {exps.error && <ErrorBox error={exps.error} />}
          {!exps.data ? <Loading /> : list.length === 0 ? <Empty>Aucune expérience. Lancez une recherche ou la démo (<code>uv run aqrs demo</code>).</Empty> : (
            <div className="overflow-x-auto">
              <table className="data">
                <thead><tr><th>Identifiant</th><th>Étude</th><th>Statut</th><th className="text-right">Sharpe IS</th><th className="text-right">Sharpe OOS</th><th className="text-right">DD max OOS</th></tr></thead>
                <tbody>
                  {list.slice(0, 9).map((e) => (
                    <tr key={e.id}>
                      <td className="num text-[12px]"><Link className="text-brass hover:underline" href={`/experiments/${e.id}`}>{e.id.slice(4, 19)}</Link></td>
                      <td className="max-w-[340px] truncate">{e.name}</td>
                      <td><Badge>{e.status}</Badge></td>
                      <td className="num text-right">{num(e.sharpe_is)}</td>
                      <td className={`num text-right ${signClass(e.sharpe_oos)}`}>{num(e.sharpe_oos)}</td>
                      <td className="num text-right text-neg">{pct(e.mdd_oos)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Panel>
        <Panel title="Agents" kicker="État en direct" right={<Link href="/agents" className="text-[12px] text-brass">Centre de contrôle →</Link>}>
          {!agents.data ? <Loading /> : (
            <ul className="divide-y divide-line">
              {agents.data.agents.map((a: any) => (
                <li key={a.agent} className="flex items-center justify-between py-1.5">
                  <span className="text-[13px]">{a.title}</span>
                  <span className="flex items-center gap-2">
                    <span className="num text-[11px] text-faint">{a.model_chain?.[0]}</span>
                    <Badge>{a.status}</Badge>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Panel title="Régime détecté sur l'indice (750 dernières séances)" kicker="Technical Research Agent">
          {regime ? (
            <Plot height={220} watermark data={[{ ...toXY(regime.series), type: "scatter", mode: "lines", line: { shape: "hv", color: "#d9a441", width: 1.2 }, fill: "tozeroy", fillcolor: "rgba(229,72,77,0.12)", name: "1 = stress" }]}
              layout={{ yaxis: { tickvals: [0, 1], ticktext: ["calme", "stress"], range: [-0.1, 1.1] } }} />
          ) : <Loading />}
        </Panel>
        <Panel title="Comment lire ce tableau de bord" kicker="Pédagogie">
          <ul className="space-y-2 text-[13px] leading-relaxed text-muted">
            <li><span className="text-ink">In-sample (IS)</span> : période qui a servi à choisir les paramètres. <span className="text-ink">Out-of-sample (OOS)</span> : période jamais vue, seule mesure honnête.</li>
            <li><span className="text-ink">Bloquée</span> : le Risk Manager (limites chiffrées) ou la Compliance (biais détecté) a opposé un veto. Aucun agent ne peut le lever.</li>
            <li>Un Sharpe OOS positif n'est pas une preuve : regardez la p-value Newey-West et le Deflated Sharpe dans le rapport.</li>
            <li>Les commentaires des LLM ne contiennent jamais de chiffres calculés par eux : tous les chiffres viennent du moteur Python.</li>
          </ul>
        </Panel>
      </div>
    </>
  );
}
