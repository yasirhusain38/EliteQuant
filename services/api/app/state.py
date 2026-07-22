"""In-memory process state for MVP demo (replaced by Postgres/Redis in later PRs)."""

from __future__ import annotations

from datetime import datetime, timezone
from threading import Lock
from typing import Any
from uuid import UUID, uuid4

from contracts.enums import ExecutionMode, Side
from contracts.risk import KillSwitchState, PortfolioState, RiskCheckedOrder
from contracts.signals import Signal

_lock = Lock()

# Paper practice capital (autopilot uses $1,000)
_INITIAL_EQUITY = 1_000.0
portfolio = PortfolioState(
    equity=_INITIAL_EQUITY,
    cash=_INITIAL_EQUITY,
    gross_exposure=0.0,
    daily_pnl_pct=0.0,
    drawdown_pct=0.0,
    open_positions=0,
    sector_exposure={},
    position_qty={},
    position_notional={},
)

_peak_equity = _INITIAL_EQUITY
_avg_price: dict[str, float] = {}
_mark_price: dict[str, float] = {}
_equity_history: list[dict[str, Any]] = [
    {
        "ts": datetime.now(timezone.utc).isoformat(),
        "equity": _INITIAL_EQUITY,
        "cash": _INITIAL_EQUITY,
        "event": "init",
    }
]
_fills: list[dict[str, Any]] = []
_activity_log: list[dict[str, Any]] = []

kill_switch = KillSwitchState(halted=False)
signals: list[Signal] = []
risk_orders: list[RiskCheckedOrder] = []
risk_rejects: list[dict[str, Any]] = []

# Demo auth sessions: token -> user
_sessions: dict[str, dict[str, Any]] = {}


def _recompute_unlocked() -> None:
    global portfolio, _peak_equity
    notional = 0.0
    open_n = 0
    for sym, qty in portfolio.position_qty.items():
        if qty <= 0:
            continue
        px = _mark_price.get(sym) or _avg_price.get(sym) or 0.0
        n = qty * px
        portfolio.position_notional[sym] = n
        notional += n
        open_n += 1
    portfolio.open_positions = open_n
    portfolio.gross_exposure = notional / max(portfolio.equity, 1e-9) if portfolio.equity else 0.0
    portfolio.equity = portfolio.cash + notional
    _peak_equity = max(_peak_equity, portfolio.equity)
    portfolio.drawdown_pct = (
        (_peak_equity - portfolio.equity) / _peak_equity if _peak_equity > 0 else 0.0
    )


def _push_equity(event: str) -> None:
    _equity_history.append(
        {
            "ts": datetime.now(timezone.utc).isoformat(),
            "equity": round(portfolio.equity, 2),
            "cash": round(portfolio.cash, 2),
            "event": event,
        }
    )
    del _equity_history[:-500]


def _push_activity(kind: str, message: str, meta: dict[str, Any] | None = None) -> None:
    _activity_log.insert(
        0,
        {
            "id": str(uuid4()),
            "ts": datetime.now(timezone.utc).isoformat(),
            "kind": kind,
            "message": message,
            "meta": meta or {},
        },
    )
    del _activity_log[200:]


def add_signal(sig: Signal) -> None:
    with _lock:
        signals.insert(0, sig)
        del signals[500:]
        _push_activity("signal", f"{sig.side.value} {sig.symbol} conf={sig.confidence:.2f}")


def list_signals(limit: int = 50) -> list[Signal]:
    with _lock:
        return list(signals[:limit])


def get_signal(sid: UUID) -> Signal | None:
    with _lock:
        for s in signals:
            if s.id == sid:
                return s
        return None


def set_halt(reason: str) -> KillSwitchState:
    global kill_switch
    with _lock:
        kill_switch = KillSwitchState(
            halted=True,
            reason=reason,
            halted_at=datetime.now(timezone.utc),
            auto_flatten=False,
        )
        _push_activity("risk", f"Kill switch engaged: {reason}")
        return kill_switch


def clear_halt() -> KillSwitchState:
    global kill_switch
    with _lock:
        kill_switch = KillSwitchState(halted=False)
        _push_activity("risk", "Kill switch cleared")
        return kill_switch


def get_kill() -> KillSwitchState:
    with _lock:
        return kill_switch.model_copy()


def get_portfolio() -> PortfolioState:
    with _lock:
        return portfolio.model_copy(deep=True)


def get_positions_detail() -> list[dict[str, Any]]:
    with _lock:
        items = []
        for sym, qty in portfolio.position_qty.items():
            if qty <= 0:
                continue
            avg = _avg_price.get(sym, 0.0)
            mark = _mark_price.get(sym, avg)
            upnl = (mark - avg) * qty
            items.append(
                {
                    "symbol": sym,
                    "qty": qty,
                    "avg_price": round(avg, 4),
                    "mark_price": round(mark, 4),
                    "notional": round(qty * mark, 2),
                    "unrealized_pnl": round(upnl, 2),
                    "unrealized_pnl_pct": round(upnl / max(avg * qty, 1e-9) * 100, 3),
                }
            )
        return items


