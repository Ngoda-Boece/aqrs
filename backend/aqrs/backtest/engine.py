"""Moteur de backtest multi-actifs a poids cibles.

Convention temporelle (anti look-ahead) :
  * le signal `target_weights` date t est calcule avec les donnees disponibles a la cloture de t ;
  * l'ordre est execute a la cloture de t + `execution_lag` (lag >= 1, impose) ;
  * le premier rendement gagne grace au signal de t est donc celui de la barre t + lag + 1.
  (Convention prudente : un jour de delai en plus d'une execution "a l'ouverture du lendemain".)
Les poids derivent avec les prix entre deux rebalancements ; les couts sont preleves sur la rotation.
Un titre qui cesse de coter (radiation) est solde a son dernier prix connu (hypothese : la radiation
est annoncee, comme c'est generalement le cas ; en realite la sortie peut se faire a un prix pire).

Calendriers mixtes : un prix absent PENDANT la vie cotee d'un actif (week-end ou jour ferie propre a son
marche, par ex. une action dans un panel qui contient une crypto cotee 7 j/7) n'est PAS une radiation.
La position est gelee (ni achat ni vente, rendement nul), un rebalancement tombant ce jour-la est execute
a la prochaine cotation de l'actif, et le rendement de la reprise est calcule depuis le dernier prix connu. Seule l'absence definitive de prix (plus de `DELIST_GRACE_DAYS`
jours avant la fin du panel) est traitee comme une radiation.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ..core.logs import get_logger
from . import metrics as M

log = get_logger("backtest.engine")


@dataclass
class CostModel:
    commission_bps: float = 1.0  # frais de courtage
    spread_bps: float = 2.0  # ecart achat-vente total ; on paie la moitie a chaque transaction
    slippage_bps: float = 1.0  # impact de marche fixe
    slippage_vol_mult: float = 0.0  # impact additionnel proportionnel a la volatilite quotidienne de l'actif

    def rate(self, daily_vol: np.ndarray | float = 0.0) -> np.ndarray | float:
        return (self.commission_bps + self.spread_bps / 2 + self.slippage_bps) / 1e4 + self.slippage_vol_mult * daily_vol

    def as_dict(self) -> dict:
        return {"commission_bps": self.commission_bps, "spread_bps": self.spread_bps,
                "slippage_bps": self.slippage_bps, "slippage_vol_mult": self.slippage_vol_mult}


ZERO_COST = CostModel(0.0, 0.0, 0.0, 0.0)


@dataclass
class BacktestConfig:
    rebalance: str = "D"  # D | W | M | Q
    execution_lag: int = 1
    costs: CostModel = field(default_factory=CostModel)
    initial_capital: float = 1_000_000.0
    max_gross_leverage: float | None = None
    periods_per_year: int = 252


@dataclass
class BacktestResult:
    returns: pd.Series  # rendement net de la strategie
    gross_returns: pd.Series
    weights: pd.DataFrame  # poids effectivement detenus (apres derive), debut de barre
    turnover: pd.Series
    costs: pd.Series
    equity: pd.Series
    config: BacktestConfig
    benchmark: pd.Series | None = None
    trades: pd.DataFrame | None = None
    ruined_at: pd.Timestamp | None = None  # date ou le capital est tombe a zero (levier, vente a decouvert)

    def metrics(self, start=None, end=None) -> dict:
        r = self.returns.loc[start:end]
        b = self.benchmark.loc[start:end] if self.benchmark is not None else None
        return M.summary(r, b, self.turnover, self.costs, self.config.periods_per_year)

    def split_metrics(self, split_date) -> dict:
        """Separation stricte in-sample (< split) / out-of-sample (>= split)."""
        split = pd.Timestamp(split_date, tz="UTC") if not isinstance(split_date, pd.Timestamp) else split_date
        is_r = self.returns[self.returns.index < split]
        oos_r = self.returns[self.returns.index >= split]
        b = self.benchmark
        return {
            "in_sample": M.summary(is_r, b, self.turnover, self.costs, self.config.periods_per_year),
            "out_of_sample": M.summary(oos_r, b, self.turnover, self.costs, self.config.periods_per_year),
            "split_date": str(split.date()),
        }


DELIST_GRACE_DAYS = 7  # derniere cotation a moins de 7 jours de la fin du panel => simple fin d'echantillon


def _listing_masks(prices: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """(cote, mort) par barre et par actif.

    cote[t, i] : l'actif a un prix a la barre t.
    mort[t, i] : l'actif n'est pas (encore / plus) cote : avant sa premiere cotation, apres sa derniere
    (radiation), ou a sa derniere barre si la radiation est connue (solde au dernier prix).
    Les trous a l'interieur de la periode cotee ne sont ni l'un ni l'autre : la position y est gelee.
    """
    quoted = prices.notna().to_numpy()
    T, N = quoted.shape
    dead = np.zeros((T, N), dtype=bool)
    end = prices.index[-1] if T else None
    for i in range(N):
        pos = np.flatnonzero(quoted[:, i])
        if len(pos) == 0:
            dead[:, i] = True
            continue
        first, last = pos[0], pos[-1]
        dead[:first, i] = True
        delisted = last < T - 1 and (end - prices.index[last]) > pd.Timedelta(days=DELIST_GRACE_DAYS)
        if delisted:
            dead[last:, i] = True  # solde a la cloture de sa derniere cotation
    return quoted, dead


def _returns(prices: pd.DataFrame) -> pd.DataFrame:
    """Rendements simples ; a la reprise apres un trou de cotation, rendement depuis le dernier prix connu."""
    return prices.ffill().pct_change(fill_method=None).where(prices.notna())


def _rebalance_mask(index: pd.DatetimeIndex, freq: str) -> np.ndarray:
    if freq == "D":
        return np.ones(len(index), dtype=bool)
    key = {"W": index.isocalendar().week.to_numpy() + 100 * index.year.to_numpy(),
           "M": index.month.to_numpy() + 100 * index.year.to_numpy(),
           "Q": index.quarter.to_numpy() + 10 * index.year.to_numpy()}[freq]
    mask = np.zeros(len(index), dtype=bool)
    mask[:-1] = key[1:] != key[:-1]  # derniere barre de chaque periode
    mask[-1] = True
    return mask


def run_backtest(prices: pd.DataFrame, target_weights: pd.DataFrame, config: BacktestConfig | None = None,
                 benchmark: pd.Series | None = None) -> BacktestResult:
    cfg = config or BacktestConfig()
    if cfg.execution_lag < 1:
        raise ValueError("execution_lag doit etre >= 1 : executer au prix qui a servi a calculer le signal "
                         "est un biais d'anticipation (look-ahead).")
    prices = prices.sort_index()
    tw = target_weights.reindex(index=prices.index, columns=prices.columns)
    if target_weights.notna().any(axis=None) and not tw.notna().any(axis=None):
        raise ValueError("Aucune date ni aucun actif commun entre les poids cibles et les prix : verifier le fuseau "
                         "horaire et les symboles (le backtest resterait en cash sans le dire).")
    # Un jour sans cotation, le signal d'un actif est souvent NaN : on reprend sa derniere cible connue au lieu
    # de la lire comme "poids 0" (ce qui ferait vendre l'actif chaque week-end dans un panel a calendriers mixtes).
    # Les NaN des jours cotes (periode de chauffe d'un indicateur) restent inchanges.
    tw = tw.where(prices.notna(), tw.where(prices.notna()).ffill())
    rets = _returns(prices)
    quoted, dead_mask = _listing_masks(prices)
    R = rets.fillna(0.0).to_numpy()
    vol = rets.rolling(21, min_periods=5).std().shift(1).fillna(0.02).to_numpy()
    T, N = R.shape
    if not np.isfinite(R).all():
        t, i = np.argwhere(~np.isfinite(R))[0]
        raise ValueError(f"Rendement infini pour {prices.columns[i]} le {prices.index[t].date()} : prix nul dans les donnees.")
    ruined_at = None

    # Le signal decide en t devient la cible executee en t+lag.
    target = tw.shift(cfg.execution_lag).to_numpy()
    rebal = _rebalance_mask(prices.index, cfg.rebalance)
    rebal_exec = np.roll(rebal, cfg.execution_lag)
    rebal_exec[: cfg.execution_lag] = False

    w = np.zeros(N)  # poids en debut de barre
    W = np.zeros((T, N))
    gross = np.zeros(T)
    net = np.zeros(T)
    turn = np.zeros(T)
    cost = np.zeros(T)
    trade_rows = []
    pending = np.full(N, np.nan)  # cibles non executees faute de cotation
    for t in range(T):
        # 1) rendement de la barre t avec les poids detenus
        port_r = float(w @ R[t])
        if port_r <= -1:
            # Capital perdu en entier. Continuer inverserait le signe du capital et des poids (faux gains).
            ruined_at = prices.index[t]
            gross[t] = net[t] = -1.0
            W[t] = w
            log.warning("capital epuise le %s : la strategie s'arrete", ruined_at.date())
            break
        gross[t] = port_r
        # 2) derive des poids avec les prix
        growth = w * (1 + R[t])
        w_drift = growth / (1 + port_r)
        # radiation : un titre qui ne cote plus est solde (poids -> 0, valeur passee en cash)
        dead = dead_mask[t]
        w_drift = np.where(dead & (np.abs(w_drift) > 0), 0.0, w_drift)
        # 3) rebalancement a la cloture de t vers la cible
        new_w = w_drift
        # ordres en attente (actif sans cotation le jour du rebalancement) : executes a sa prochaine cotation
        ready = ~np.isnan(pending) & quoted[t] & ~dead
        if ready.any():
            new_w = np.where(ready, pending, new_w)
            pending = np.where(ready | dead, np.nan, pending)
        if rebal_exec[t] and not np.all(np.isnan(target[t])):
            tgt = np.nan_to_num(target[t], nan=0.0)
            tgt = np.where(dead, 0.0, tgt)
            if cfg.max_gross_leverage is not None:
                gl = np.abs(tgt).sum()
                if gl > cfg.max_gross_leverage:
                    tgt = tgt * cfg.max_gross_leverage / gl
            # sans prix ce jour-la, un actif cote ne peut pas etre negocie : sa position est gelee et
            # l'ordre attend sa prochaine cotation (comme un ordre passe un samedi, execute lundi)
            frozen = ~quoted[t] & ~dead
            new_w = np.where(frozen, w_drift, tgt)
            pending = np.where(frozen, tgt, np.nan)
        dw = np.abs(new_w - w_drift)
        turn[t] = dw.sum()
        cost[t] = float((dw * cfg.costs.rate(vol[t])).sum())
        if turn[t] > 1e-9:
            trade_rows.append({"ts": prices.index[t], "turnover": turn[t], "cost": cost[t]})
        net[t] = port_r - cost[t]
        W[t] = w
        w = new_w

    idx = prices.index
    net_s = pd.Series(net, idx, name="strategy")
    res = BacktestResult(
        returns=net_s,
        gross_returns=pd.Series(gross, idx, name="gross"),
        weights=pd.DataFrame(W, idx, prices.columns),
        turnover=pd.Series(turn, idx, name="turnover"),
        costs=pd.Series(cost, idx, name="costs"),
        equity=M.equity_curve(net_s, cfg.initial_capital),
        config=cfg,
        benchmark=benchmark.reindex(idx) if benchmark is not None else None,
        trades=pd.DataFrame(trade_rows),
        ruined_at=ruined_at,
    )
    return res


def attribution(result: BacktestResult, prices: pd.DataFrame) -> pd.DataFrame:
    """Contribution de chaque actif au rendement brut : somme_t w_i,t * r_i,t."""
    rets = _returns(prices.sort_index()).fillna(0.0).reindex(result.weights.index)
    contrib = (result.weights * rets).sum()
    total = contrib.sum()
    return pd.DataFrame({"contribution": contrib, "share": contrib / total if total else np.nan,
                         "avg_weight": result.weights.mean(), "avg_abs_weight": result.weights.abs().mean()}
                        ).sort_values("contribution", ascending=False)
