export const pct = (v: number | null | undefined, d = 1) =>
  v === null || v === undefined || !Number.isFinite(v) ? "—" : `${(v * 100).toFixed(d).replace(".", ",")} %`;

export const num = (v: number | null | undefined, d = 2) =>
  v === null || v === undefined || !Number.isFinite(v) ? "—" : v.toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }).replace(/ /g, " ");

export const money = (v: number | null | undefined) =>
  v === null || v === undefined || !Number.isFinite(v) ? "—" : v.toLocaleString("fr-FR", { maximumFractionDigits: 0 }).replace(/ /g, " ");

export const signClass = (v: number | null | undefined) =>
  v === null || v === undefined ? "text-muted" : v > 0 ? "text-pos" : v < 0 ? "text-neg" : "text-ink";

export const METRIC_LABELS: Record<string, string> = {
  total_return: "Rendement total", cagr: "CAGR", ann_vol: "Volatilité ann.", sharpe: "Sharpe", sortino: "Sortino",
  calmar: "Calmar", max_drawdown: "Drawdown max", win_rate: "Taux de réussite", profit_factor: "Profit factor",
  var_95: "VaR 95 % (1 j)", es_975: "ES 97,5 % (1 j)", annual_turnover: "Rotation / an", annual_cost_drag: "Coût annuel",
  bench_beta: "Bêta", bench_alpha_ann: "Alpha ann.", bench_information_ratio: "Ratio d'information",
};
export const PCT_METRICS = new Set(["total_return", "cagr", "ann_vol", "max_drawdown", "win_rate", "var_95", "es_975",
  "annual_cost_drag", "bench_alpha_ann"]);

export const fmtMetric = (k: string, v: any) => (PCT_METRICS.has(k) ? pct(v, 2) : typeof v === "number" ? num(v, 2) : v ?? "—");
