"""Shared enumerations."""

from enum import Enum


class Side(str, Enum):
    HOLD = "HOLD"
    BUY = "BUY"
    SELL = "SELL"  # long-only MVP: reduce/close long only


class Regime(str, Enum):
    TRENDING = "trending"
    RANGING = "ranging"
    HIGH_VOL = "high_vol"
    CRISIS = "crisis"


class ExecutionMode(str, Enum):
    PAPER = "PAPER"
    LIVE = "LIVE"
    BACKTEST = "BACKTEST"
    SHADOW = "SHADOW"


class OrderStatus(str, Enum):
    PENDING = "PENDING"
    SUBMITTED = "SUBMITTED"
    PARTIAL = "PARTIAL"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    REJECTED = "REJECTED"


class SetupId(str, Enum):
    A = "A"  # EMA + RSI + ATR
    B = "B"  # VWAP + SuperTrend + Volume/OBV
    C = "C"  # MACD + BB + ADX
    D = "D"  # Stochastic + BB mean-reversion / breakout
    E = "E"  # Ichimoku + ADX trend strength
