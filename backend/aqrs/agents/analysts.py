"""Agents 3, 4, 5 - Macro, Fondamental, Technique. Calculs deterministes + commentaire LLM facultatif."""
from __future__ import annotations

import pandas as pd

from ..data.connectors import cached_market
from ..fundamental import analysis as F
from ..quant import indicators, macro
from ..quant.regimes import hmm_regimes
from .base import Agent
from .schemas import MacroView


class MacroAgent(Agent):
    name = "macro"

    def analyse(self, source: str = "synthetic", seed: int = 42, use_llm: bool = False) -> dict:
        if source == "synthetic":
            m = self.tool("data.read", lambda: cached_market(seed).macro)
            growth, infl = "SYN_GDP_GROWTH", "SYN_CPI_YOY"
        else:
            from ..data.connectors import FredConnector

            fred = FredConnector()
            raw = self.tool("data.read", fred.fetch_macro, ["CPIAUCSL", "FEDFUNDS", "UNRATE", "INDPRO"], "2000-01-01", "2100-01-01")
            m = FredConnector.point_in_time(raw).resample("ME").last()
            m["CPI_YOY"] = m["CPIAUCSL"].pct_change(12) * 100
            m["INDPRO_YOY"] = m["INDPRO"].pct_change(12) * 100
            growth, infl = "INDPRO_YOY", "CPI_YOY"
        reg = self.tool("macro.regime", macro.macro_regime, m, growth, infl)
        summ = self.tool("macro.summary", macro.macro_summary, m)
        current = reg["regime"].iloc[-1]
        counts = reg["regime"].value_counts().to_dict()

        def fb() -> MacroView:
            return MacroView(regime_reading=f"Regime macro le plus recent : {current} (classification croissance/inflation "
                                            f"par rapport a leur moyenne 6 mois).",
                             watch_list=list(summ)[:4])

        view = self.think("Tu es economiste. Francais. N'invente aucun chiffre.",
                          f"Regime courant : {current}. Derniers niveaux : {summ}. Donne une lecture prudente.",
                          MacroView, fb, use_llm=use_llm)
        return {"source": source, "current_regime": current, "regime_counts": counts, "summary": summ,
                "regimes": reg, "series": m, "view": view.output.model_dump(), "view_model": view.model}


class FundamentalAgent(Agent):
    name = "fundamental"

    def analyse(self, symbols: list[str] | None = None, seed: int = 42) -> dict:
        mk = cached_market(seed)
        funds = self.tool("data.read", lambda: mk.fundamentals)
        symbols = [s for s in (symbols or list(funds)) if s in funds]
        rows, details = [], {}
        for s in symbols:
            fin = funds[s]
            price = float(mk.prices[s]["close"].iloc[-1])
            r = self.tool("fundamental.ratios", F.ratios, fin, price)
            q = self.tool("fundamental.quality", F.earnings_quality, fin)
            last = r.iloc[-1]
            fcf0 = float(last["fcf"])
            net_debt = float(fin["total_debt"].iloc[-1] - fin["cash"].iloc[-1])
            dcf = self.tool("fundamental.dcf", F.dcf, fcf0=fcf0, growth=float(r["revenue_growth"].tail(3).mean()),
                            years=5, wacc=0.09, terminal_growth=0.02, net_debt=net_debt, shares=float(fin["shares"].iloc[-1]))
            rows.append({"symbol": s, "pe": float(last["pe"]), "ev_ebit": float(last["ev_ebit"]),
                         "roe": float(last["roe"]), "debt_to_equity": float(last["debt_to_equity"]),
                         "fcf_yield": float(last["fcf_yield"]), "dcf_value": float(dcf["value_per_share"]),
                         "price": price, "dcf_upside": float(dcf["value_per_share"] / price - 1),
                         "accruals": float(q["accruals_ratio"].iloc[-1]),
                         "low_quality_flag": bool(q["flag_low_quality"].iloc[-1])})
            details[s] = {"ratios": r, "quality": q, "dcf": dcf}
        table = pd.DataFrame(rows).set_index("symbol") if rows else pd.DataFrame()
        comps = {}
        if len(table) > 2:
            for s in table.index:
                comps[s] = F.comparables(table, s, "ev_ebit")["premium_vs_peers"]
            table["ev_ebit_premium_vs_peers"] = pd.Series(comps)
        return {"table": table, "details": details,
                "note": "Etats financiers SYNTHETIQUES (fictifs) : illustration de la methode, pas une valorisation reelle."}


class TechnicalAgent(Agent):
    name = "technical"

    def analyse(self, prices: dict[str, pd.DataFrame]) -> dict:
        out = {}
        for s, df in prices.items():
            if len(df) < 260:
                continue
            out[s] = self.tool("indicators.state", indicators.describe_state, df)
        return {"states": out, "disclaimer": "Indicateurs descriptifs : aucune valeur predictive garantie."}

    def regimes(self, returns: pd.Series) -> dict:
        res = self.tool("indicators.regimes", hmm_regimes, returns)
        return {k: v for k, v in res.items() if k != "labels"} | {"labels": res["labels"]}
