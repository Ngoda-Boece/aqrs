"use client";
import Link from "next/link";
import { useState } from "react";
import { Badge, Empty, Loading, PageHeader, Panel } from "@/components/ui";
import { useApi } from "@/lib/api";
import { num, pct, signClass } from "@/lib/fmt";

export default function Experiments() {
  const { data } = useApi<any>("/api/experiments", { refreshInterval: 10000 });
  const [filter, setFilter] = useState("all");
  const list: any[] = (data?.experiments ?? []).filter((e: any) => filter === "all" || e.status === filter);
  return (
    <>
      <PageHeader kicker="12 · Traçabilité" title="Experiment History">
        {["all", "completed", "vetoed", "failed"].map((f) => (
          <button key={f} className={`btn ${filter === f ? "border-brass/70 text-ink-strong" : ""}`} onClick={() => setFilter(f)}>{f}</button>
        ))}
      </PageHeader>
      <Panel>
        {!data ? <Loading /> : list.length === 0 ? <Empty>Aucune expérience.</Empty> : (
          <div className="overflow-x-auto">
            <table className="data">
              <thead><tr><th>Identifiant</th><th>Date (UTC)</th><th>Étude</th><th>Stratégie</th><th>Statut</th><th className="text-right">Sharpe IS</th><th className="text-right">Sharpe OOS</th>
                <th className="text-right">CAGR OOS</th><th>Empreinte données</th><th>Empreinte résultat</th><th>Code</th><th>MLflow</th></tr></thead>
              <tbody>{list.map((e) => (
                <tr key={e.id}>
                  <td className="num text-[12px]"><Link href={`/experiments/${e.id}`} className="text-brass hover:underline">{e.id}</Link></td>
                  <td className="num text-[12px] text-muted">{String(e.created_at).slice(0, 16).replace("T", " ")}</td>
                  <td className="max-w-[300px] truncate">{e.name}</td><td className="num text-[12px]">{e.strategy}</td><td><Badge>{e.status}</Badge></td>
                  <td className="num text-right">{num(e.sharpe_is)}</td><td className={`num text-right ${signClass(e.sharpe_oos)}`}>{num(e.sharpe_oos)}</td>
                  <td className={`num text-right ${signClass(e.cagr_oos)}`}>{pct(e.cagr_oos, 2)}</td>
                  <td className="num text-[11px] text-faint">{e.data_hash?.slice(0, 10)}</td><td className="num text-[11px] text-faint">{e.result_hash?.slice(0, 10) ?? "—"}</td>
                  <td className="num text-[11px] text-faint">{e.code_version}</td><td className="num text-[11px] text-faint">{e.mlflow_run_id ? e.mlflow_run_id.slice(0, 8) : "—"}</td>
                </tr>))}</tbody>
            </table>
          </div>
        )}
      </Panel>
      <p className="mt-3 text-[12px] text-muted">Deux expériences avec la même empreinte de données, les mêmes paramètres et la même graine doivent produire la même empreinte de résultat (contrôle de reproductibilité de la Compliance).</p>
    </>
  );
}
