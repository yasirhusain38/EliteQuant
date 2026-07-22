"""Order / fill / position contracts."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from pydantic import BaseModel, Field

from contracts.enums import ExecutionMode, OrderStatus, Side


class OrderIntent(BaseModel):
    """Pre-risk intent (never sent to broker)."""

    symbol: str
    side: Side
    size_fraction: float = Field(ge=0.0, le=1.0)
    entry_ref: float | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    signal_id: UUID | None = None


class Order(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    client_order_id: str
    risk_checked_order_id: UUID
    symbol: str
    side: Side
    qty: float
    filled_qty: float = 0.0
    status: OrderStatus = OrderStatus.PENDING
    execution_mode: ExecutionMode = ExecutionMode.PAPER
    broker_order_id: str | None = None
    avg_fill_price: float | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class Fill(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    order_id: UUID
    symbol: str
    side: Side
    qty: float
    price: float
    fee: float = 0.0
    execution_mode: ExecutionMode = ExecutionMode.PAPER
    filled_at: datetime | None = None


class Position(BaseModel):
    symbol: str
    qty: float
    avg_price: float
    market_price: float | None = None
    unrealized_pnl: float | None = None
    sector: str | None = None
