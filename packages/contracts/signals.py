"""Signal and confluence contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from contracts.enums import Regime, Side, SetupId


class SetupScore(BaseModel):
    setup_id: SetupId
    timeframe: str
    side: Side
    score: float = Field(ge=-1.0, le=1.0)
    reasons: list[str] = Field(default_factory=list)


class ConfluenceResult(BaseModel):
    symbol: str
    asof: datetime
    side: Side
    setups: list[SetupScore]
    htf_agree_count: int
    itf_agree_count: int
    raw_score: float
    passes_gate: bool
    detail: dict[str, Any] = Field(default_factory=dict)


class Signal(BaseModel):
    """BUY / SELL / HOLD with confidence, size suggestion, and risk levels."""

    id: UUID = Field(default_factory=uuid4)
    symbol: str
    asof: datetime
    side: Side
    confidence: float = Field(ge=0.0, le=1.0, description="Calibrated P(win|signal) for BUY")
    p_win: float | None = Field(
        default=None, description="Meta-labeler P(win|signal); used for BUY only"
    )
    size_fraction: float = Field(
        ge=0.0, le=1.0, description="Suggested fraction of risk budget before Risk Engine"
    )
    stop_loss: float | None = None
    take_profit: float | None = None
    entry_ref: float | None = None
    regime: Regime = Regime.RANGING
    confluence: ConfluenceResult | None = None
    reasons: list[str] = Field(default_factory=list)
    model_version: str = "rules+lgbm-mvp"
    use_ml_for_size: bool = True  # False for SELL exits
    metadata: dict[str, Any] = Field(default_factory=dict)
