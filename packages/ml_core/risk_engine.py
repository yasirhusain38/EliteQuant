"""
Risk Engine — last writer of size/SL/TP before broker submit.
Produces RiskCheckedOrder; execution MUST verify checksum.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from contracts.enums import ExecutionMode, Regime, Side
from contracts.risk import (
    KillSwitchState,
    PortfolioState,
    RiskCheckedOrder,
    RiskLimits,
)
from contracts.signals import Signal


class RiskReject(Exception):
    def __init__(self, reason: str):
        self.reason = reason
        super().__init__(reason)


def limits_from_defaults(defaults: dict[str, Any] | None) -> RiskLimits:
    r = (defaults or {}).get("risk", {})
    return RiskLimits(
        vol_target_annual=float(r.get("vol_target_annual", 0.15)),
        kelly_fraction=float(r.get("kelly_fraction", 0.25)),
        max_position_pct=float(r.get("max_position_pct", 0.05)),
        max_gross_exposure=float(r.get("max_gross_exposure", 0.80)),
        max_sector_exposure=float(r.get("max_sector_exposure", 0.25)),
        max_open_positions=int(r.get("max_open_positions", 15)),
        max_daily_loss_pct=float(r.get("max_daily_loss_pct", 0.03)),
        max_portfolio_drawdown_pct=float(r.get("max_portfolio_drawdown_pct", 0.12)),
        min_confidence_for_kelly=float(r.get("min_confidence_for_kelly", 0.55)),
        auto_flatten_on_halt=bool(r.get("auto_flatten_on_halt", False)),
    )


def max_risk_per_trade(defaults: dict[str, Any] | None, regime: Regime) -> float:
    r = (defaults or {}).get("risk", {})
    hard = float(r.get("max_risk_per_trade", 0.02))  # 2%
    soft = float(r.get("max_risk_per_trade_soft", 0.01))  # 1%
    if regime in (Regime.HIGH_VOL, Regime.CRISIS):
        return min(soft, hard * float(r.get("high_vol_exposure_scale", 0.5)))
    return hard


def regime_stops(defaults: dict[str, Any] | None, regime: Regime) -> tuple[float, float]:
    table = (defaults or {}).get("risk", {}).get("regime_stops", {})
    row = table.get(regime.value, {})
    return float(row.get("k_sl", 1.5)), float(row.get("k_tp", 2.5))


def fractional_kelly(p_win: float, payoff: float = 2.0, fraction: float = 0.25) -> float:
    """
    Kelly f* = p - (1-p)/b where b = win/loss payoff ratio.
    Returns fraction * f* clipped to [0, 1].
    Only call with calibrated p_win (meta-labeler).
    """
    p = min(max(p_win, 0.0), 1.0)
    b = max(payoff, 1e-6)
    f = p - (1.0 - p) / b
    return max(0.0, min(1.0, fraction * f))


def check_signal(
    signal: Signal,
    portfolio: PortfolioState,
    kill: KillSwitchState,
    *,
    price: float,
    sector: str | None = None,
    limits: RiskLimits | None = None,
    defaults: dict[str, Any] | None = None,
    execution_mode: ExecutionMode = ExecutionMode.PAPER,
    atr: float | None = None,
) -> RiskCheckedOrder:
    """
    Map signal -> RiskCheckedOrder or raise RiskReject.
    Long-only: SELL closes/reduces existing long only.
    """
    lim = limits or limits_from_defaults(defaults)
    notes: list[str] = []

    if kill.halted:
        raise RiskReject(f"kill_switch: {kill.reason or 'halted'}")

    if signal.side == Side.HOLD:
        raise RiskReject("hold_no_order")

    if portfolio.drawdown_pct >= lim.max_portfolio_drawdown_pct:
        raise RiskReject("max_portfolio_drawdown")

    if portfolio.daily_pnl_pct <= -lim.max_daily_loss_pct:
        raise RiskReject("max_daily_loss")

    if price <= 0:
        raise RiskReject("invalid_price")

    k_sl, k_tp = regime_stops(defaults, signal.regime)
    stop_loss = signal.stop_loss
    take_profit = signal.take_profit
    if atr is not None and atr > 0:
        if signal.side == Side.BUY:
            stop_loss = price - k_sl * atr
            take_profit = price + k_tp * atr
        notes.append(f"stops regime={signal.regime.value} k_sl={k_sl} k_tp={k_tp}")

    # --- SELL: long exit only ---
    if signal.side == Side.SELL:
        pos_qty = portfolio.position_qty.get(signal.symbol, 0.0)
        if pos_qty <= 0:
            raise RiskReject("sell_no_long_position")
        # Ignore ML for size — full close default (signal.size_fraction may be 1.0)
        close_frac = 1.0 if not signal.use_ml_for_size else max(0.0, min(1.0, signal.size_fraction))
        if close_frac <= 0:
            close_frac = 1.0
        qty = pos_qty * close_frac
        notes.append("long_exit_only")
        order = RiskCheckedOrder(
            signal_id=signal.id,
            symbol=signal.symbol,
            side=Side.SELL,
            qty=round(qty, 6),
            stop_loss=stop_loss,
            take_profit=take_profit,
            execution_mode=execution_mode,
            regime=signal.regime,
            confidence_used=None,  # not used for exit sizing
            size_fraction=close_frac,
            risk_notes=notes,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
        return order.seal()

    # --- BUY ---
    if signal.side == Side.BUY:
        if portfolio.open_positions >= lim.max_open_positions:
            if signal.symbol not in portfolio.position_qty or portfolio.position_qty[signal.symbol] <= 0:
                raise RiskReject("max_open_positions")

        conf = signal.confidence
        if signal.use_ml_for_size:
            if conf < lim.min_confidence_for_kelly:
                raise RiskReject("confidence_below_kelly_floor")
            p_win = signal.p_win if signal.p_win is not None else conf
            kelly = fractional_kelly(p_win, payoff=k_tp / max(k_sl, 1e-6), fraction=lim.kelly_fraction)
            size_frac = min(signal.size_fraction or 1.0, kelly, 1.0)
            notes.append(f"fractional_kelly={kelly:.4f}")
        else:
            size_frac = min(signal.size_fraction or 0.0, 1.0)

        # Regime scale (high vol / crisis cut exposure)
        risk_cap = max_risk_per_trade(defaults, signal.regime)
        r = (defaults or {}).get("risk", {})
        if signal.regime in (Regime.HIGH_VOL, Regime.CRISIS):
            size_frac *= float(r.get("high_vol_exposure_scale", 0.5))
            notes.append(f"regime_scale={signal.regime.value}")

        # Vol-target style cap vs equity
        target_notional = portfolio.equity * min(size_frac, lim.max_position_pct)
        if target_notional <= 0:
            raise RiskReject("zero_size")

        # Hard risk-per-trade: risk ≈ qty * |entry - stop| ≤ risk_cap * equity
        if stop_loss is not None and stop_loss < price:
            stop_dist = price - stop_loss
            max_qty_risk = (risk_cap * portfolio.equity) / max(stop_dist, 1e-9)
            max_notional_risk = max_qty_risk * price
            if target_notional > max_notional_risk:
                notes.append(f"risk_cap={risk_cap:.2%} atr_stop")
                target_notional = max_notional_risk

        # Gross exposure check
        new_gross = portfolio.gross_exposure + (target_notional / max(portfolio.equity, 1e-9))
        if new_gross > lim.max_gross_exposure:
            raise RiskReject("max_gross_exposure")

        if sector:
            sec_exp = portfolio.sector_exposure.get(sector, 0.0) + (
                target_notional / max(portfolio.equity, 1e-9)
            )
            if sec_exp > lim.max_sector_exposure:
                raise RiskReject("max_sector_exposure")

        qty = target_notional / price
        if qty <= 0:
            raise RiskReject("zero_size")
        order = RiskCheckedOrder(
            signal_id=signal.id,
            symbol=signal.symbol,
            side=Side.BUY,
            qty=round(qty, 6),
            stop_loss=stop_loss,
            take_profit=take_profit,
            execution_mode=execution_mode,
            regime=signal.regime,
            confidence_used=conf,
            size_fraction=min(size_frac, target_notional / max(portfolio.equity, 1e-9)),
            risk_notes=notes,
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
        )
        return order.seal()

    raise RiskReject(f"unsupported_side:{signal.side}")
