"use client";
import { useEffect, useRef } from "react";

/** Graphique Plotly charge a la demande (bibliotheque lourde, cote client uniquement). */
export default function Plot({ data, layout, height = 320, watermark = false }:
  { data: any[]; layout?: Record<string, any>; height?: number; watermark?: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    let disposed = false;
    let Plotly: any;
    (async () => {
      Plotly = (await import("plotly.js-dist-min")).default;
      if (disposed || !ref.current) return;
      const base = {
        paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "rgba(0,0,0,0)", height,
        font: { family: "IBM Plex Sans, sans-serif", size: 11.5, color: "#a3acb9" },
        margin: { l: 48, r: 14, t: 14, b: 34 },
        xaxis: { gridcolor: "#1c232c", zerolinecolor: "#2e3743", linecolor: "#2e3743" },
        yaxis: { gridcolor: "#1c232c", zerolinecolor: "#2e3743", linecolor: "#2e3743" },
        legend: { orientation: "h", y: 1.1, x: 0, font: { size: 11 } },
        hoverlabel: { bgcolor: "#161b22", bordercolor: "#2e3743", font: { family: "IBM Plex Mono", size: 11.5 } },
        annotations: watermark ? [{ text: "SIMULATION · DONNÉES SYNTHÉTIQUES", x: 0.5, y: 0.5, xref: "paper", yref: "paper",
          showarrow: false, font: { size: 22, color: "rgba(217,164,65,0.08)", family: "IBM Plex Mono" } }] : [],
      };
      const merged = { ...base, ...layout, xaxis: { ...base.xaxis, ...(layout?.xaxis ?? {}) },
        yaxis: { ...base.yaxis, ...(layout?.yaxis ?? {}) },
        annotations: [...base.annotations, ...(layout?.annotations ?? [])] };
      Plotly.react(ref.current, data, merged, { displaylogo: false, responsive: true,
        modeBarButtonsToRemove: ["lasso2d", "select2d", "autoScale2d"] });
    })();
    return () => {
      disposed = true;
      if (Plotly && ref.current) Plotly.purge(ref.current);
    };
  }, [data, layout, height, watermark]);
  return <div ref={ref} style={{ width: "100%", minHeight: height }} />;
}

export const toXY = (s: [string, number | null][] | null | undefined) => ({
  x: (s ?? []).map((p) => p[0]),
  y: (s ?? []).map((p) => p[1]),
});

export const PALETTE = ["#d9a441", "#5b8def", "#3fb68b", "#c678dd", "#e5484d", "#56b6c2", "#a3acb9", "#e0a33a"];
