"""
Pure NumPy/Pandas indicators with pinned defaults matching configs/defaults.yaml.
Warmup: use only completed bars. SuperTrend/MACD/BB/ADX must match Pine fixtures within epsilon.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def sma(series: pd.Series | np.ndarray, period: int) -> pd.Series:
    s = pd.Series(series, dtype=float)
    return s.rolling(period, min_periods=period).mean()


def ema(series: pd.Series | np.ndarray, period: int) -> pd.Series:
    s = pd.Series(series, dtype=float)
    return s.ewm(span=period, adjust=False, min_periods=period).mean()


def rsi(close: pd.Series | np.ndarray, period: int = 14) -> pd.Series:
    s = pd.Series(close, dtype=float)
    delta = s.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    out = 100 - (100 / (1 + rs))
    return out


def atr(
    high: pd.Series | np.ndarray,
    low: pd.Series | np.ndarray,
    close: pd.Series | np.ndarray,
    period: int = 14,
) -> pd.Series:
    h = pd.Series(high, dtype=float)
    l = pd.Series(low, dtype=float)
    c = pd.Series(close, dtype=float)
    prev_c = c.shift(1)
    tr = pd.concat([(h - l), (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    return tr.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()


def macd(
    close: pd.Series | np.ndarray,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> tuple[pd.Series, pd.Series, pd.Series]:
    c = pd.Series(close, dtype=float)
    line = ema(c, fast) - ema(c, slow)
    sig = ema(line, signal)
    hist = line - sig
    return line, sig, hist


def bollinger(
    close: pd.Series | np.ndarray,
    period: int = 20,
    std_mult: float = 2.0,
) -> tuple[pd.Series, pd.Series, pd.Series, pd.Series]:
    c = pd.Series(close, dtype=float)
    mid = sma(c, period)
    std = c.rolling(period, min_periods=period).std(ddof=0)
    upper = mid + std_mult * std
    lower = mid - std_mult * std
    pct_b = (c - lower) / (upper - lower).replace(0, np.nan)
    return mid, upper, lower, pct_b


def adx(
    high: pd.Series | np.ndarray,
    low: pd.Series | np.ndarray,
    close: pd.Series | np.ndarray,
    period: int = 14,
) -> pd.Series:
    h = pd.Series(high, dtype=float)
    l = pd.Series(low, dtype=float)
    c = pd.Series(close, dtype=float)
    up = h.diff()
    down = -l.diff()
    plus_dm = np.where((up > down) & (up > 0), up, 0.0)
    minus_dm = np.where((down > up) & (down > 0), down, 0.0)
    tr = atr(h, l, c, period)  # reuse smoothed TR style via ewm below
    # True range raw for DI
    prev_c = c.shift(1)
    tr_raw = pd.concat([(h - l), (h - prev_c).abs(), (l - prev_c).abs()], axis=1).max(axis=1)
    atr_s = tr_raw.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    plus_di = 100 * pd.Series(plus_dm, index=h.index).ewm(
        alpha=1 / period, min_periods=period, adjust=False
    ).mean() / atr_s.replace(0, np.nan)
    minus_di = 100 * pd.Series(minus_dm, index=h.index).ewm(
        alpha=1 / period, min_periods=period, adjust=False
    ).mean() / atr_s.replace(0, np.nan)
    dx = (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan) * 100
    return dx.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()


def supertrend(
    high: pd.Series | np.ndarray,
    low: pd.Series | np.ndarray,
    close: pd.Series | np.ndarray,
    period: int = 10,
    multiplier: float = 3.0,
) -> tuple[pd.Series, pd.Series]:
    """Return (supertrend_line, direction) where direction is +1 bull / -1 bear."""
    h = pd.Series(high, dtype=float)
    l = pd.Series(low, dtype=float)
    c = pd.Series(close, dtype=float)
    atr_v = atr(h, l, c, period)
    hl2 = (h + l) / 2.0
    basic_ub = hl2 + multiplier * atr_v
    basic_lb = hl2 - multiplier * atr_v

    final_ub = basic_ub.copy()
    final_lb = basic_lb.copy()
    for i in range(1, len(c)):
        if np.isnan(basic_ub.iloc[i]):
            continue
        final_ub.iloc[i] = (
            basic_ub.iloc[i]
            if (basic_ub.iloc[i] < final_ub.iloc[i - 1] or c.iloc[i - 1] > final_ub.iloc[i - 1])
            else final_ub.iloc[i - 1]
        )
        final_lb.iloc[i] = (
            basic_lb.iloc[i]
            if (basic_lb.iloc[i] > final_lb.iloc[i - 1] or c.iloc[i - 1] < final_lb.iloc[i - 1])
            else final_lb.iloc[i - 1]
        )

    st = pd.Series(np.nan, index=c.index, dtype=float)
    direction = pd.Series(1, index=c.index, dtype=int)
    for i in range(1, len(c)):
        if np.isnan(final_ub.iloc[i]) or np.isnan(final_lb.iloc[i]):
            continue
        prev = st.iloc[i - 1]
        if np.isnan(prev):
            st.iloc[i] = final_lb.iloc[i]
            direction.iloc[i] = 1
            continue
        if prev == final_ub.iloc[i - 1]:
            if c.iloc[i] <= final_ub.iloc[i]:
                st.iloc[i] = final_ub.iloc[i]
                direction.iloc[i] = -1
            else:
                st.iloc[i] = final_lb.iloc[i]
                direction.iloc[i] = 1
        else:
            if c.iloc[i] >= final_lb.iloc[i]:
                st.iloc[i] = final_lb.iloc[i]
                direction.iloc[i] = 1
            else:
                st.iloc[i] = final_ub.iloc[i]
                direction.iloc[i] = -1
    return st, direction


def vwap(
    high: pd.Series | np.ndarray,
    low: pd.Series | np.ndarray,
    close: pd.Series | np.ndarray,
    volume: pd.Series | np.ndarray,
    session_ids: pd.Series | np.ndarray | None = None,
) -> pd.Series:
    h = pd.Series(high, dtype=float)
    l = pd.Series(low, dtype=float)
    c = pd.Series(close, dtype=float)
    v = pd.Series(volume, dtype=float)
    tp = (h + l + c) / 3.0
    if session_ids is None:
        cum_tp_v = (tp * v).cumsum()
        cum_v = v.cumsum().replace(0, np.nan)
        return cum_tp_v / cum_v
    sid = pd.Series(session_ids)
    cum_tp_v = (tp * v).groupby(sid).cumsum()
    cum_v = v.groupby(sid).cumsum().replace(0, np.nan)
    return cum_tp_v / cum_v


def obv(close: pd.Series | np.ndarray, volume: pd.Series | np.ndarray) -> pd.Series:
    c = pd.Series(close, dtype=float)
    v = pd.Series(volume, dtype=float)
    direction = np.sign(c.diff()).fillna(0.0)
    return (direction * v).cumsum()


def stochastic(
    high: pd.Series | np.ndarray,
    low: pd.Series | np.ndarray,
    close: pd.Series | np.ndarray,
    k_period: int = 14,
    d_period: int = 3,
    smooth: int = 3,
) -> tuple[pd.Series, pd.Series]:
    """
    Stochastic oscillator:
      %K_raw = 100 * (C - L_n) / (H_n - L_n)
      %K = SMA(%K_raw, smooth)
      %D = SMA(%K, d_period)
    Used for mean-reversion (OS/OB) and breakout confirmation when aligned with BB.
    """
    h = pd.Series(high, dtype=float)
    l = pd.Series(low, dtype=float)
    c = pd.Series(close, dtype=float)
    lowest = l.rolling(k_period, min_periods=k_period).min()
    highest = h.rolling(k_period, min_periods=k_period).max()
    denom = (highest - lowest).replace(0, np.nan)
    k_raw = 100.0 * (c - lowest) / denom
    k = k_raw.rolling(smooth, min_periods=smooth).mean()
    d = k.rolling(d_period, min_periods=d_period).mean()
    return k, d


def ichimoku(
    high: pd.Series | np.ndarray,
    low: pd.Series | np.ndarray,
    close: pd.Series | np.ndarray,
    tenkan: int = 9,
    kijun: int = 26,
    senkou_b: int = 52,
    displacement: int = 26,
) -> dict[str, pd.Series]:
    """
    Ichimoku cloud (standard periods 9/26/52, displacement 26).
    Cloud bullish when Senkou A > Senkou B (at displaced position).
    """
    h = pd.Series(high, dtype=float)
    l = pd.Series(low, dtype=float)
    c = pd.Series(close, dtype=float)

    def mid(period: int) -> pd.Series:
        return (h.rolling(period, min_periods=period).max() + l.rolling(period, min_periods=period).min()) / 2.0

    tenkan_sen = mid(tenkan)
    kijun_sen = mid(kijun)
    senkou_span_a = ((tenkan_sen + kijun_sen) / 2.0).shift(displacement)
    senkou_span_b = mid(senkou_b).shift(displacement)
    chikou = c.shift(-displacement)  # plotted backward; for scoring use historical only
    cloud_color = np.where(senkou_span_a > senkou_span_b, 1, -1)
    return {
        "tenkan": tenkan_sen,
        "kijun": kijun_sen,
        "senkou_a": senkou_span_a,
        "senkou_b": senkou_span_b,
        "chikou": chikou,
        "cloud_color": pd.Series(cloud_color, index=c.index, dtype=int),
    }


def compute_all(
    df: pd.DataFrame,
    params: dict[str, Any] | None = None,
) -> pd.DataFrame:
    """
    Compute full indicator set on OHLCV DataFrame with columns:
    open, high, low, close, volume (optional session for VWAP).
    """
    p = {
        "ema_fast": 20,
        "ema_mid": 50,
        "ema_slow": 200,
        "rsi_period": 14,
        "atr_period": 14,
        "macd_fast": 12,
        "macd_slow": 26,
        "macd_signal": 9,
        "bb_period": 20,
        "bb_std": 2.0,
        "adx_period": 14,
        "supertrend_period": 10,
        "supertrend_multiplier": 3.0,
        "stoch_k": 14,
        "stoch_d": 3,
        "stoch_smooth": 3,
        "ichimoku_tenkan": 9,
        "ichimoku_kijun": 26,
        "ichimoku_senkou_b": 52,
        "ichimoku_displacement": 26,
    }
    if params:
        p.update(params)

    out = df.copy()
    out["ema_20"] = ema(out["close"], p["ema_fast"])
    out["ema_50"] = ema(out["close"], p["ema_mid"])
    out["ema_200"] = ema(out["close"], p["ema_slow"])
    out["rsi_14"] = rsi(out["close"], p["rsi_period"])
    out["atr_14"] = atr(out["high"], out["low"], out["close"], p["atr_period"])
    out["atr_pct"] = out["atr_14"] / out["close"].replace(0, np.nan)
    macd_line, macd_sig, macd_hist = macd(
        out["close"], p["macd_fast"], p["macd_slow"], p["macd_signal"]
    )
    out["macd"] = macd_line
    out["macd_signal"] = macd_sig
    out["macd_hist"] = macd_hist
    bb_mid, bb_up, bb_lo, pct_b = bollinger(out["close"], p["bb_period"], p["bb_std"])
    out["bb_mid"] = bb_mid
    out["bb_upper"] = bb_up
    out["bb_lower"] = bb_lo
    out["bb_pct_b"] = pct_b
    out["adx_14"] = adx(out["high"], out["low"], out["close"], p["adx_period"])
    st, st_dir = supertrend(
        out["high"],
        out["low"],
        out["close"],
        p["supertrend_period"],
        p["supertrend_multiplier"],
    )
    out["supertrend"] = st
    out["supertrend_dir"] = st_dir
    session = out["session"] if "session" in out.columns else None
    out["vwap"] = vwap(out["high"], out["low"], out["close"], out["volume"], session)
    out["obv"] = obv(out["close"], out["volume"])
    out["volume_sma_20"] = sma(out["volume"], 20)
    sk, sd = stochastic(
        out["high"],
        out["low"],
        out["close"],
        p["stoch_k"],
        p["stoch_d"],
        p["stoch_smooth"],
    )
    out["stoch_k"] = sk
    out["stoch_d"] = sd
    ichi = ichimoku(
        out["high"],
        out["low"],
        out["close"],
        p["ichimoku_tenkan"],
        p["ichimoku_kijun"],
        p["ichimoku_senkou_b"],
        p["ichimoku_displacement"],
    )
    for k, v in ichi.items():
        out[k if k != "cloud_color" else "cloud_color"] = v
        if k == "tenkan":
            out["tenkan"] = v
        elif k == "kijun":
            out["kijun"] = v
        elif k == "senkou_a":
            out["senkou_a"] = v
        elif k == "senkou_b":
            out["senkou_b"] = v
        elif k == "chikou":
            out["chikou"] = v
        elif k == "cloud_color":
            out["cloud_color"] = v
    return out
