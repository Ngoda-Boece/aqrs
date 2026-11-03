"use client";
import { Badge, Loading, PageHeader, Panel } from "@/components/ui";
import { useApi } from "@/lib/api";

export default function DataManagement() {
  const sources = useApi<any>("/api/data/sources");
  const inst = useApi<any>("/api/data/instruments");
  const q = useApi<any>("/api/data/quality");
  const quality = Object.fromEntries((q.data?.reports ?? []).map((r: any) => [r.symbol, r]));
  return (
    <>
      <PageHeader kicker="14 · Traçabilité" title="Data Management" />
      <Panel title="Fournisseurs de données (connecteurs interchangeables)" kicker="Market Data Agent">
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          {(sources.data?.sources ?? []).map((s: any) => (
            <div key={s.id} className="rounded border border-line-2 p-3">
              <div className="flex items-center justify-between"><span className="text-[13.5px] text-ink-strong">{s.label}</span>
                <Badge tone={s.real === false ? "warning" : s.real ? "info" : "idle"}>{s.real === false ? "simulé" : s.real ? "réel" : "import"}</Badge></div>
              <p className="mt-1.5 text-[12px] leading-snug text-muted">{s.note}</p>
              <div className="num mt-1.5 text-[11px] text-faint">réseau : {s.network ? "requis" : "non"}</div>
            </div>
          ))}
        </div>
        <p className="mt-3 text-[12px] text-muted">Données réelles : <code className="num">uv run aqrs research "…" --source yahoo</code> (Internet requis, cache Parquet local). L'interface affiche par défaut le jeu synthétique.</p>
      </Panel>
      <Panel title="Instruments et contrôle qualité" kicker="Validation automatique" className="mt-4">
        {!inst.data ? <Loading /> : (
          <div className="overflow-x-auto">
            <table className="data">
              <thead><tr><th>Symbole</th><th>Nom</th><th>Classe</th><th>Secteur</th><th>Calendrier</th><th className="text-right">Lignes</th><th>Début</th><th>Fin</th><th>Radiation</th><th className="text-right">Score</th><th>Constats</th></tr></thead>
              <tbody>{inst.data.instruments.map((i: any) => {
                const r = quality[i.symbol];
                return (
                  <tr key={i.symbol}>
                    <td className="num text-[12.5px] text-ink-strong">{i.symbol}</td><td className="text-[12.5px] text-muted">{i.name}</td><td>{i.asset_class}</td><td className="text-muted">{i.sector}</td>
                    <td className="num">{i.calendar === "D" ? "7j/7" : "ouvrés"}</td><td className="num text-right">{i.rows}</td><td className="num text-[12px]">{i.start}</td><td className="num text-[12px]">{i.end}</td>
                    <td>{i.delisted_at ? <Badge tone="error">{i.delisted_at}</Badge> : "—"}</td>
                    <td className={`num text-right ${r?.score >= 90 ? "text-pos" : "text-warn"}`}>{r?.score ?? "…"}</td>
                    <td className="text-[11.5px] text-muted">{(r?.issues ?? []).map((x: any) => `${x.check} (${x.count})`).join(" · ")}</td>
                  </tr>);
              })}</tbody>
            </table>
          </div>
        )}
        <p className="mt-3 text-[12px] leading-relaxed text-muted">Contrôles : doublons, horodatages, barres manquantes, NaN, prix ≤ 0, incohérences OHLC, rendements extrêmes (z robuste), prix figés, splits non déclarés, ajustements dividendes/splits.
          Aucune valeur manquante n'est interpolée (cela inventerait des prix).</p>
      </Panel>
    </>
  );
}
