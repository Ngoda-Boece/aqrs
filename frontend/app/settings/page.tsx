"use client";
import { Badge, Loading, PageHeader, Panel } from "@/components/ui";
import { useApi } from "@/lib/api";

export default function Settings() {
  const st = useApi<any>("/api/system/status", { refreshInterval: 5000 });
  const cfg = useApi<any>("/api/system/settings");
  const audit = useApi<any>("/api/system/audit?limit=120", { refreshInterval: 8000 });
  const s = st.data;
  return (
    <>
      <PageHeader kicker="15 · Traçabilité" title="System Settings" />
      <div className="grid gap-4 xl:grid-cols-3">
        <Panel title="État du système" kicker="Services">
          {!s ? <Loading /> : (
            <dl className="grid grid-cols-[150px_1fr] gap-y-1.5 text-[13px]">
              <dt className="text-muted">Version</dt><dd className="num">{s.version} ({s.env})</dd>
              <dt className="text-muted">Base de données</dt><dd className="num">{s.database.dialect} <Badge tone={s.database.ok ? "ok" : "error"}>{s.database.ok ? "ok" : "erreur"}</Badge></dd>
              <dt className="text-muted">État partagé</dt><dd className="num">{s.state_backend}</dd>
              <dt className="text-muted">MLflow</dt><dd className="num">{s.mlflow.uri} <Badge tone={s.mlflow.ok ? "ok" : "warning"}>{s.mlflow.ok ? "en ligne" : "local"}</Badge></dd>
              <dt className="text-muted">Mode IA</dt><dd className="num">{s.ai_mode}</dd>
              <dt className="text-muted">Réseau autorisé</dt><dd className="num">{String(s.network_allowed)}</dd>
              <dt className="text-muted">Trading réel</dt><dd><Badge tone="error">désactivé</Badge></dd>
              <dt className="text-muted">Arrêt d'urgence</dt><dd><Badge tone={s.killswitch.engaged ? "error" : "ok"}>{s.killswitch.engaged ? "actif" : "inactif"}</Badge></dd>
              <dt className="text-muted">Piste d'audit</dt><dd className="num">{s.audit.records} enregistrements <Badge tone={s.audit.intact ? "ok" : "error"}>{s.audit.intact ? "chaîne intacte" : "altérée"}</Badge></dd>
            </dl>
          )}
        </Panel>
        <Panel title="Limites de risque" kicker="config/risk_limits.yaml (modification humaine uniquement)">
          {!cfg.data ? <Loading /> : (
            <table className="data"><tbody>{Object.entries(cfg.data.risk_limits).map(([k, v]: any) => (
              <tr key={k}><td className="num text-[12px]">{k}</td><td className="num text-right text-[12px]">{typeof v === "object" ? JSON.stringify(v) : v}</td></tr>))}</tbody></table>
          )}
          <p className="mt-2 text-[11.5px] text-faint">{cfg.data?.note}</p>
        </Panel>
        <Panel title="Permissions des agents" kicker="config/agents.yaml">
          {!cfg.data ? <Loading /> : (
            <table className="data"><tbody>{Object.entries(cfg.data.agents_permissions).map(([k, v]: any) => (
              <tr key={k}><td className="num text-[12px]">{k}</td><td className="num text-[11px] text-muted">{v.join(" · ")}</td></tr>))}</tbody></table>
          )}
        </Panel>
      </div>
      <Panel title="Piste d'audit (chaînée par SHA-256)" kicker="Journal append-only" className="mt-4">
        <div className="max-h-[420px] overflow-auto">
          <table className="data"><thead><tr><th>Horodatage</th><th>Événement</th><th>Acteur</th><th>Détails</th><th>Hash</th></tr></thead>
            <tbody>{(audit.data?.events ?? []).map((e: any) => (
              <tr key={e.hash}><td className="num text-[11.5px] text-muted">{e.ts.slice(0, 19).replace("T", " ")}</td><td className="num text-[12px]">{e.event}</td><td className="text-[12px]">{e.actor}</td>
                <td className="num max-w-[520px] truncate text-[11px] text-faint">{JSON.stringify(e.details)}</td><td className="num text-[11px] text-faint">{e.hash.slice(0, 10)}</td></tr>))}</tbody></table>
        </div>
      </Panel>
    </>
  );
}
