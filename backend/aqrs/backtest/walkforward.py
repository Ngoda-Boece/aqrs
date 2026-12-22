"""Walk-forward et tests de robustesse.

Walk-forward : on choisit les parametres sur une fenetre d'entrainement, on les applique sur la fenetre
suivante (jamais vue), puis on avance. La courbe hors echantillon concatenee est la seule estimation
honnete d'une strategie dont les parametres ont ete optimises.
"""
from __future__ import annotations

import itertools

import numpy as np
import pandas as pd

from ..quant.stats import deflated_sharpe
from . import metrics as M
from .engine import BacktestConfig, CostModel, run_backtest
from .strategies import STRATEGIES, build_weights


def param_combinations(grid: dict) -> list[dict]:
    if not grid:
        return [{}]
    keys = list(grid)
    return [dict(zip(keys, vals, strict=True)) for vals in itertools.product(*[grid[k] for k in keys])]


def grid_search(strategy: str, prices: pd.DataFrame, grid: dict | None = None, config: BacktestConfig | None = None,
                start=None, end=None) -> pd.DataFrame:
    grid = grid if grid is not None else STRATEGIES[strategy].param_grid
    rows = []
    for params in param_combinations(grid):
        w = build_weights(strategy, prices, **params)
        res = run_backtest(prices, w, config)
        r = res.returns.loc[start:end]
        rows.append({**params, "sharpe": M.sharpe(r), "cagr": M.cagr(r), "max_drawdown": M.max_drawdown(r),
                     "_returns": r})
    return pd.DataFrame(rows)


def walk_forward(strategy: str, prices: pd.DataFrame, train_days: int = 756, test_days: int = 252,
                 grid: dict | None = None, config: BacktestConfig | None = None, benchmark: pd.Series | None = None) -> dict:
    """Optimisation glissante. Les signaux sont calcules sur l'historique complet (ils sont causaux),
    mais le CHOIX des parametres ne regarde que la fenetre d'entrainement."""
    grid = grid if grid is not None else STRATEGIES[strategy].param_grid
    combos = param_combinations(grid)
    cfg = config or BacktestConfig()
    cache = {}
    for i, params in enumerate(combos):
        cache[i] = run_backtest(prices, build_weights(strategy, prices, **params), cfg).returns
    idx = prices.index
    oos_parts, folds = [], []
    start = train_days
    while start + 20 < len(idx):
        tr = idx[start - train_days: start]
        te = idx[start: min(start + test_days, len(idx))]
        scores = {i: M.sharpe(cache[i].loc[tr[0]: tr[-1]]) for i in cache}
        best = max(scores, key=scores.get)
        oos = cache[best].loc[te[0]: te[-1]]
        oos_parts.append(oos)
        folds.append({"train_start": str(tr[0].date()), "train_end": str(tr[-1].date()),
                      "test_start": str(te[0].date()), "test_end": str(te[-1].date()),
                      "chosen_params": combos[best], "train_sharpe": scores[best], "test_sharpe": M.sharpe(oos)})
        start += test_days
    oos_r = pd.concat(oos_parts) if oos_parts else pd.Series(dtype=float)
    all_sharpes = [M.sharpe(cache[i]) for i in cache]
    dsr = deflated_sharpe(oos_r, n_trials=len(combos), trials_sr_std=float(np.std(all_sharpes)) if len(combos) > 1 else 0.0)
    is_mean = float(np.mean([f["train_sharpe"] for f in folds])) if folds else 0.0
    oos_mean = float(np.mean([f["test_sharpe"] for f in folds])) if folds else 0.0
    return {"oos_returns": oos_r, "folds": folds, "oos_metrics": M.summary(oos_r, benchmark),
            "n_combinations": len(combos), "deflated_sharpe": dsr,
            "is_vs_oos_sharpe": {"in_sample_mean": is_mean, "out_of_sample_mean": oos_mean,
                                 "degradation": is_mean - oos_mean}}


def cost_sensitivity(prices: pd.DataFrame, weights: pd.DataFrame, multipliers=(0, 1, 2, 5, 10),
                     base: CostModel | None = None, rebalance: str = "D") -> pd.DataFrame:
    base = base or CostModel()
    rows = []
    for m in multipliers:
        c = CostModel(base.commission_bps * m, base.spread_bps * m, base.slippage_bps * m, base.slippage_vol_mult * m)
        r = run_backtest(prices, weights, BacktestConfig(costs=c, rebalance=rebalance)).returns
        rows.append({"cost_multiplier": m, "total_bps_per_side": c.rate() * 1e4, "sharpe": M.sharpe(r),
                     "cagr": M.cagr(r)})
    return pd.DataFrame(rows)


def subperiod_analysis(r: pd.Series, freq: str = "YE") -> pd.DataFrame:
    rows = []
    for period, chunk in r.groupby(pd.Grouper(freq=freq)):
        if len(chunk) > 20:
            rows.append({"period": str(period.year), "return": float((1 + chunk).prod() - 1), "sharpe": M.sharpe(chunk),
                         "max_drawdown": M.max_drawdown(chunk)})
    return pd.DataFrame(rows)


def monte_carlo_bootstrap(r: pd.Series, n_sims: int = 1000, horizon: int = 252, block: int = 20, seed: int = 0) -> dict:
    """Simulation par bootstrap en blocs des rendements : distribution des rendements et drawdowns a horizon."""
    x = r.dropna().to_numpy()
    rng = np.random.default_rng(seed)
    if len(x) < 2:
        raise ValueError("Pas assez de rendements pour une simulation par bootstrap")
    block = min(block, len(x) // 2) if len(x) <= block else block
    nb = int(np.ceil(horizon / block))
    finals, mdds = np.empty(n_sims), np.empty(n_sims)
    for i in range(n_sims):
        starts = rng.integers(0, len(x) - block, nb)
        path = np.concatenate([x[s: s + block] for s in starts])[:horizon]
        eq = np.cumprod(1 + path)
        finals[i] = eq[-1] - 1
        mdds[i] = (eq / np.maximum.accumulate(eq) - 1).min()
    q = [0.05, 0.25, 0.5, 0.75, 0.95]
    return {"horizon_days": horizon, "n_sims": n_sims, "return_quantiles": dict(zip(map(str, q), np.quantile(finals, q).tolist(), strict=True)),
            "max_dd_quantiles": dict(zip(map(str, q), np.quantile(mdds, q).tolist(), strict=True)), "prob_loss": float((finals < 0).mean())}


def random_signal_benchmark(prices: pd.DataFrame, weights: pd.DataFrame, n: int = 50, seed: int = 0,
                            config: BacktestConfig | None = None) -> dict:
    """Compare la strategie a des strategies aleatoires de meme rotation : le Sharpe observe est-il exceptionnel ?"""
    rng = np.random.default_rng(seed)
    base = M.sharpe(run_backtest(prices, weights, config).returns)
    sharpes = []
    margin = min(63, len(weights) // 3)
    for _ in range(n):
        perm = weights.copy()
        # permutation circulaire dans le temps : conserve la structure des poids mais detruit le lien avec les prix
        shift = int(rng.integers(margin, len(weights) - margin))
        perm[:] = np.roll(weights.to_numpy(), shift, axis=0)
        sharpes.append(M.sharpe(run_backtest(prices, perm, config).returns))
    sharpes = np.array(sharpes)
    return {"strategy_sharpe": base, "random_mean": float(sharpes.mean()), "random_p95": float(np.quantile(sharpes, 0.95)),
            "empirical_p_value": float((sharpes >= base).mean())}
