"""Paper trading : comptes virtuels, ordres simules, positions, P&L, alertes.

AUCUNE transaction reelle. `LiveBrokerDisabled` est le seul adaptateur "reel" et leve toujours une erreur :
une future connexion a un courtier exigera une autorisation humaine explicite, des limites strictes et
l'arret d'urgence (voir documentation/learning/AGENT_ARCHITECTURE_GUIDE.md).

Execution simulee : un ordre au marche est rempli au prix de reference (cloture de la barre courante de la
simulation) +/- demi-spread + glissement, plus des frais. L'horloge de simulation avance barre par barre :
on ne peut jamais executer a un prix futur.
"""
from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd
from sqlalchemy import select

from ..core.audit import audit
from ..core.killswitch import KillSwitchEngaged, is_engaged
from ..db.models import PaperAccount, PaperEquity, PaperOrder, PaperPosition
from ..db.session import init_db, session_scope
from ..risk.limits import get_limits, pre_trade_check


class LiveBrokerDisabled:
    """Garde-fou : toute tentative d'utiliser un courtier reel echoue."""

    def __init__(self, *_, **__):
        audit("broker.live_attempt", actor="system", details={})
        raise PermissionError("Execution reelle DESACTIVEE dans cette version d'AQRS (paper trading uniquement).")


@dataclass
class Alert:
    ts: str
    level: str
    message: str


@dataclass
class PaperBroker:
    account_id: str
    prices: pd.DataFrame  # panel de prix de reference (simulation)
    commission_bps: float = 1.0
    spread_bps: float = 2.0
    slippage_bps: float = 1.0
    clock: int = 0  # indice de la barre courante
    alerts: list[Alert] = field(default_factory=list)
    drawdown_alert: float = 0.10
    _peak: float = 0.0
    _orders_today: int = 0
    _today: str | None = None

    # ----- creation / lecture -----
    @classmethod
    def open_account(cls, name: str, initial_cash: float, prices: pd.DataFrame, strategy: str | None = None,
                     start_index: int = 0, **kw) -> PaperBroker:
        if not 0 <= start_index < len(prices):
            raise ValueError("Date de depart en dehors des prix disponibles")
        init_db()
        acc_id = f"PA-{uuid.uuid4().hex[:8]}"
        with session_scope() as s:
            s.add(PaperAccount(id=acc_id, name=name, initial_cash=initial_cash, cash=initial_cash, strategy=strategy))
        audit("paper.open_account", actor="human", details={"id": acc_id, "cash": initial_cash})
        b = cls(acc_id, prices, clock=start_index, **kw)
        b._peak = initial_cash
        return b

    @property
    def now(self) -> pd.Timestamp:
        return self.prices.index[self.clock]

    def price(self, symbol: str) -> float:
        p = self.prices[symbol].iloc[self.clock]
        if pd.isna(p):
            raise ValueError(f"{symbol} ne cote pas le {self.now.date()}")
        return float(p)

    def positions(self) -> dict[str, dict]:
        with session_scope() as s:
            rows = s.execute(select(PaperPosition).where(PaperPosition.account_id == self.account_id)).scalars().all()
            return {r.symbol: {"quantity": r.quantity, "avg_price": r.avg_price} for r in rows if abs(r.quantity) > 1e-12}

    def cash(self) -> float:
        with session_scope() as s:
            return float(s.get(PaperAccount, self.account_id).cash)

    def equity(self) -> dict:
        pos = self.positions()
        mv = {sym: p["quantity"] * self._mark(sym) for sym, p in pos.items()}
        cash = self.cash()
        eq = cash + sum(mv.values())
        gross = sum(abs(v) for v in mv.values())
        return {"ts": str(self.now), "cash": cash, "market_value": sum(mv.values()), "equity": eq,
                "gross_exposure": gross, "leverage": gross / eq if eq else 0.0,
                "positions": {s: {**pos[s], "market_value": mv[s], "weight": mv[s] / eq if eq else 0.0,
                                  "unrealized_pnl": (self._mark(s) - pos[s]["avg_price"]) * pos[s]["quantity"]} for s in pos}}

    def _mark(self, symbol: str) -> float:
        col = self.prices[symbol].iloc[: self.clock + 1].dropna()
        return float(col.iloc[-1]) if len(col) else 0.0

    # ----- ordres -----
    def submit(self, symbol: str, side: str, quantity: float, order_type: str = "market",
               limit_price: float | None = None, actor: str = "human") -> dict:
        oid = f"PO-{uuid.uuid4().hex[:10]}"
        ts = self.now.to_pydatetime()
        day = str(self.now.date())
        if day != self._today:
            self._today, self._orders_today = day, 0
        status, fill, fees, reason = "rejected", None, 0.0, None
        if not math.isfinite(quantity):
            quantity = 0.0  # refuse plus bas ; NaN passe toutes les comparaisons et rendrait le solde illisible
        try:
            if is_engaged():
                raise KillSwitchEngaged("Arret d'urgence actif")
            if side not in ("buy", "sell") or quantity <= 0:
                raise ValueError("Ordre invalide (side buy/sell, quantite > 0)")
            ref = self.price(symbol)
            ok, why = pre_trade_check(ref * quantity, self._orders_today)
            if not ok:
                raise PermissionError(why)
            sign = 1 if side == "buy" else -1
            px = ref * (1 + sign * (self.spread_bps / 2 + self.slippage_bps) / 1e4)
            if order_type == "limit":
                if limit_price is None:
                    raise ValueError("Prix limite manquant")
                if (side == "buy" and px > limit_price) or (side == "sell" and px < limit_price):
                    status, reason = "pending", "Limite non atteinte a ce prix (ordre conserve une barre)"
                    raise _Pending()
            fees = abs(px * quantity) * self.commission_bps / 1e4
            cash_delta = -sign * px * quantity - fees
            self._apply_fill(symbol, sign * quantity, px, cash_delta)
            status, fill = "filled", px
            self._orders_today += 1
        except _Pending:
            pass
        except Exception as exc:
            status, reason = "rejected", str(exc)
            self.alerts.append(Alert(str(self.now), "warning", f"Ordre {symbol} {side} rejete : {exc}"))
        with session_scope() as s:
            s.add(PaperOrder(id=oid, account_id=self.account_id, ts=ts, symbol=symbol, side=side, quantity=quantity,
                             order_type=order_type, limit_price=limit_price, status=status, fill_price=fill, fees=fees,
                             reason=reason))
        audit("paper.order", actor=actor, details={"id": oid, "symbol": symbol, "side": side, "qty": quantity,
                                                   "status": status, "reason": reason})
        return {"id": oid, "ts": str(self.now), "symbol": symbol, "side": side, "quantity": quantity, "status": status,
                "fill_price": fill, "fees": fees, "reason": reason}

    def _apply_fill(self, symbol: str, signed_qty: float, px: float, cash_delta: float) -> None:
        with session_scope() as s:
            acc = s.get(PaperAccount, self.account_id)
            acc.cash = float(acc.cash + cash_delta)
            pos = s.get(PaperPosition, (self.account_id, symbol)) or PaperPosition(account_id=self.account_id, symbol=symbol,
                                                                                   quantity=0.0, avg_price=0.0)
            new_q = pos.quantity + signed_qty
            if pos.quantity == 0 or (pos.quantity > 0) == (signed_qty > 0):
                # augmentation de position : prix moyen pondere
                pos.avg_price = (pos.avg_price * abs(pos.quantity) + px * abs(signed_qty)) / max(abs(new_q), 1e-12)
            elif (pos.quantity > 0) != (new_q > 0) and abs(new_q) > 1e-12:
                pos.avg_price = px  # retournement de position
            pos.quantity = new_q
            s.merge(pos)

    def rebalance_to(self, target_weights: dict[str, float], actor: str = "portfolio") -> list[dict]:
        """Ordres necessaires pour atteindre des poids cibles (au prix de la barre courante)."""
        eq = self.equity()
        orders = []
        for sym, w in target_weights.items():
            px = self.price(sym)
            cur_q = eq["positions"].get(sym, {}).get("quantity", 0.0)
            tgt_q = w * eq["equity"] / px
            dq = tgt_q - cur_q
            if abs(dq * px) < 1.0:
                continue
            # Decoupage en ordres enfants sous la limite de montant par ordre (pratique courante d'execution).
            max_notional = get_limits()["paper"]["max_order_notional"] * 0.98
            n_child = max(1, int(np.ceil(abs(dq) * px / max_notional)))
            for _ in range(n_child):
                orders.append(self.submit(sym, "buy" if dq > 0 else "sell", abs(round(dq / n_child, 6)), actor=actor))
        for sym in eq["positions"]:
            if sym not in target_weights:
                q = eq["positions"][sym]["quantity"]
                orders.append(self.submit(sym, "sell" if q > 0 else "buy", abs(q), actor=actor))
        return orders

    # ----- horloge -----
    def step(self, n: int = 1) -> dict:
        if n < 0:
            raise ValueError("L'horloge ne recule pas : revenir en arriere permettrait de trader en connaissant la suite.")
        self.clock = min(self.clock + n, len(self.prices) - 1)
        eq = self.equity()
        with session_scope() as s:
            s.merge(PaperEquity(account_id=self.account_id, ts=self.now.to_pydatetime(), equity=eq["equity"],
                                cash=eq["cash"], gross_exposure=eq["gross_exposure"]))
        self._peak = max(self._peak, eq["equity"])
        dd = eq["equity"] / self._peak - 1 if self._peak else 0.0
        if dd < -self.drawdown_alert:
            self.alerts.append(Alert(str(self.now), "critical", f"Drawdown du compte {dd:.1%} au-dela de -{self.drawdown_alert:.0%}"))
        return eq


