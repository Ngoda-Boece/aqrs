"use client";
import type { ReactNode } from "react";
import { METRIC_LABELS, fmtMetric, signClass } from "@/lib/fmt";

export function PageHeader({ kicker, title, children }: { kicker: string; title: string; children?: ReactNode }) {
  return (
    <header className="mb-5 flex flex-wrap items-end justify-between gap-3 border-b border-line pb-4">
      <div>
        <div className="kicker">{kicker}</div>
        <h1 className="mt-1 text-[22px] font-semibold tracking-tight text-ink-strong">{title}</h1>
      </div>
      {children && <div className="flex flex-wrap items-center gap-2">{children}</div>}
    </header>
  );
}

export function Panel({ title, kicker, children, right, className = "" }:
  { title?: string; kicker?: string; children: ReactNode; right?: ReactNode; className?: string }) {
  return (
    <section className={`panel ${className}`}>
      {(title || right) && (
        <div className="flex items-center justify-between gap-2 border-b border-line px-4 py-2.5">
          <div>
            {kicker && <div className="kicker">{kicker}</div>}
            {title && <h2 className="text-[13.5px] font-medium text-ink-strong">{title}</h2>}
          </div>
          {right}
        </div>
      )}
      <div className="overflow-x-auto p-4">{children}</div>
    </section>
  );
}

export function Stat({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: string }) {
  return (
    <div className="panel px-4 py-3">
      <div className="kicker">{label}</div>
      <div className={`num mt-1.5 text-[21px] ${tone ?? "text-ink-strong"}`}>{value}</div>
      {sub && <div className="mt-0.5 text-[12px] text-muted">{sub}</div>}
    </div>
  );
}

const STATUS_STYLE: Record<string, string> = {
  completed: "border-pos/40 text-pos", approved: "border-pos/40 text-pos", ok: "border-pos/40 text-pos", done: "border-pos/40 text-pos",
  idle: "border-line-2 text-muted", vetoed: "border-neg/50 text-neg", failed: "border-neg/50 text-neg", error: "border-neg/50 text-neg",
  running: "border-brass/50 text-brass", thinking: "border-info/50 text-info", queued: "border-brass/40 text-brass",
  warning: "border-warn/50 text-warn", info: "border-info/40 text-info", blocking: "border-neg/50 text-neg",
};

export function Badge({ children, tone }: { children: ReactNode; tone?: string }) {
  const k = String(tone ?? children).toLowerCase();
  return (
    <span className={`num inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10.5px] uppercase tracking-wider ${STATUS_STYLE[k] ?? "border-line-2 text-muted"}`}>
      {(k === "running" || k === "thinking" || k === "queued") && <span className="pulse h-1.5 w-1.5 rounded-full bg-current" />}
      {children}
    </span>
  );
}

export function SyntheticNote({ children }: { children?: ReactNode }) {
  return (
    <div className="synthetic-hatch mb-4 rounded border border-brass-dim/60 px-3 py-2 text-[12.5px] text-[#e9d9b6]">
      <span className="num mr-2 text-[10.5px] uppercase tracking-widest text-brass">Données synthétiques</span>
      {children ?? "Séries simulées (graine 42) aux propriétés connues : elles ne représentent aucun marché réel. Les performances affichées sont des simulations."}
    </div>
  );
}

export function ErrorBox({ error }: { error: any }) {
  if (!error) return null;
  return (
    <div className="rounded border border-neg/50 bg-neg/10 px-3 py-2 text-[13px] text-[#f3b3b5]">
      {String(error.message ?? error)}
    </div>
  );
}

export function Loading({ label = "Chargement" }: { label?: string }) {
  return <div className="num py-8 text-center text-[12px] text-muted"><span className="pulse">●</span> {label}…</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="rounded border border-dashed border-line-2 px-4 py-8 text-center text-[13px] text-muted">{children}</div>;
}

export function MetricsTable({ is, oos, keys }: { is?: Record<string, any>; oos: Record<string, any>; keys?: string[] }) {
  const ks = keys ?? Object.keys(METRIC_LABELS).filter((k) => k in oos);
  return (
    <table className="data">
      <thead><tr><th>Métrique</th>{is && <th className="text-right">In-sample</th>}<th className="text-right">Out-of-sample</th></tr></thead>
      <tbody>
        {ks.map((k) => (
          <tr key={k}>
            <td className="text-muted">{METRIC_LABELS[k] ?? k}</td>
            {is && <td className="num text-right">{fmtMetric(k, is[k])}</td>}
            <td className={`num text-right ${k === "sharpe" || k === "cagr" ? signClass(oos[k]) : ""}`}>{fmtMetric(k, oos[k])}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function JobState({ status, elapsed, error }: { status: string; elapsed: number; error?: string | null }) {
  if (status === "idle") return null;
  return (
    <div className="flex items-center gap-2 text-[12px] text-muted">
      <Badge tone={status}>{status}</Badge>
      <span className="num">{elapsed}s</span>
      {error && <span className="text-neg">{error}</span>}
    </div>
  );
}
