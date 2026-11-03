"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { useState } from "react";
import { post, useApi } from "@/lib/api";

const NAV: { group: string; items: [string, string, string][] }[] = [
  { group: "Pilotage", items: [["/", "Executive Dashboard", "01"], ["/agents", "AI Agents Control Center", "02"], ["/models", "Local AI Model Manager", "03"]] },
  { group: "Recherche", items: [["/market", "Market Overview", "04"], ["/research", "Quant Research Lab", "05"], ["/strategy", "Strategy Builder", "06"],
    ["/backtest", "Backtesting Studio", "07"], ["/ml", "Machine Learning Lab", "08"]] },
  { group: "Allocation & risque", items: [["/portfolio", "Portfolio Optimization", "09"], ["/risk", "Risk Management Center", "10"], ["/paper", "Paper Trading Terminal", "11"]] },
  { group: "Traçabilité", items: [["/experiments", "Experiment History", "12"], ["/reports", "Research Reports", "13"], ["/data", "Data Management", "14"], ["/settings", "System Settings", "15"]] },
];

function KillSwitch({ engaged, reason, refresh }: { engaged: boolean; reason?: string; refresh: () => void }) {
  const [busy, setBusy] = useState(false);
  const toggle = async () => {
    setBusy(true);
    try {
      if (engaged) await post("/api/system/killswitch/release", { confirm: true });
      else await post("/api/system/killswitch/engage", { reason: "Arrêt général depuis l'interface" });
      refresh();
    } finally {
      setBusy(false);
    }
  };
  return (
    <button onClick={toggle} disabled={busy} title={engaged ? reason : "Stoppe tous les workflows et le paper trading"}
      className={`num flex items-center gap-2 rounded border px-3 py-1.5 text-[11px] uppercase tracking-widest ${engaged
        ? "border-neg bg-neg text-white" : "border-neg/60 text-neg hover:bg-neg/10"}`}>
      <span className={`h-2 w-2 rounded-full ${engaged ? "pulse bg-white" : "bg-neg"}`} />
      {engaged ? "Arrêt actif — relâcher" : "Arrêt général"}
    </button>
  );
}

export default function Shell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const { data: st, mutate } = useApi<any>("/api/system/status", { refreshInterval: 5000 });
  const ks = st?.killswitch?.engaged;
  return (
    <div className="flex min-h-screen">
      <aside className="sticky top-0 hidden h-screen w-[248px] shrink-0 flex-col border-r border-line bg-[#0d1014] lg:flex">
        <div className="border-b border-line px-5 py-4">
          <div className="num text-[15px] font-medium tracking-[0.2em] text-brass">AQRS</div>
          <div className="mt-0.5 text-[11.5px] leading-tight text-muted">Autonomous Quant Research System</div>
        </div>
        <nav className="flex-1 overflow-y-auto px-2 py-3">
          {NAV.map((g) => (
            <div key={g.group} className="mb-3">
              <div className="kicker px-3 pb-1.5 text-faint">{g.group}</div>
              {g.items.map(([href, label, n]) => {
                const active = href === "/" ? path === "/" : path.startsWith(href);
                return (
                  <Link key={href} href={href}
                    className={`group flex items-center gap-2.5 rounded px-3 py-1.5 text-[13px] ${active ? "bg-panel-2 text-ink-strong" : "text-muted hover:text-ink"}`}>
                    <span className={`num text-[10px] ${active ? "text-brass" : "text-faint"}`}>{n}</span>
                    <span className="truncate">{label}</span>
                  </Link>
                );
              })}
            </div>
          ))}
        </nav>
        <div className="border-t border-line px-5 py-3 text-[11px] leading-relaxed text-faint">
          Paper trading uniquement.<br />Aucun ordre réel n'est transmis.
        </div>
      </aside>
      <div className="flex min-w-0 flex-1 flex-col overflow-x-clip">
        <div className="sticky top-0 z-20 flex flex-wrap items-center gap-3 border-b border-line bg-[#0b0d10]/95 px-5 py-2 backdrop-blur">
          <span className="synthetic-hatch num rounded border border-brass-dim/60 px-2 py-0.5 text-[10.5px] uppercase tracking-widest text-brass">
            Source : synthétique · graine 42
          </span>
          <span className="num text-[11px] text-muted">
            DB {st?.database?.dialect ?? "…"} · état {st?.state_backend ?? "…"} · MLflow {st?.mlflow?.ok ? "en ligne" : st ? "local" : "…"} · IA {st?.ai_mode ?? "…"}
          </span>
          <span className="num text-[11px] text-muted">audit {st?.audit?.intact ? `intact (${st.audit.records})` : st ? "ALTÉRÉ" : "…"}</span>
          <div className="ml-auto flex items-center gap-2">
            <span className="num rounded border border-line-2 px-2 py-0.5 text-[10.5px] uppercase tracking-widest text-muted">Live trading : off</span>
            <KillSwitch engaged={!!ks} reason={st?.killswitch?.reason} refresh={() => mutate()} />
          </div>
        </div>
        {ks && (
          <div className="border-b border-neg/60 bg-neg/15 px-5 py-2 text-[13px] text-[#f6c2c4]">
            Arrêt d'urgence actif ({st?.killswitch?.reason}) : aucun workflow, aucune tâche et aucun ordre simulé ne peut démarrer.
          </div>
        )}
        <main className="mx-auto w-full max-w-[1500px] flex-1 px-5 py-6">{children}</main>
      </div>
    </div>
  );
}
