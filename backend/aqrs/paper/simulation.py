"""Simulation de paper trading pilotee par une strategie : a chaque fin de mois, le Portfolio Manager calcule
des poids cibles avec les donnees passees, le Risk Manager les controle (concentration), puis le broker
simule les ordres. Le kill-switch est verifie a chaque barre."""
from __future__ import annotations

import pandas as pd

from ..core.killswitch import is_engaged
from ..portfolio.optimizers import optimize
from ..risk.limits import get_limits
from .broker import PaperBroker


def run_paper_simulation(prices: pd.DataFrame, method: str = "risk_parity", start: str = "2023-01-01",
                         end: str | None = None, initial_cash: float = 1_000_000.0, lookback: int = 252,
                         name: str = "Compte de demonstration") -> dict:
    idx = prices.index
    start_i = int(idx.searchsorted(pd.Timestamp(start, tz="UTC")))
    end_i = int(idx.searchsorted(pd.Timestamp(end, tz="UTC"))) if end else len(idx) - 1
    broker = PaperBroker.open_account(name, initial_cash, prices, strategy=method, start_index=start_i)
    limits = get_limits()
    month_ends = set(prices.groupby(pd.Grouper(freq="ME")).tail(1).index)
    events = []
    halted_at = None
    for i in range(start_i, end_i + 1):
        broker.clock = i
        if is_engaged():
            halted_at = str(broker.now.date())
            events.append({"ts": halted_at, "event": "arret d'urgence : simulation stoppee"})
            break
        if broker.now in month_ends or i == start_i:
            # iloc[1:] : la 1re ligne de pct_change est NaN partout (sinon dropna(axis=1) retirerait tous les actifs)
            window = prices.iloc[max(0, i - lookback): i + 1].pct_change(fill_method=None).iloc[1:].dropna(axis=1, how="any")
            if window.shape[1] >= 2 and len(window) > 60:
                w = optimize(method, window, max_weight=limits["max_single_weight"])
                # controle pre-negociation : concentration
                for _ in range(20):  # ecretage iteratif : renormaliser peut re-depasser le plafond
                    w = w.clip(upper=limits["max_single_weight"])
                    w = w / w.sum()
                    if w.max() <= limits["max_single_weight"] + 1e-9:
                        break
                orders = broker.rebalance_to({k: float(v) for k, v in w.items() if v > 1e-4})
                events.append({"ts": str(broker.now.date()), "event": "rebalancement",
                               "orders": len(orders), "rejected": sum(o["status"] == "rejected" for o in orders)})
        broker.step(0)
    final = broker.equity()
    return {"account_id": broker.account_id, "final": final, "events": events, "alerts": [a.__dict__ for a in broker.alerts],
            "halted_at": halted_at, "method": method, "start": start, "end": str(broker.now.date())}
