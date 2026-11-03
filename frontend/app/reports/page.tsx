"use client";
import { useState } from "react";
import { Empty, Loading, PageHeader, Panel } from "@/components/ui";
import { useApi } from "@/lib/api";

export default function Reports() {
  const { data } = useApi<any>("/api/reports");
  const [sel, setSel] = useState<string | null>(null);
  return (
    <>
      <PageHeader kicker="13 · Traçabilité" title="Research Reports" />
      <p className="mb-4 max-w-[900px] text-[13px] text-muted">
        Chaque workflow produit un rapport Markdown (versionnable) et un rapport HTML autonome avec graphiques, enregistrés dans
        <code className="num"> reports/</code> et dans MLflow. Les rapports de la démonstration sont dans <code className="num">demo/outputs/</code>.
      </p>
      <div className="grid gap-4 xl:grid-cols-[420px_1fr]">
        <Panel title="Rapports" kicker={data ? `${data.reports.length} fichiers` : ""}>
          {!data ? <Loading /> : data.reports.length === 0 ? <Empty>Aucun rapport.</Empty> : (
            <ul className="max-h-[640px] divide-y divide-line overflow-auto">
              {data.reports.map((r: any) => (
                <li key={r.id} className={`cursor-pointer px-1 py-2 ${sel === r.id ? "bg-panel-2" : ""}`} onClick={() => setSel(r.id)}>
                  <div className="text-[13px] text-ink-strong">{r.title.replace("Rapport de recherche - ", "")}</div>
                  <div className="num mt-0.5 flex gap-3 text-[11px] text-faint"><span>{r.id}</span><span>{r.size_kb} ko</span>
                    <a className="text-brass" href={r.md} target="_blank" onClick={(e) => e.stopPropagation()}>.md</a>
                    <a className="text-brass" href={r.html} target="_blank" onClick={(e) => e.stopPropagation()}>.html</a></div>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title={sel ?? "Aperçu"} kicker="Rapport HTML">
          {sel ? <iframe title="rapport" src={`/api/reports/${sel}.html`} className="h-[680px] w-full rounded border border-line bg-[#0b0d10]" /> :
            <p className="text-[13px] text-muted">Sélectionnez un rapport pour l'afficher.</p>}
        </Panel>
      </div>
    </>
  );
}
