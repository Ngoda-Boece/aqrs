"use client";
import { useEffect, useRef } from "react";

type Bar = { time: string; open: number; high: number; low: number; close: number; volume: number };

/** Chandeliers + moyennes mobiles (TradingView Lightweight Charts). */
export default function CandleChart({ bars, overlays = [], height = 380 }:
  { bars: Bar[]; overlays?: { name: string; color: string; data: [string, number | null][] }[]; height?: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!ref.current || !bars.length) return;
    let chart: any;
    let ro: ResizeObserver | null = null;
    (async () => {
      const lc = await import("lightweight-charts");
      if (!ref.current) return;
      chart = lc.createChart(ref.current, {
        height, layout: { background: { color: "transparent" }, textColor: "#a3acb9", fontFamily: "IBM Plex Mono" },
        grid: { vertLines: { color: "#161c23" }, horzLines: { color: "#161c23" } },
        rightPriceScale: { borderColor: "#2e3743" }, timeScale: { borderColor: "#2e3743" },
        crosshair: { mode: 0 },
        watermark: undefined,
      } as any);
      const candles = chart.addSeries(lc.CandlestickSeries, {
        upColor: "#3fb68b", downColor: "#e5484d", borderVisible: false, wickUpColor: "#3fb68b", wickDownColor: "#e5484d",
      });
      candles.setData(bars.map((b) => ({ time: b.time, open: b.open, high: b.high, low: b.low, close: b.close })));
      const vol = chart.addSeries(lc.HistogramSeries, { priceScaleId: "vol", color: "#2e3743", priceFormat: { type: "volume" } });
      chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
      vol.setData(bars.map((b) => ({ time: b.time, value: b.volume, color: b.close >= b.open ? "#3fb68b33" : "#e5484d33" })));
      for (const o of overlays) {
        const s = chart.addSeries(lc.LineSeries, { color: o.color, lineWidth: 1, priceLineVisible: false, lastValueVisible: false });
        s.setData(o.data.filter((p) => p[1] !== null).map((p) => ({ time: p[0], value: p[1] as number })));
      }
      chart.timeScale().fitContent();
      ro = new ResizeObserver(() => ref.current && chart.applyOptions({ width: ref.current.clientWidth }));
      ro.observe(ref.current);
    })();
    return () => {
      ro?.disconnect();
      chart?.remove();
    };
  }, [bars, overlays, height]);
  return <div ref={ref} style={{ width: "100%", height }} />;
}
