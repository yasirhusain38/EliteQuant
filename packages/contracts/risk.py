"""Risk engine contracts — RiskCheckedOrder is the only path to execution."""

from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from typing import Any
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from contracts.enums import ExecutionMode, Regime, Side


class RiskLimits(BaseModel):
    vol_target_annual: float = 0.15
    kelly_fraction: float = 0.25
    max_position_pct: float = 0.05
    max_gross_exposure: float = 0.80
    max_sector_exposure: float = 0.25
    max_open_positions: int = 15
    max_daily_loss_pct: float = 0.03
    max_portfolio_drawdown_pct: float = 0.12
    min_confidence_for_kelly: float = 0.55
    auto_flatten_on_halt: bool = False


class PortfolioState(BaseModel):
    equity: float
    cash: float
    gross_exposure: float = 0.0
    daily_pnl_pct: float = 0.0
    drawdown_pct: float = 0.0
    open_positions: int = 0
    sector_exposure: dict[str, float] = Field(default_factory=dict)
    position_qty: dict[str, float] = Field(default_factory=dict)
    position_notional: dict[str, float] = Field(default_factory=dict)


class KillSwitchState(BaseModel):
    halted: bool = False
    reason: str | None = None
    halted_at: datetime | None = None
    auto_flatten: bool = False


class RiskCheckedOrder(BaseModel):
    """
    Immutable (by convention) order payload produced only by the Risk Engine.
    Execution Service MUST reject any order lacking a valid token/checksum.
    """

    id: UUID = Field(default_factory=uuid4)
    signal_id: UUID | None = None
    symbol: str
    side: Side
    qty: float = Field(gt=0)
    limit_price: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    execution_mode: ExecutionMode = ExecutionMode.PAPER
    regime: Regime = Regime.RANGING
    confidence_used: float | None = None
    size_fraction: float = Field(ge=0.0, le=1.0)
    limits_version: str = "v1"
    risk_notes: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime | None = None
    checksum: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)

    def compute_checksum(self) -> str:
        payload = (
            f"{self.id}|{self.symbol}|{self.side.value}|{self.qty}|"
            f"{self.stop_loss}|{self.take_profit}|{self.execution_mode.value}|"
            f"{self.limits_version}|{self.created_at.isoformat()}"
        )
        return sha256(payload.encode()).hexdigest()[:32]

    def seal(self) -> "RiskCheckedOrder":
        self.checksum = self.compute_checksum()
        return self

    def verify(self) -> bool:
        if not self.checksum:
            return False
        return self.checksum == self.compute_checksum()
