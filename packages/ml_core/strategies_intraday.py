"""
Ensemble of well-known intraday / short-horizon strategy votes.
Inspired by common institutional/retail playbooks (not copies of proprietary systems):
- Opening Range Breakout (ORB)
- VWAP reversion / reclaim
- EMA trend momentum + volume
- RSI + Bollinger mean reversion
- SuperTrend trend following
- MACD momentum
- Stochastic cross
- ADX regime filter

Each returns side ∈ {-1, 0, +1} and strength ∈ [0, 1].
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from indicators.core import compute_all


def _safe(row: pd.Series, key: str, default: float = np.nan) -> float:
    v = row.get(key, default)
    try:
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return default
        return float(v)
    except Exception:
        return default


def strategy_orb(df: pd.DataFrame) -> tuple[int, float, str]:
    """Opening range breakout: first N bars high/low break with volume."""
    if len(df) < 30:
        return 0, 0.0, "orb_short"
    n = min(5, max(2, len(df) // 40))
    window = df.iloc[-(n + 20) : -1] if len(df) > n + 20 else df.iloc[:-1]
    if len(window) < n:
        return 0, 0.0, "orb_short"
    or_high = float(window["high"].iloc[:n].max())
    or_low = float(window["low"].iloc[:n].min())
    last = df.iloc[-1]
    close = float(last["close"])
    vol = float(last["volume"]) if pd.notna(last["volume"]) else 0
    vsm = float(last["volume_sma_20"]) if "volume_sma_20" in last and pd.notna(last.get("volume_sma_20")) else vol
    vol_ok = vsm <= 0 or vol >= 1.1 * vsm
    if close > or_high and vol_ok:
        strength = min(1.0, (close - or_high) / max(or_high * 0.005, 1e-6))
        return 1, float(0.55 + 0.35 * min(strength, 1.0)), "ORB breakout long"
    if close < or_low and vol_ok:
        strength = min(1.0, (or_low - close) / max(or_low * 0.005, 1e-6))
        return -1, float(0.55 + 0.35 * min(strength, 1.0)), "ORB breakdown short/exit"
    return 0, 0.0, "ORB inside range"


def strategy_vwap(df: pd.DataFrame) -> tuple[int, float, str]:
    last = df.iloc[-1]
    close = _safe(last, "close")
    vwap = _safe(last, "vwap")
    rsi = _safe(last, "rsi_14", 50)
    if np.isnan(close) or np.isnan(vwap):
        return 0, 0.0, "vwap_na"
    dist = (close - vwap) / max(abs(vwap), 1e-6)
    # reclaim VWAP with RSI not overbought
    if close >= vwap and dist < 0.01 and 45 <= rsi <= 65:
        return 1, 0.65, "VWAP reclaim / hold above"
    # extended above VWAP mean-revert exit bias
    if dist > 0.02 and rsi > 70:
        return -1, 0.6, "VWAP extension fade/exit"
    if close < vwap and dist > -0.015 and rsi < 40:
        return 1, 0.55, "VWAP dip buy (mild)"
    if close < vwap and dist < -0.02:
        return -1, 0.55, "Below VWAP pressure"
    return 0, 0.2, "VWAP neutral"


def strategy_ema_momentum(df: pd.DataFrame) -> tuple[int, float, str]:
    last = df.iloc[-1]
    e20, e50, e200 = _safe(last, "ema_20"), _safe(last, "ema_50"), _safe(last, "ema_200")
    close = _safe(last, "close")
    vol = _safe(last, "volume", 0)
    vsm = _safe(last, "volume_sma_20", vol)
    if any(np.isnan(x) for x in (e20, e50, e200, close)):
        return 0, 0.0, "ema_na"
    if e20 > e50 > e200 and close > e20 and (vsm <= 0 or vol >= vsm):
        return 1, 0.75, "EMA stack bull + volume"
    if e20 < e50 < e200 and close < e20:
        return -1, 0.7, "EMA stack bear"
    return 0, 0.15, "EMA mixed"


def strategy_mean_reversion(df: pd.DataFrame) -> tuple[int, float, str]:
    last = df.iloc[-1]
    rsi = _safe(last, "rsi_14", 50)
    pct_b = _safe(last, "bb_pct_b", 0.5)
    if np.isnan(rsi) or np.isnan(pct_b):
        return 0, 0.0, "mr_na"
    if rsi < 30 and pct_b < 0.15:
        return 1, 0.7, "RSI/BB oversold bounce"
    if rsi > 70 and pct_b > 0.85:
        return -1, 0.7, "RSI/BB overbought fade"
    return 0, 0.1, "MR neutral"


def strategy_supertrend(df: pd.DataFrame) -> tuple[int, float, str]:
    last = df.iloc[-1]
    d = last.get("supertrend_dir")
    adx = _safe(last, "adx_14", 0)
    if d is None or (isinstance(d, float) and np.isnan(d)):
        return 0, 0.0, "st_na"
    d = int(d)
    if d > 0 and adx >= 18:
        return 1, min(0.85, 0.5 + adx / 100), "SuperTrend bull + ADX"
    if d < 0 and adx >= 18:
        return -1, min(0.85, 0.5 + adx / 100), "SuperTrend bear + ADX"
    return 0, 0.1, "SuperTrend flat"


def strategy_macd(df: pd.DataFrame) -> tuple[int, float, str]:
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else last
    h = _safe(last, "macd_hist", 0)
    hp = _safe(prev, "macd_hist", 0)
    if np.isnan(h):
        return 0, 0.0, "macd_na"
    if h > 0 and h > hp:
        return 1, 0.6, "MACD hist rising"
    if h < 0 and h < hp:
        return -1, 0.6, "MACD hist falling"
    return 0, 0.1, "MACD flat"


def strategy_stoch(df: pd.DataFrame) -> tuple[int, float, str]:
    last = df.iloc[-1]
    k, d = _safe(last, "stoch_k", 50), _safe(last, "stoch_d", 50)
    if np.isnan(k) or np.isnan(d):
        return 0, 0.0, "stoch_na"
    if k < 25 and k > d:
        return 1, 0.65, "Stoch OS cross up"
    if k > 75 and k < d:
        return -1, 0.65, "Stoch OB cross down"
    return 0, 0.1, "Stoch mid"


STRATEGIES = {
    "orb": strategy_orb,
    "vwap": strategy_vwap,
    "ema_momentum": strategy_ema_momentum,
    "mean_reversion": strategy_mean_reversion,
    "supertrend": strategy_supertrend,
    "macd": strategy_macd,
    "stochastic": strategy_stoch,
}


def evaluate_all_strategies(
    ohlcv: pd.DataFrame,
    indicator_params: dict[str, Any] | None = None,
    weights: dict[str, float] | None = None,
) -> dict[str, Any]:
    """
    Weighted ensemble of strategy votes.
    Returns side BUY/SELL/HOLD, probability-like score, breakdown.
    """
    df = compute_all(ohlcv.copy(), indicator_params)
    if len(df) < 30:
        return {
            "side": "HOLD",
            "score": 0.0,
            "prob": 0.5,
            "votes": {},
            "reasons": ["insufficient history"],
        }

    w = weights or {k: 1.0 for k in STRATEGIES}
    long_score = 0.0
    short_score = 0.0
    wsum = 0.0
    votes: dict[str, Any] = {}
    reasons: list[str] = []

    # ADX regime: boost trend strategies, dampen MR in strong trend
    adx = _safe(df.iloc[-1], "adx_14", 20)
    for name, fn in STRATEGIES.items():
        side, strength, reason = fn(df)
        ww = float(w.get(name, 1.0))
        if name in ("ema_momentum", "supertrend", "macd", "orb") and adx >= 25:
            ww *= 1.25
        if name in ("mean_reversion", "stochastic", "vwap") and adx >= 30:
            ww *= 0.7
        votes[name] = {"side": side, "strength": round(strength, 3), "weight": round(ww, 3), "reason": reason}
        if side > 0:
            long_score += ww * strength
            reasons.append(reason)
        elif side < 0:
            short_score += ww * strength
            reasons.append(reason)
        wsum += ww

    # normalize
    long_n = long_score / max(wsum, 1e-9)
    short_n = short_score / max(wsum, 1e-9)
    net = long_n - short_n
    # map net ∈ [-1,1] to prob-like
    prob = float(1 / (1 + np.exp(-4 * net)))  # sigmoid
    if net > 0.12 and long_n >= 0.25:
        side = "BUY"
        score = float(net)
    elif net < -0.12 and short_n >= 0.25:
        side = "SELL"
        score = float(-net)
    else:
        side = "HOLD"
        score = float(abs(net))

    agree = sum(1 for v in votes.values() if (v["side"] > 0 and side == "BUY") or (v["side"] < 0 and side == "SELL"))
    return {
        "side": side,
        "score": round(score, 4),
        "prob": round(prob, 4),
        "long_score": round(long_n, 4),
        "short_score": round(short_n, 4),
        "agree_count": agree,
        "adx": None if np.isnan(adx) else round(adx, 2),
        "votes": votes,
        "reasons": reasons[:8],
        "price": float(df.iloc[-1]["close"]),
        "features": _state_vector(df),
    }


def _state_vector(df: pd.DataFrame) -> list[float]:
    last = df.iloc[-1]
    keys = ["rsi_14", "atr_pct", "macd_hist", "bb_pct_b", "adx_14", "stoch_k", "supertrend_dir"]
    out = []
    for k in keys:
        v = _safe(last, k, 0.0)
        if np.isnan(v):
            v = 0.0
        out.append(float(v))
    # relative position vs ema20
    c = _safe(last, "close", 0)
    e = _safe(last, "ema_20", c)
    out.append(float((c - e) / max(abs(e), 1e-6)))
    return out
