"""Auto paper-trade helper when signals appear (never live)."""

from __future__ import annotations

from typing import Any

from contracts.enums import ExecutionMode, Regime, Side
from contracts.signals import Signal
from ml_core.risk_engine import RiskReject, check_signal
from common.config import load_defaults
from app import state
from app.routers import flags as flags_mod

# Dedupe: only paper-trade once per symbol+side until side flips
_last_auto: dict[str, str] = {}


def auto_paper_enabled() -> bool:
    f = flags_mod._flags  # in-process flags
    return bool(f.get("paper_trading", True) and f.get("auto_paper_trade", True))


def maybe_paper_trade_latest(
    *,
    symbol: str,
    side: str,
    price: float,
    confidence: float,
    stop_loss: float | None = None,
    take_profit: float | None = None,
    regime: str = "ranging",
) -> dict[str, Any] | None:
    """
    If auto paper is on and side is BUY/SELL, risk-check and fill paper portfolio.
    Skips duplicate same-side signals until side changes (avoids re-buying on every chart refresh).
    """
    if not auto_paper_enabled():
        return {"status": "skipped", "reason": "auto_paper_trade_off"}
    if side not in ("BUY", "SELL"):
        _last_auto[symbol] = "HOLD"
        return {"status": "skipped", "reason": "hold"}
    if price <= 0:
        return {"status": "skipped", "reason": "bad_price"}
    if _last_auto.get(symbol) == side:
        return {"status": "skipped", "reason": "already_acted_on_side"}

    defaults = load_defaults()
    try:
        reg = Regime(regime) if regime in Regime._value2member_map_ else Regime.RANGING
    except Exception:
        reg = Regime.RANGING

    sig = Signal(
        symbol=symbol,
        asof=__import__("datetime").datetime.now(__import__("datetime").timezone.utc),
        side=Side.BUY if side == "BUY" else Side.SELL,
        confidence=max(0.0, min(1.0, confidence)),
        p_win=max(0.0, min(1.0, confidence)),
        size_fraction=min(1.0, max(0.2, confidence)),
        stop_loss=stop_loss,
        take_profit=take_profit,
        entry_ref=price,
        regime=reg,
        use_ml_for_size=(side == "BUY"),
        reasons=["auto_chart_signal", f"paper_{side.lower()}"],
    )

    try:
        order = check_signal(
            sig,
            state.get_portfolio(),
            state.get_kill(),
            price=price,
            defaults=defaults,
            execution_mode=ExecutionMode.PAPER,
            atr=abs((price - stop_loss) / 1.5) if stop_loss else None,
        )
        state.record_order(order)
        fill = state.apply_paper_fill(order, price)
        state.add_signal(sig)
        _last_auto[symbol] = side
        return {
            "status": "filled",
            "side": side,
            "qty": fill.get("qty"),
            "price": fill.get("price"),
            "fill_id": fill.get("id"),
            "order": order.model_dump(mode="json"),
        }
    except RiskReject as e:
        state.record_reject(e.reason, symbol)
        return {"status": "rejected", "reason": e.reason}
    except ValueError as e:
        return {"status": "fill_failed", "reason": str(e)}