def get_equity_history(limit: int = 200) -> list[dict[str, Any]]:
    with _lock:
        return list(_equity_history[-limit:])


def get_fills(limit: int = 50) -> list[dict[str, Any]]:
    with _lock:
        return list(_fills[:limit])


def get_activity(limit: int = 40) -> list[dict[str, Any]]:
    with _lock:
        return list(_activity_log[:limit])


def record_order(order: RiskCheckedOrder) -> None:
    with _lock:
        risk_orders.insert(0, order)
        del risk_orders[200:]


def record_reject(reason: str, symbol: str) -> None:
    with _lock:
        risk_rejects.insert(
            0,
            {
                "reason": reason,
                "symbol": symbol,
                "at": datetime.now(timezone.utc).isoformat(),
            },
        )
        del risk_rejects[200:]
        _push_activity("reject", f"{symbol}: {reason}")


def apply_paper_fill(order: RiskCheckedOrder, fill_price: float) -> dict[str, Any]:
    """
    Simulate paper fill against demo portfolio.
    Long-only: BUY opens/adds, SELL reduces/closes.
    """
    with _lock:
        if order.execution_mode == ExecutionMode.LIVE:
            # Still only paper in MVP state machine
            pass
        px = float(fill_price)
        qty = float(order.qty)
        sym = order.symbol
        fill = {
            "id": str(uuid4()),
            "order_id": str(order.id),
            "symbol": sym,
            "side": order.side.value,
            "qty": qty,
            "price": px,
            "fee": round(qty * px * 0.0005, 4),
            "ts": datetime.now(timezone.utc).isoformat(),
            "mode": "PAPER",
        }

        if order.side == Side.BUY:
            cost = qty * px + fill["fee"]
            if cost > portfolio.cash + 1e-6:
                raise ValueError("insufficient_cash")
            prev_q = portfolio.position_qty.get(sym, 0.0)
            prev_avg = _avg_price.get(sym, px)
            new_q = prev_q + qty
            _avg_price[sym] = (prev_avg * prev_q + px * qty) / max(new_q, 1e-9)
            portfolio.position_qty[sym] = new_q
            portfolio.cash -= cost
            _mark_price[sym] = px
        elif order.side == Side.SELL:
            prev_q = portfolio.position_qty.get(sym, 0.0)
            if qty > prev_q + 1e-9:
                qty = prev_q
                fill["qty"] = qty
            proceeds = qty * px - fill["fee"]
            portfolio.cash += proceeds
            new_q = prev_q - qty
            if new_q <= 1e-9:
                portfolio.position_qty.pop(sym, None)
                _avg_price.pop(sym, None)
                portfolio.position_notional.pop(sym, None)
                _mark_price.pop(sym, None)
            else:
                portfolio.position_qty[sym] = new_q
                _mark_price[sym] = px
        else:
            raise ValueError("hold_no_fill")

        _recompute_unlocked()
        _fills.insert(0, fill)
        del _fills[200:]
        _push_equity(f"fill_{order.side.value}_{sym}")
        _push_activity(
            "fill",
            f"PAPER {order.side.value} {qty:.4f} {sym} @ {px:.2f}",
            {"fill_id": fill["id"]},
        )
        return fill


def mark_to_market(prices: dict[str, float]) -> PortfolioState:
    with _lock:
        for sym, px in prices.items():
            if sym in portfolio.position_qty and portfolio.position_qty[sym] > 0:
                _mark_price[sym] = float(px)
        _recompute_unlocked()
        _push_equity("mtm")
        return portfolio.model_copy(deep=True)


def reset_portfolio() -> PortfolioState:
    return reset_portfolio_to(_INITIAL_EQUITY)


def reset_portfolio_to(equity: float) -> PortfolioState:
    global portfolio, _peak_equity, _avg_price, _mark_price, _equity_history, _fills
    eq = float(equity)
    with _lock:
        portfolio = PortfolioState(
            equity=eq,
            cash=eq,
            gross_exposure=0.0,
            daily_pnl_pct=0.0,
            drawdown_pct=0.0,
            open_positions=0,
            sector_exposure={},
            position_qty={},
            position_notional={},
        )
        _peak_equity = eq
        _avg_price = {}
        _mark_price = {}
        _equity_history = [
            {
                "ts": datetime.now(timezone.utc).isoformat(),
                "equity": eq,
                "cash": eq,
                "event": "reset",
            }
        ]
        _fills = []
        _push_activity("system", f"Portfolio reset to ${eq:,.0f} paper cash")
        return portfolio.model_copy(deep=True)


def create_session(email: str, name: str = "Operator") -> dict[str, Any]:
    token = uuid4().hex
    user = {
        "id": uuid4().hex[:12],
        "email": email,
        "name": name,
        "role": "operator",
    }
    with _lock:
        _sessions[token] = user
    return {"token": token, "user": user}


def get_session(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    with _lock:
        return _sessions.get(token)


def destroy_session(token: str) -> None:
    with _lock:
        _sessions.pop(token, None)