class _Pending(Exception):
    pass


def account_history(account_id: str) -> dict:
    with session_scope() as s:
        acc = s.get(PaperAccount, account_id)
        orders = s.execute(select(PaperOrder).where(PaperOrder.account_id == account_id).order_by(PaperOrder.ts)).scalars().all()
        eq = s.execute(select(PaperEquity).where(PaperEquity.account_id == account_id).order_by(PaperEquity.ts)).scalars().all()
        return {"account": {"id": acc.id, "name": acc.name, "initial_cash": acc.initial_cash, "cash": acc.cash,
                            "strategy": acc.strategy},
                "orders": [{"id": o.id, "ts": o.ts.isoformat(), "symbol": o.symbol, "side": o.side, "quantity": o.quantity,
                            "status": o.status, "fill_price": o.fill_price, "fees": o.fees, "reason": o.reason} for o in orders],
                "equity": [{"ts": e.ts.isoformat(), "equity": e.equity, "cash": e.cash, "gross_exposure": e.gross_exposure}
                           for e in eq]}


def list_accounts() -> list[dict]:
    init_db()
    with session_scope() as s:
        return [{"id": a.id, "name": a.name, "initial_cash": a.initial_cash, "cash": a.cash, "strategy": a.strategy,
                 "created_at": a.created_at.isoformat() if a.created_at else None}
                for a in s.execute(select(PaperAccount).order_by(PaperAccount.created_at.desc())).scalars()]


def _isoformat(ts: datetime) -> str:
    return ts.isoformat()
