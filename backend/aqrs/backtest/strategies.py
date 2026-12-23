"""Generateurs de signaux -> poids cibles. Chaque strategie est CAUSALE : poids(t) = f(donnees <= t).

Le registre STRATEGIES permet au Strategy Builder et aux agents de les instancier par nom et parametres.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..quant import indicators as ind


def _vol(prices: pd.DataFrame, n: int = 63) -> pd.DataFrame:
    return prices.pct_change(fill_method=None).rolling(n, min_periods=n // 2).std() * np.sqrt(252)


def buy_and_hold(prices: pd.DataFrame, weights: dict[str, float] | None = None) -> pd.DataFrame:
    """Poids fixes au depart puis AUCUN rebalancement (lignes NaN = pas d'ordre ; les poids derivent)."""
    w = weights or {c: 1 / prices.shape[1] for c in prices.columns}
    out = pd.DataFrame(np.nan, index=prices.index, columns=prices.columns)
    out.iloc[0] = [w.get(c, 0.0) for c in prices.columns]
    return out


def equal_weight(prices: pd.DataFrame) -> pd.DataFrame:
    alive = prices.notna().astype(float)
    return alive.div(alive.sum(axis=1).replace(0, np.nan), axis=0).fillna(0.0)


def inverse_vol(prices: pd.DataFrame, lookback: int = 63) -> pd.DataFrame:
    # Volatilite nulle (cours fige) : actif ecarte. Un poids infini mettrait tout le portefeuille en cash.
    iv = 1 / _vol(prices, lookback).replace(0.0, np.nan)
    return iv.div(iv.sum(axis=1), axis=0).fillna(0.0)


def ts_momentum(prices: pd.DataFrame, lookback: int = 252, skip: int = 21, vol_target: float = 0.10,
                long_only: bool = False, max_weight: float = 0.35) -> pd.DataFrame:
    """Momentum en serie temporelle : signe du rendement 12-1 de chaque actif, dimensionne par volatilite cible."""
    mom = prices.shift(skip) / prices.shift(lookback) - 1
    sig = np.sign(mom)
    if long_only:
        sig = sig.clip(lower=0)
    w = sig * (vol_target / _vol(prices)) / prices.shape[1]
    return w.clip(-max_weight, max_weight).fillna(0.0)


def cs_momentum(prices: pd.DataFrame, lookback: int = 252, skip: int = 21, top_k: int = 3,
                long_short: bool = False) -> pd.DataFrame:
    """Momentum transversal : on achete les k meilleurs rendements 12-1 (et on vend les k pires si long_short)."""
    mom = prices.shift(skip) / prices.shift(lookback) - 1
    rank = mom.rank(axis=1, ascending=False)
    n_alive = mom.notna().sum(axis=1)
    long = (rank <= top_k).astype(float).div(top_k)
    w = long
    if long_short:
        short = (rank > n_alive.to_numpy()[:, None] - top_k).astype(float).div(top_k)
        w = long * 0.5 - short * 0.5
    return w.where(mom.notna(), 0.0).fillna(0.0)


def ma_crossover(prices: pd.DataFrame, fast: int = 50, slow: int = 200) -> pd.DataFrame:
    sig = (prices.rolling(fast).mean() > prices.rolling(slow).mean()).astype(float)
    return sig.div(prices.shape[1]).where(prices.rolling(slow).mean().notna(), 0.0)


def mean_reversion_z(prices: pd.DataFrame, lookback: int = 20, entry: float = 1.5, exit: float = 0.3,
                     long_only: bool = False) -> pd.DataFrame:
    """Retour a la moyenne : achat quand le z-score du prix vs sa moyenne mobile < -entry, sortie quand |z| < exit."""
    logp = np.log(prices)
    z = (logp - logp.rolling(lookback).mean()) / logp.rolling(lookback).std()
    pos = pd.DataFrame(0.0, index=prices.index, columns=prices.columns)
    Z = z.to_numpy()
    P = np.zeros_like(Z)
    for t in range(1, len(Z)):
        prev = P[t - 1]
        cur = prev.copy()
        zt = Z[t]
        cur = np.where(np.isnan(zt), 0.0, cur)
        cur = np.where(zt < -entry, 1.0, cur)
        cur = np.where(~long_only & (zt > entry), -1.0, cur) if not long_only else cur
        cur = np.where(np.abs(zt) < exit, 0.0, cur)
        P[t] = cur
    pos[:] = P
    return pos / prices.shape[1]


def rsi_reversion(prices: pd.DataFrame, n: int = 14, low: float = 30, high: float = 70) -> pd.DataFrame:
    r = prices.apply(lambda c: ind.rsi(c, n))
    sig = pd.DataFrame(np.where(r < low, 1.0, np.where(r > high, 0.0, np.nan)), index=prices.index, columns=prices.columns)
    return sig.ffill().fillna(0.0) / prices.shape[1]


def pairs_trading(prices: pd.DataFrame, leg_a: str, leg_b: str, formation: int = 504, z_window: int = 60,
                  entry: float = 2.0, exit: float = 0.5, refit_every: int = 63, gross: float = 1.0) -> pd.DataFrame:
    """Arbitrage statistique sur une paire. Le ratio de couverture est estime sur une fenetre PASSEE
    (formation) et re-estime periodiquement ; il n'utilise jamais les donnees futures."""
    la, lb = np.log(prices[leg_a]), np.log(prices[leg_b])
    T = len(prices)
    beta = np.full(T, np.nan)
    alpha = np.full(T, np.nan)
    for t in range(formation, T):
        if (t - formation) % refit_every == 0:
            x, y = la.iloc[t - formation: t].to_numpy(), lb.iloc[t - formation: t].to_numpy()
            b, a = np.polyfit(x, y, 1)
        beta[t], alpha[t] = b, a
    spread = lb - (alpha + beta * la)
    z = (spread - spread.rolling(z_window).mean()) / spread.rolling(z_window).std()
    pos = np.zeros(T)
    for t in range(1, T):
        p = pos[t - 1]
        zt = z.iloc[t]
        if np.isnan(zt):
            p = 0.0
        elif p == 0 and zt > entry:
            p = -1.0  # ecart trop haut : vendre B, acheter A
        elif p == 0 and zt < -entry:
            p = 1.0
        elif p != 0 and abs(zt) < exit:
            p = 0.0
        pos[t] = p
    w = pd.DataFrame(0.0, index=prices.index, columns=prices.columns)
    scale = gross / (1 + np.abs(np.nan_to_num(beta)))
    w[leg_b] = pos * scale
    w[leg_a] = -pos * np.nan_to_num(beta) * scale
    return w


def lookahead_cheat(prices: pd.DataFrame) -> pd.DataFrame:
    """STRATEGIE DELIBEREMENT FAUSSE (pedagogique) : utilise le rendement de DEMAIN.
    Sert a demontrer que l'agent Compliance detecte le biais d'anticipation."""
    fwd = prices.pct_change(fill_method=None).shift(-2)  # rendement realise apres execution (lag 1)
    return (fwd > 0).astype(float).div(prices.shape[1])


@dataclass
class StrategySpec:
    name: str
    fn: Callable[..., pd.DataFrame]
    description: str
    params: dict = field(default_factory=dict)
    param_grid: dict = field(default_factory=dict)
    family: str = "other"


STRATEGIES: dict[str, StrategySpec] = {
    "buy_and_hold": StrategySpec("buy_and_hold", buy_and_hold, "Achat-conservation equipondere", family="benchmark"),
    "equal_weight": StrategySpec("equal_weight", equal_weight, "Equipondere rebalance", family="benchmark"),
    "inverse_vol": StrategySpec("inverse_vol", inverse_vol, "Poids inverses a la volatilite", {"lookback": 63},
                                {"lookback": [21, 63, 126]}, family="risk"),
    "ts_momentum": StrategySpec("ts_momentum", ts_momentum, "Momentum en serie temporelle (12-1, vol cible)",
                                {"lookback": 252, "skip": 21, "vol_target": 0.10},
                                {"lookback": [126, 189, 252], "skip": [0, 21]}, family="momentum"),
    "cs_momentum": StrategySpec("cs_momentum", cs_momentum, "Momentum transversal top-k",
                                {"lookback": 252, "skip": 21, "top_k": 3},
                                {"lookback": [126, 252], "top_k": [2, 3, 4]}, family="momentum"),
    "ma_crossover": StrategySpec("ma_crossover", ma_crossover, "Croisement de moyennes mobiles",
                                 {"fast": 50, "slow": 200}, {"fast": [20, 50], "slow": [100, 200]}, family="trend"),
    "mean_reversion_z": StrategySpec("mean_reversion_z", mean_reversion_z, "Retour a la moyenne par z-score",
                                     {"lookback": 20, "entry": 1.5, "exit": 0.3},
                                     {"lookback": [10, 20, 40], "entry": [1.0, 1.5, 2.0]}, family="mean_reversion"),
    "rsi_reversion": StrategySpec("rsi_reversion", rsi_reversion, "Achat en survente RSI",
                                  {"n": 14, "low": 30, "high": 70}, {"low": [25, 30, 35]}, family="mean_reversion"),
    "pairs_trading": StrategySpec("pairs_trading", pairs_trading, "Arbitrage statistique d'une paire cointegree",
                                  {"leg_a": "SYN_PAIR_A", "leg_b": "SYN_PAIR_B", "entry": 2.0, "exit": 0.5},
                                  {"entry": [1.5, 2.0, 2.5], "z_window": [40, 60]}, family="stat_arb"),
    "lookahead_cheat": StrategySpec("lookahead_cheat", lookahead_cheat,
                                    "PIEGE pedagogique : utilise le futur (doit etre bloque)", family="invalid"),
}


def build_weights(name: str, prices: pd.DataFrame, **params) -> pd.DataFrame:
    spec = STRATEGIES[name]
    merged = {**spec.params, **params}
    return spec.fn(prices, **merged)
