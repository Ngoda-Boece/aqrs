"use client";
import { Badge, Loading, PageHeader, Panel } from "@/components/ui";
import { useApi } from "@/lib/api";

const FLOW = ["orchestrator", "market_data", "technical", "quant", "ml", "portfolio", "risk", "compliance"];

export default function Agents() {
  const { data } = useApi<any>("/api/agents", { refreshInterval: 2500 });
  const agents: any[] = data?.agents ?? [];
  const byId = Object.fromEntries(agents.map((a) => [a.agent, a]));
  return (
    <>
      <PageHeader kicker="02 · Pilotage" title="AI Agents Control Center" />
      <p className="mb-4 max-w-[900px] text-[13px] leading-relaxed text-muted">
        Chaque agent n'a accès qu'aux outils listés dans <code className="num">config/agents.yaml</code>. Il appelle son modèle
        IA à travers le routeur (chaîne de repli, le dernier maillon étant le mode sans IA). Le Risk Manager et la Compliance
        disposent d'un veto chiffré qu'aucun autre agent ne peut lever.
      </p>
      <Panel title="Workflow de recherche (13 étapes)" kicker="Central Orchestrator — LangGraph">
        <div className="flex flex-wrap items-center gap-2">
          {FLOW.map((id, i) => {
            const a = byId[id];
            return (
              <div key={id} className="flex items-center gap-2">
                <div className={`rounded border px-3 py-2 ${a?.status && a.status !== "idle" ? "border-brass/70 bg-brass/10" : "border-line-2"}`}>
                  <div className="text-[12.5px] text-ink-strong">{a?.title ?? id}</div>
                  <div className="mt-0.5 flex items-center gap-1.5"><Badge>{a?.status ?? "idle"}</Badge><span className="num text-[10.5px] text-faint">{a?.task ?? ""}</span></div>
                </div>
                {i < FLOW.length - 1 && <span className="text-faint">→</span>}
              </div>
            );
          })}
        </div>
      </Panel>
      {!data ? <Loading /> : (
        <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {agents.map((a) => (
            <div key={a.agent} className="panel p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="text-[14px] font-medium text-ink-strong">{a.title}</div>
                  <div className="mt-0.5 text-[12.5px] leading-snug text-muted">{a.role}</div>
                </div>
                <Badge>{a.status}</Badge>
              </div>
              <dl className="mt-3 grid grid-cols-[92px_1fr] gap-y-1 text-[12px]">
                <dt className="text-faint">Modèles</dt>
                <dd className="num">{a.model_chain.map((m: string, i: number) => (
                  <span key={m} className={a.quarantined.includes(m) ? "text-neg line-through" : i === 0 ? "text-brass" : "text-muted"}>{m}{i < a.model_chain.length - 1 ? " → " : ""}</span>))}</dd>
                <dt className="text-faint">Dernier modèle</dt><dd className="num">{a.model ?? "—"}</dd>
                <dt className="text-faint">Exécutions</dt><dd className="num">{a.runs} · erreurs {a.errors}</dd>
                <dt className="text-faint">Dernier résultat</dt><dd className="num truncate">{a.last_result ?? "—"}</dd>
                <dt className="text-faint">Outils</dt><dd className="num text-[11px] text-muted">{a.permissions.join(" · ")}</dd>
              </dl>
              {a.last_error && <div className="mt-2 rounded border border-neg/40 bg-neg/10 px-2 py-1 text-[11.5px] text-[#f3b3b5]">{a.last_error}</div>}
            </div>
          ))}
        </div>
      )}
      <Panel title="Journal des événements" kicker="Derniers 150" className="mt-4">
        <div className="max-h-[360px] overflow-auto">
          <table className="data">
            <thead><tr><th>Heure (UTC)</th><th>Agent</th><th>Statut</th><th>Tâche / résultat</th></tr></thead>
            <tbody>
              {(data?.events ?? []).map((e: any, i: number) => (
                <tr key={i}><td className="num text-[12px] text-muted">{e.ts?.slice(11)}</td><td>{e.agent}</td><td>{e.status && <Badge>{e.status}</Badge>}</td>
                  <td className="num text-[12px] text-muted">{e.task ?? e.last_error ?? e.model ?? ""}</td></tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </>
  );
}
