"use client";
import { useState } from "react";
import { Badge, ErrorBox, JobState, Loading, PageHeader, Panel } from "@/components/ui";
import { post, useApi, useJob } from "@/lib/api";
import { num } from "@/lib/fmt";

export default function Models() {
  const { data, mutate, isLoading } = useApi<any>("/api/models?probe=true");
  const test = useJob<any>();
  const [testModel, setTestModel] = useState("qwen3.5-2b");
  const [edit, setEdit] = useState<Record<string, string>>({});
  const [err, setErr] = useState<any>(null);
  const reg = data?.registry;
  const assign = async (agent: string) => {
    setErr(null);
    try { await post("/api/models/assign", { agent, chain: edit[agent].split(",").map((s) => s.trim()).filter(Boolean) }); mutate(); }
    catch (e) { setErr(e); }
  };
  return (
    <>
      <PageHeader kicker="03 · Pilotage" title="Local AI Model Manager">
        <button className="btn" onClick={() => mutate()}>Sonder à nouveau</button>
      </PageHeader>
      <p className="mb-4 max-w-[920px] text-[13px] leading-relaxed text-muted">
        AQRS détecte les modèles réellement présents sur ce PC (aucun téléchargement). « Pi » n'est pas un modèle : c'est l'agent de code
        qui utilise les modèles d'Ollama. Les calculs financiers ne dépendent jamais des LLM ; le mode <span className="num">none</span> (gabarits déterministes) termine toujours chaque chaîne.
      </p>
      {err && <ErrorBox error={err} />}
      {isLoading || !data ? <Loading label="Sonde d'Ollama et de LM Studio" /> : (
        <>
          <div className="grid gap-4 lg:grid-cols-2">
            {Object.entries(data.probe).filter(([k]) => k !== "none").map(([k, p]: any) => (
              <Panel key={k} title={`${k} — ${p.base_url}`} kicker={p.kind} right={<Badge tone={p.reachable ? "ok" : "error"}>{p.reachable ? `en ligne${p.version ? " · v" + p.version : ""}` : "injoignable"}</Badge>}>
                {p.error && <p className="mb-2 text-[12px] text-neg">{p.error}</p>}
                <ul className="num space-y-0.5 text-[12px]">{p.models.map((m: any) => (
                  <li key={m.name} className="flex justify-between gap-2"><span>{m.name}</span><span className="text-faint">{m.parameter_size ?? ""} {m.quantization ?? ""} {m.size_gb ? `${m.size_gb} Go` : ""}</span></li>))}</ul>
                {p.loaded?.length > 0 && <p className="mt-2 text-[12px] text-brass">En mémoire : {p.loaded.map((l: any) => l.name).join(", ")}</p>}
                {p.undeclared?.length > 0 && <p className="mt-2 text-[11.5px] text-faint">Présents mais non déclarés dans config/models.yaml : {p.undeclared.join(", ")}</p>}
              </Panel>
            ))}
          </div>
          <Panel title="Registre des modèles" kicker="Model Registry + Capability Manager" className="mt-4">
            <table className="data">
              <thead><tr><th>Clé</th><th>Fournisseur</th><th>Nom</th><th className="text-right">Paramètres</th><th className="text-right">RAM ~</th><th className="text-right">Contexte</th><th>Capacités</th><th>Disponible</th></tr></thead>
              <tbody>{reg.models.map((m: any) => (
                <tr key={m.key}><td className="num text-[12px] text-ink-strong">{m.key}</td><td>{m.provider}</td><td className="num text-[12px] text-muted">{m.name}</td>
                  <td className="num text-right">{m.params_b ? `${m.params_b} B` : "—"}</td><td className="num text-right">{m.ram_gb ? `${m.ram_gb} Go` : "—"}</td><td className="num text-right">{m.context || "—"}</td>
                  <td className="text-[11.5px] text-muted">{m.capabilities.join(", ")}</td>
                  <td>{m.on_demand ? <Badge tone="warning">à la demande</Badge> : <Badge tone={m.available ? "ok" : "error"}>{m.available ? "oui" : "non"}</Badge>}</td></tr>))}</tbody>
            </table>
            <p className="mt-2 text-[12px] text-faint">PC : 16 Go de RAM, GPU 2 Go → un seul modèle 9B chargé à la fois ; qwen3.8 27B (16,5 Go) est exclu, deepseek-r1 14B et gpt-oss 20B sont « à la demande » (jamais choisis automatiquement).</p>
          </Panel>
          <div className="mt-4 grid gap-4 xl:grid-cols-[1.3fr_1fr]">
            <Panel title="Affectation des modèles aux agents" kicker="Model Router — chaîne de repli">
              <table className="data">
                <thead><tr><th>Agent</th><th>Chaîne actuelle</th><th>Modifier (clés séparées par des virgules)</th></tr></thead>
                <tbody>{Object.entries(reg.agents).filter(([a]) => !a.startsWith("_")).map(([a, chain]: any) => (
                  <tr key={a}><td className="num text-[12px]">{a}</td><td className="num text-[12px] text-brass">{chain.join(" → ")}</td>
                    <td><div className="flex gap-1.5"><input className="input w-40 text-[12px]" placeholder={chain.join(", ")} value={edit[a] ?? ""} onChange={(e) => setEdit({ ...edit, [a]: e.target.value })} />
                      <button className="btn" disabled={!edit[a]} onClick={() => assign(a)}>OK</button></div></td></tr>))}</tbody>
              </table>
            </Panel>
            <div className="space-y-4">
              <Panel title="Tester un modèle" kicker="Appel structuré (JSON validé)">
                <div className="flex flex-wrap items-center gap-2">
                  <select className="input" value={testModel} onChange={(e) => setTestModel(e.target.value)}>{reg.models.map((m: any) => <option key={m.key}>{m.key}</option>)}</select>
                  <button className="btn btn-primary" disabled={test.running} onClick={() => test.start("/api/models/test", { model: testModel })}>Tester</button>
                  <JobState status={test.status} elapsed={test.elapsed} error={test.error} />
                </div>
                {test.result && (
                  <div className="mt-3 text-[12.5px]">
                    <div className="num text-muted">{test.result.model} · LLM utilisé : {test.result.used_llm ? "oui" : "non"} · {test.result.latency_s} s · {test.result.tokens_in}+{test.result.tokens_out} jetons</div>
                    <p className="mt-1.5 text-ink">{test.result.answer}</p>
                  </div>
                )}
              </Panel>
              <Panel title="Usage et coûts" kicker="Usage Monitor · Token & Cost Tracker">
                <table className="data"><thead><tr><th>Modèle</th><th className="text-right">Appels</th><th className="text-right">Succès</th><th className="text-right">Jetons</th><th className="text-right">Latence moy.</th><th className="text-right">Coût</th></tr></thead>
                  <tbody>{Object.entries(data.usage.by_model).map(([k, u]: any) => (
                    <tr key={k}><td className="num text-[12px]">{k}</td><td className="num text-right">{u.calls}</td><td className="num text-right">{num(u.success_rate * 100, 0)} %</td>
                      <td className="num text-right">{u.tokens_in + u.tokens_out}</td><td className="num text-right">{num(u.avg_latency_s, 1)} s</td><td className="num text-right">{num(u.cost_eur, 2)} €</td></tr>))}</tbody></table>
                <p className="mt-2 text-[11.5px] text-faint">Modèles locaux : coût API nul (électricité et temps de calcul non comptés).</p>
              </Panel>
            </div>
          </div>
        </>
      )}
    </>
  );
}
