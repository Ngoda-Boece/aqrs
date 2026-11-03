"""Generateur de marche SYNTHETIQUE, reproductible (graine fixe), multi-actifs.

Ces donnees ne sont PAS des donnees de marche reelles. Elles sont concues pour avoir des proprietes
connues a l'avance, ce qui permet de verifier que les methodes de recherche les retrouvent :

* deux regimes de volatilite (calme / stress) suivant une chaine de Markov -> test de la detection de regimes ;
* une structure factorielle (marche + secteur + idiosyncratique) -> test de la PCA et des modeles factoriels ;
* une paire cointegree (SYN_PAIR_A / SYN_PAIR_B, ecart Ornstein-Uhlenbeck) -> test de cointegration ;
* un actif a momentum persistant (SYN_TREND) et un actif mean-reverting (SYN_MEANREV) ;
* des dividendes et un split (SYN_TECH1, split 4:1) -> test des ajustements ;
* un titre radie en cours de periode (SYN_DLST) -> test du biais du survivant ;
* FX, crypto (7 jours sur 7), indice, ETF, taux (rendement en %), series macro mensuelles.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

SOURCE = "SYNTHETIC"


@dataclass
class InstrumentSpec:
    symbol: str
    name: str
    asset_class: str
    sector: str = "none"
    beta: float = 1.0
    sector_beta: float = 0.5
    idio_vol: float = 0.012
    drift: float = 0.0002
    start_price: float = 100.0
    calendar: str = "B"  # B = jours ouvres, D = 7j/7
    meta: dict = field(default_factory=dict)


UNIVERSE: list[InstrumentSpec] = [
    InstrumentSpec("SYN_TECH1", "Synthetic Tech One", "equity", "tech", 1.25, 0.8, 0.016, 0.00012, 400.0,
                   meta={"split": {"date_frac": 0.55, "ratio": 4}, "div_yield": 0.006}),
    InstrumentSpec("SYN_TECH2", "Synthetic Tech Two", "equity", "tech", 1.15, 0.7, 0.015, 0.00008, 120.0, meta={"div_yield": 0.0}),
    InstrumentSpec("SYN_BANK1", "Synthetic Bank One", "equity", "fin", 1.10, 0.8, 0.013, 0.00020, 60.0, meta={"div_yield": 0.035}),
    InstrumentSpec("SYN_BANK2", "Synthetic Bank Two", "equity", "fin", 1.05, 0.8, 0.013, 0.00018, 45.0, meta={"div_yield": 0.03}),
    InstrumentSpec("SYN_UTIL1", "Synthetic Utility One", "equity", "util", 0.55, 0.6, 0.009, 0.00015, 80.0, meta={"div_yield": 0.04}),
    InstrumentSpec("SYN_ENER1", "Synthetic Energy One", "equity", "energy", 0.95, 0.9, 0.018, 0.00010, 70.0, meta={"div_yield": 0.045}),
    InstrumentSpec("SYN_TREND", "Synthetic Trend Asset", "equity", "tech", 0.9, 0.4, 0.012, 0.0, 50.0, meta={"momentum": True}),
    InstrumentSpec("SYN_MEANREV", "Synthetic Mean-Reverting Asset", "equity", "util", 0.3, 0.2, 0.0, 0.0, 30.0, meta={"meanrev": True}),
    InstrumentSpec("SYN_PAIR_A", "Synthetic Pair Leg A", "equity", "energy", 0.9, 0.8, 0.010, 0.00015, 55.0),
    InstrumentSpec("SYN_PAIR_B", "Synthetic Pair Leg B", "equity", "energy", 0.9, 0.8, 0.0, 0.0, 0.0, meta={"pair_of": "SYN_PAIR_A"}),
    InstrumentSpec("SYN_DLST", "Synthetic Delisted Co", "equity", "fin", 1.4, 0.9, 0.025, -0.0004, 25.0, meta={"delist_frac": 0.62}),
    InstrumentSpec("SYN_IDX", "Synthetic Equity Index", "index", "none", 1.0, 0.0, 0.0015, 0.00004, 4000.0),
    InstrumentSpec("SYN_ETF_EQ", "Synthetic World Equity ETF", "etf", "none", 0.95, 0.0, 0.002, 0.00003, 90.0, meta={"div_yield": 0.018}),
    InstrumentSpec("SYN_ETF_BOND", "Synthetic Aggregate Bond ETF", "etf", "none", -0.15, 0.0, 0.003, 0.00008, 100.0, meta={"div_yield": 0.03}),
    InstrumentSpec("SYN_ETF_GOLD", "Synthetic Gold ETF", "etf", "none", 0.05, 0.0, 0.009, 0.00015, 170.0),
    InstrumentSpec("SYN_EURUSD", "Synthetic EUR/USD", "fx", "none", 0.1, 0.0, 0.005, 0.0, 1.10),
    InstrumentSpec("SYN_BTC", "Synthetic Bitcoin", "crypto", "none", 1.6, 0.0, 0.035, 0.0002, 20000.0, calendar="D"),
    InstrumentSpec("SYN_UST10Y", "Synthetic 10Y Yield (%)", "rate", "none", 0.0, 0.0, 0.0, 0.0, 3.0, meta={"rate": True}),
]

# Matrice de transition des regimes (0 = calme, 1 = stress) : persistance forte, comme sur les marches reels.
REGIME_TRANSITION = np.array([[0.985, 0.015], [0.04, 0.96]])
REGIME_VOL = np.array([0.008, 0.022])  # volatilite quotidienne du facteur marche
REGIME_DRIFT = np.array([0.00045, -0.0010])


def _simulate_regimes(n: int, rng: np.random.Generator) -> np.ndarray:
    states = np.zeros(n, dtype=int)
    u = rng.random(n)
    for t in range(1, n):
        states[t] = int(u[t] < REGIME_TRANSITION[states[t - 1], 1])
    return states


def _ohlc_from_close(close: np.ndarray, daily_vol: np.ndarray, rng: np.random.Generator) -> tuple:
    prev = np.concatenate([[close[0]], close[:-1]])
    gap = rng.normal(0, 0.25, len(close)) * daily_vol
    open_ = prev * np.exp(gap)
    span = np.abs(rng.normal(0, 1, len(close))) * daily_vol * 0.8
    high = np.maximum(open_, close) * np.exp(span)
    low = np.minimum(open_, close) * np.exp(-np.abs(rng.normal(0, 1, len(close))) * daily_vol * 0.8)
    return open_, high, low


@dataclass
class SyntheticMarket:
    prices: dict[str, pd.DataFrame]
    regimes: pd.Series  # regime vrai (verite terrain) pour evaluer les detecteurs
    factors: pd.DataFrame
    macro: pd.DataFrame
    fundamentals: dict[str, pd.DataFrame]
    instruments: list[InstrumentSpec]
    seed: int

    @property
    def symbols(self) -> list[str]:
        return list(self.prices)

    def close_panel(self, adjusted: bool = True, symbols: list[str] | None = None) -> pd.DataFrame:
        col = "adj_close" if adjusted else "close"
        # Par defaut : actifs cotes en jours ouvres et dont la serie est un PRIX (le taux 10 ans est un rendement
        # en %, ses variations relatives n'ont pas de sens comme rendement d'investissement).
        syms = symbols or [s for s in self.prices if self.spec(s).calendar == "B" and self.spec(s).asset_class != "rate"]
        return pd.DataFrame({s: self.prices[s][col] for s in syms})

    def spec(self, symbol: str) -> InstrumentSpec:
        return next(i for i in self.instruments if i.symbol == symbol)


def generate_market(seed: int = 42, start: str = "2015-01-01", end: str = "2024-12-31") -> SyntheticMarket:
    rng = np.random.default_rng(seed)
    bdays = pd.bdate_range(start, end, tz="UTC", name="ts")
    alldays = pd.date_range(start, end, freq="D", tz="UTC", name="ts")
    n = len(bdays)

    regimes = _simulate_regimes(n, rng)
    mkt = rng.normal(REGIME_DRIFT[regimes], REGIME_VOL[regimes])
    sectors = {s: rng.normal(0, 0.006, n) * np.where(regimes == 1, 1.8, 1.0) for s in ["tech", "fin", "util", "energy"]}
    vol_scale = np.where(regimes == 1, 1.6, 1.0)

    prices: dict[str, pd.DataFrame] = {}
    log_returns: dict[str, np.ndarray] = {}

    for spec in UNIVERSE:
        if spec.meta.get("pair_of") or spec.meta.get("rate") or spec.calendar == "D":
            continue
        eps = rng.normal(0, spec.idio_vol, n) * vol_scale
        eps -= eps.mean()  # bruit centre : la derive realisee correspond aux parametres declares
        sect = sectors.get(spec.sector, np.zeros(n))
        r = spec.drift + spec.beta * mkt + spec.sector_beta * sect + eps
        if spec.meta.get("momentum"):
            # Rendement AR(1) a dependance longue : drift lent qui persiste plusieurs mois.
            slow = np.zeros(n)
            for t in range(1, n):
                slow[t] = 0.995 * slow[t - 1] + rng.normal(0, 0.00006)
            r = r + slow
        if spec.meta.get("meanrev"):
            # Prix log Ornstein-Uhlenbeck autour d'une moyenne fixe : forte reversion.
            x = np.zeros(n)
            for t in range(1, n):
                x[t] = x[t - 1] + 0.06 * (0.0 - x[t - 1]) + rng.normal(0, 0.011) * vol_scale[t]
            r = np.diff(np.concatenate([[0.0], x])) + spec.beta * mkt * 0.3
        log_returns[spec.symbol] = r

    # Jambe B cointegree : log B = log A + mu + spread OU
    a = np.cumsum(log_returns["SYN_PAIR_A"])
    spread = np.zeros(n)
    for t in range(1, n):
        spread[t] = spread[t - 1] + 0.08 * (0.0 - spread[t - 1]) + rng.normal(0, 0.012)
    log_b = a + np.log(52.0 / 55.0) + spread
    log_returns["SYN_PAIR_B"] = np.diff(np.concatenate([[np.log(55.0)], np.log(55.0) + log_b]))

    for spec in UNIVERSE:
        if spec.symbol not in log_returns:
            continue
        r = log_returns[spec.symbol]
        start_px = 52.0 if spec.symbol == "SYN_PAIR_B" else spec.start_price
        div_yield = spec.meta.get("div_yield", 0.0)
        idx = bdays
        dividends = np.zeros(n)
        if div_yield > 0:
            dividends[np.arange(40, n, 63)] = 1.0  # un dividende par trimestre (~63 jours ouvres)
        # Prix "brut" : le cours chute du dividende le jour ex. Construction par recurrence.
        close = np.empty(n)
        close[0] = start_px
        div_amt = np.zeros(n)
        for t in range(1, n):
            gross = close[t - 1] * np.exp(r[t])
            if dividends[t]:
                div_amt[t] = round(gross * div_yield / 4, 4)
            close[t] = gross - div_amt[t]
        split_factor = np.ones(n)
        if "split" in spec.meta:
            k = int(n * spec.meta["split"]["date_frac"])
            ratio = spec.meta["split"]["ratio"]
            close[k:] = close[k:] / ratio
            div_amt[k:] = div_amt[k:] / ratio
            split_factor[k] = ratio
        daily_vol = spec.idio_vol * vol_scale + abs(spec.beta) * REGIME_VOL[regimes]
        o, h, lo = _ohlc_from_close(close, daily_vol, rng)
        h = np.maximum(h, close)
        lo = np.minimum(lo, close)
        base_vol = 1e6 * (100.0 / max(start_px, 1)) ** 0.5
        volume = np.round(base_vol * np.exp(rng.normal(0, 0.3, n)) * (1 + 1.5 * regimes) * split_factor.cumprod())
        df = pd.DataFrame(
            {"open": o, "high": h, "low": lo, "close": close, "volume": volume, "dividend": div_amt, "split": split_factor},
            index=idx,
        )
        from .corporate_actions import adjust_prices

        df["adj_close"] = adjust_prices(df)
        if "delist_frac" in spec.meta:
            k = int(n * spec.meta["delist_frac"])
            # Chute finale avant radiation (faillite) puis plus aucune cotation.
            crash = np.linspace(1.0, 0.08, 30)
            df.iloc[k - 30 : k, df.columns.get_indexer(["open", "high", "low", "close", "adj_close"])] *= crash[:, None]
            df = df.iloc[:k]
            spec.meta["delisted_at"] = str(df.index[-1].date())
        df["source"] = SOURCE
        prices[spec.symbol] = df[["open", "high", "low", "close", "adj_close", "volume", "dividend", "split", "source"]]

    # Taux 10 ans : processus de Vasicek, en pourcentage. Pas de dividende.
    y = np.empty(n)
    y[0] = 2.2
    for t in range(1, n):
        y[t] = y[t - 1] + 0.01 * (3.0 - y[t - 1]) + rng.normal(0, 0.045) * vol_scale[t] - 0.02 * mkt[t] * 10
    o, h, lo = _ohlc_from_close(y, np.full(n, 0.01), rng)
    prices["SYN_UST10Y"] = pd.DataFrame(
        {"open": o, "high": np.maximum(h, y), "low": np.minimum(lo, y), "close": y, "adj_close": y,
         "volume": 0.0, "dividend": 0.0, "split": 1.0, "source": SOURCE}, index=bdays)

    # Crypto : 7j/7, plus volatile, regime aligne sur les jours ouvres (report le week-end).
    reg_daily = pd.Series(regimes, index=bdays).reindex(alldays).ffill().fillna(0).astype(int).to_numpy()
    mkt_daily = pd.Series(mkt, index=bdays).reindex(alldays).fillna(0.0).to_numpy()
    btc = next(s for s in UNIVERSE if s.symbol == "SYN_BTC")
    noise_b = rng.standard_t(4, len(alldays))
    noise_b -= noise_b.mean()
    rb = btc.drift + btc.beta * mkt_daily + noise_b * btc.idio_vol * np.where(reg_daily == 1, 1.7, 1.0) / np.sqrt(2)
    cb = btc.start_price * np.exp(np.cumsum(rb))
    o, h, lo = _ohlc_from_close(cb, np.full(len(cb), btc.idio_vol), rng)
    prices["SYN_BTC"] = pd.DataFrame(
        {"open": o, "high": np.maximum(h, cb), "low": np.minimum(lo, cb), "close": cb, "adj_close": cb,
         "volume": np.round(np.exp(rng.normal(10, 0.4, len(cb)))), "dividend": 0.0, "split": 1.0, "source": SOURCE},
        index=alldays)

    factors = pd.DataFrame({"MKT": mkt, **{f"SECT_{k.upper()}": v for k, v in sectors.items()}}, index=bdays)
    macro = _generate_macro(bdays, regimes, rng)
    fundamentals = _generate_fundamentals(rng, prices)
    return SyntheticMarket(prices, pd.Series(regimes, index=bdays, name="regime"), factors, macro, fundamentals,
                           UNIVERSE, seed)


def _generate_macro(bdays: pd.DatetimeIndex, regimes: np.ndarray, rng: np.random.Generator) -> pd.DataFrame:
    """Series macro mensuelles synthetiques (inflation, taux directeur, PIB, chomage, PMI)."""
    months = pd.date_range(bdays[0], bdays[-1], freq="ME", tz="UTC", name="ts")
    stress = pd.Series(regimes, index=bdays).resample("ME").mean().reindex(months).fillna(0).to_numpy()
    m = len(months)
    cpi = np.empty(m)
    cpi[0] = 1.8
    policy = np.empty(m)
    policy[0] = 0.5
    unemp = np.empty(m)
    unemp[0] = 5.5
    for t in range(1, m):
        cpi[t] = cpi[t - 1] + 0.05 * (2.5 - cpi[t - 1]) + rng.normal(0, 0.18) + (0.6 if 60 < t < 85 else 0) * 0.08
        policy[t] = max(0.0, policy[t - 1] + 0.25 * np.sign(cpi[t - 1] - 2.5) * (rng.random() < 0.35) - 0.5 * (stress[t] > 0.6))
        unemp[t] = unemp[t - 1] + 0.03 * (4.5 - unemp[t - 1]) + 0.35 * stress[t] - 0.1 * (1 - stress[t]) + rng.normal(0, 0.08)
    gdp = 2.2 - 4.0 * stress + rng.normal(0, 0.4, m)
    pmi = 51 - 8 * stress + rng.normal(0, 1.2, m)
    return pd.DataFrame({"SYN_CPI_YOY": cpi, "SYN_POLICY_RATE": policy, "SYN_GDP_GROWTH": gdp,
                         "SYN_UNEMPLOYMENT": unemp, "SYN_PMI": pmi}, index=months)


def _generate_fundamentals(rng: np.random.Generator, prices: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Etats financiers annuels fictifs (en millions) pour les actions synthetiques."""
    out: dict[str, pd.DataFrame] = {}
    for spec in UNIVERSE:
        if spec.asset_class != "equity" or spec.symbol not in prices:
            continue
        years = list(range(2015, 2025))
        rev0 = rng.uniform(2_000, 40_000)
        growth = {"tech": 0.12, "fin": 0.05, "util": 0.03, "energy": 0.04}.get(spec.sector, 0.05)
        margin = {"tech": 0.22, "fin": 0.25, "util": 0.12, "energy": 0.10}.get(spec.sector, 0.12)
        rows = []
        rev = rev0
        for y in years:
            rev *= 1 + growth + rng.normal(0, 0.04)
            ebit = rev * (margin + rng.normal(0, 0.02))
            net = ebit * 0.75 - rev * 0.01
            assets = rev * rng.uniform(1.0, 1.6)
            debt = assets * rng.uniform(0.15, 0.45)
            equity = assets * rng.uniform(0.3, 0.5)
            cfo = net * rng.uniform(0.9, 1.3)
            capex = rev * rng.uniform(0.03, 0.08)
            rows.append({"year": y, "revenue": rev, "ebit": ebit, "net_income": net, "total_assets": assets,
                         "total_debt": debt, "equity": equity, "cash": assets * 0.08, "cfo": cfo, "capex": capex,
                         "shares": rng.uniform(200, 2000) if y == 2015 else None, "current_assets": assets * 0.35,
                         "current_liabilities": assets * 0.22, "interest_expense": debt * 0.04})
        df = pd.DataFrame(rows).set_index("year")
        df["shares"] = df["shares"].ffill()
        df["source"] = SOURCE
        out[spec.symbol] = df
    return out
