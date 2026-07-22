"""
MVP ensemble gating:
- Side from confluence rules
- Confidence = calibrated LightGBM meta-labeler p_win (BUY only)
- SELL exits: ignore ML for size
- RL shadow: log disagreement; does not drive size until promoted
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from contracts.enums import Regime, Side
from contracts.signals import ConfluenceResult, Signal


def gate_signal(
    confluence: ConfluenceResult,
    *,
    p_win: float | None = None,
    regime: Regime = Regime.RANGING,
    entry_ref: float | None = None,
    atr: float | None = None,
    k_sl: float = 1.5,
    k_tp: float = 2.5,
    sentiment_score: float = 0.0,
    rl_side: Side | None = None,
    rl_mode: str = "shadow",
    defaults: dict[str, Any] | None = None,
) -> Signal:
    ml_cfg = (defaults or {}).get("ml", {})
    conf_cfg = (defaults or {}).get("confluence", {})
    min_p = float(ml_cfg.get("min_p_win_buy", conf_cfg.get("min_confidence_buy", 0.55)))
    sell_uses_ml = bool(ml_cfg.get("sell_uses_ml_confidence", False))
    conflict_penalty = float(conf_cfg.get("conflict_penalty", 0.15))

    side = confluence.side if confluence.passes_gate else Side.HOLD
    reasons = [f"confluence side={confluence.side.value}", f"raw={confluence.raw_score:.3f}"]

    # Sentiment soft conflict dampen (not hard block)
    if side == Side.BUY and sentiment_score < -0.4:
        reasons.append("sentiment conflict vs BUY")
    if side == Side.SELL and sentiment_score > 0.4:
        reasons.append("sentiment conflict vs SELL")

    confidence = 0.0
    use_ml_for_size = False
    size_fraction = 0.0

    if side == Side.BUY:
        # Meta-labeler: confidence = P(win|signal); gate on min_p
        conf = float(p_win) if p_win is not None else 0.5  # neutral if model missing
        if sentiment_score < -0.4:
            conf = max(0.0, conf - conflict_penalty)
        if conf < min_p:
            reasons.append(f"BUY blocked: p_win {conf:.3f} < {min_p}")
            side = Side.HOLD
            confidence = conf
        else:
            confidence = conf
            use_ml_for_size = True
            # Provisional size before Risk Engine (Risk is last writer)
            size_fraction = min(1.0, max(0.0, (conf - 0.5) * 2.0))
            reasons.append(f"meta-label p_win={conf:.3f}")
    elif side == Side.SELL:
        # Long-exit: ignore ML confidence for size (full close by default)
        confidence = float(p_win) if p_win is not None else 0.0
        use_ml_for_size = sell_uses_ml
        size_fraction = 1.0  # risk engine maps to full/partial close of long
        reasons.append("SELL=long exit; ML size ignored")
    else:
        confidence = 0.0
        reasons.append("HOLD")

    # RL shadow: record disagreement, never override side in MVP unless primary
    if rl_side is not None and rl_mode == "shadow" and side != Side.HOLD and rl_side != side:
        reasons.append(f"RL shadow disagrees ({rl_side.value})")
    if rl_mode == "primary" and rl_side is not None:
        if rl_side == Side.HOLD and side != Side.HOLD:
            reasons.append("RL primary forces HOLD on disagreement")
            side = Side.HOLD
            size_fraction = 0.0
        elif rl_side != Side.HOLD:
            side = rl_side
            reasons.append("RL primary side")

    stop_loss = take_profit = None
    if entry_ref is not None and atr is not None and atr > 0 and side == Side.BUY:
        stop_loss = entry_ref - k_sl * atr
        take_profit = entry_ref + k_tp * atr
    elif entry_ref is not None and atr is not None and atr > 0 and side == Side.SELL:
        # Exit levels informational for trailing; not short opens
        stop_loss = entry_ref + k_sl * atr
        take_profit = entry_ref - k_tp * atr

    return Signal(
        id=uuid4(),
        symbol=confluence.symbol,
        asof=confluence.asof or datetime.now(timezone.utc),
        side=side,
        confidence=confidence,
        p_win=p_win,
        size_fraction=size_fraction,
        stop_loss=stop_loss,
        take_profit=take_profit,
        entry_ref=entry_ref,
        regime=regime,
        confluence=confluence,
        reasons=reasons,
        use_ml_for_size=use_ml_for_size,
        metadata={"rl_mode": rl_mode, "rl_side": rl_side.value if rl_side else None},
    )
