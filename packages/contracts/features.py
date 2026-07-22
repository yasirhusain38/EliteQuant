"""Feature schema and bar contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from contracts.enums import Regime


class Bar(BaseModel):
    symbol: str
    ts: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    timeframe: str = "15m"
    vwap: float | None = None


class TechnicalSnapshot(BaseModel):
    """Point-in-time technical features for one symbol/timeframe (completed bars only)."""

    symbol: str
    timeframe: str
    asof: datetime  # bar close time
    ema_20: float | None = None
    ema_50: float | None = None
    ema_200: float | None = None
    rsi_14: float | None = None
    atr_14: float | None = None
    atr_pct: float | None = None
    macd: float | None = None
    macd_signal: float | None = None
    macd_hist: float | None = None
    bb_mid: float | None = None
    bb_upper: float | None = None
    bb_lower: float | None = None
    bb_pct_b: float | None = None
    adx_14: float | None = None
    supertrend: float | None = None
    supertrend_dir: int | None = None  # 1 bull, -1 bear
    vwap: float | None = None
    obv: float | None = None
    volume: float | None = None
    volume_sma_20: float | None = None
    close: float | None = None
    # Stochastic (14,3,3)
    stoch_k: float | None = None
    stoch_d: float | None = None
    # Ichimoku
    tenkan: float | None = None
    kijun: float | None = None
    senkou_a: float | None = None
    senkou_b: float | None = None
    chikou: float | None = None
    cloud_color: int | None = None  # 1 bullish cloud, -1 bearish


class FeatureSchemaV1(BaseModel):
    """Versioned feature contract for train/serve parity."""

    schema_version: str = "FeatureSchemaV1"
    symbol: str
    asof: datetime
    ltf: TechnicalSnapshot | None = None
    itf: TechnicalSnapshot | None = None
    htf: TechnicalSnapshot | None = None
    regime: Regime = Regime.RANGING
    sentiment_score: float = 0.0  # [-1, 1]
    sentiment_source: str = "stub"
    portfolio_equity: float | None = None
    portfolio_drawdown: float | None = None
    extras: dict[str, Any] = Field(default_factory=dict)
