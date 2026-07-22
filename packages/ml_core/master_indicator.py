"""
EliteQuant Master Indicator — BUY/SELL only when *all* core conditions align.

Philosophy (honest):
- Unanimous agreement reduces noise and overtrading (good for loss control).
- Indicators are correlated; "all green" ≠ guaranteed profit.
- Best used as a high-selectivity filter on paper, then measure real hit rate.

Core pillars (top-trader style checklist):
1) Trend: EMA20 > EMA50 > EMA200 (or reverse for sell)
2) Momentum: MACD line > signal & hist rising (or reverse)
3) Strength: ADX >= threshold
4) Pullback quality: RSI in healthy band (not extreme blow-off for entries)
5) Volatility: ATR% not dead, not crisis spike
6) Volume: volume >= SMA20
7) Structure: SuperTrend direction agrees
8) Stochastic: %K vs %D agrees with side
9) Ichimoku: price vs cloud agrees
10) VWAP: price side agrees (intraday institutional reference)
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from indicators.core import compute_all


def _f(row: pd.Series, k: str, default: float = np.nan) -> float:
    try:
        v = row.get(k, default)
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return default
        return float(v)
    except Exception:
        return default


def evaluate_master(
    ohlcv: pd.DataFrame,
    indicator_params: dict[str, Any] | None = None,
    *,
    adx_min: float = 20.0,
    atr_pct_min: float = 0.004,
    atr_pct_max: float = 0.09,
    rsi_buy_lo: float = 42.0,
    rsi_buy_hi: float = 68.0,
    rsi_sell_lo: float = 32.0,
    rsi_sell_hi: float = 58.0,
    require_all: bool = True,
    min_pass: int | None = None,
) -> dict[str, Any]:
    """
    If require_all=True: BUY only if every buy condition True; SELL only if every sell condition True.
    If require_all=False: need min_pass conditions (default 80% of checks).
    """
    df = compute_all(ohlcv.copy(), indicator_params)
    if len(df) < 60:
        return _empty("insufficient_bars")

    last = df.iloc[-1]
    prev = df.iloc[-2]

    close = _f(last, "close")
    e20, e50, e200 = _f(last, "ema_20"), _f(last, "ema_50"), _f(last, "ema_200")
    macd, macds, hist = _f(last, "macd"), _f(last, "macd_signal"), _f(last, "macd_hist")
    hist_p = _f(prev, "macd_hist", hist)
    adx = _f(last, "adx_14", 0)
    rsi = _f(last, "rsi_14", 50)
    atr_pct = _f(last, "atr_pct", 0)
    vol = _f(last, "volume", 0)
    vsm = _f(last, "volume_sma_20", vol)
    st_dir = _f(last, "supertrend_dir", 0)
    k, d = _f(last, "stoch_k", 50), _f(last, "stoch_d", 50)
    tenkan, kijun = _f(last, "tenkan"), _f(last, "kijun")
    sa, sb = _f(last, "senkou_a"), _f(last, "senkou_b")
    vwap = _f(last, "vwap", close)
    cloud_top = max(sa, sb) if not (np.isnan(sa) or np.isnan(sb)) else np.nan
    cloud_bot = min(sa, sb) if not (np.isnan(sa) or np.isnan(sb)) else np.nan

    buy_checks = {
        "ema_stack_bull": (not any(np.isnan(x) for x in (e20, e50, e200))) and e20 > e50 > e200 and close > e20,
        "macd_bull": (not any(np.isnan(x) for x in (macd, macds, hist))) and macd > macds and hist >= hist_p,
        "adx_strong": (not np.isnan(adx)) and adx >= adx_min,
        "rsi_healthy_buy": (not np.isnan(rsi)) and rsi_buy_lo <= rsi <= rsi_buy_hi,
        "atr_tradable": (not np.isnan(atr_pct)) and atr_pct_min <= atr_pct <= atr_pct_max,
        "volume_confirm": vsm <= 0 or vol >= 1.0 * vsm,
        "supertrend_bull": st_dir > 0,
        "stoch_bull": (not any(np.isnan(x) for x in (k, d))) and k >= d and k <= 80,
        "ichimoku_bull": (
            not any(np.isnan(x) for x in (tenkan, kijun, cloud_top))
            and close > cloud_top
            and tenkan >= kijun
        ),
        "vwap_bull": (not np.isnan(vwap)) and close >= vwap,
    }

    sell_checks = {
        "ema_stack_bear": (not any(np.isnan(x) for x in (e20, e50, e200))) and e20 < e50 < e200 and close < e20,
        "macd_bear": (not any(np.isnan(x) for x in (macd, macds, hist))) and macd < macds and hist <= hist_p,
        "adx_strong": (not np.isnan(adx)) and adx >= adx_min,
        "rsi_healthy_sell": (not np.isnan(rsi)) and rsi_sell_lo <= rsi <= rsi_sell_hi,
        "atr_tradable": (not np.isnan(atr_pct)) and atr_pct_min <= atr_pct <= atr_pct_max,
        "volume_confirm": vsm <= 0 or vol >= 0.9 * vsm,
        "supertrend_bear": st_dir < 0,
        "stoch_bear": (not any(np.isnan(x) for x in (k, d))) and k <= d and k >= 20,
        "ichimoku_bear": (
            not any(np.isnan(x) for x in (tenkan, kijun, cloud_bot))
            and close < cloud_bot
            and tenkan <= kijun
        ),
        "vwap_bear": (not np.isnan(vwap)) and close <= vwap,
    }

    n = len(buy_checks)
    buy_pass = sum(1 for v in buy_checks.values() if v)
    sell_pass = sum(1 for v in sell_checks.values() if v)
    need = n if require_all else int(min_pass or max(8, int(0.8 * n)))

    side = "HOLD"
    if buy_pass >= need and buy_pass > sell_pass:
        side = "BUY"
    elif sell_pass >= need and sell_pass > buy_pass:
        side = "SELL"

    # Probability-like score from agreement fraction
    frac = (buy_pass if side == "BUY" else sell_pass if side == "SELL" else max(buy_pass, sell_pass)) / max(n, 1)
    # stricter: only high when all met
    if require_all and side in ("BUY", "SELL"):
        prob = 0.55 + 0.40 * frac  # ~0.95 when all pass
    elif side in ("BUY", "SELL"):
        prob = 0.50 + 0.45 * frac
    else:
        prob = 0.50

    failed_buy = [k for k, v in buy_checks.items() if not v]
    failed_sell = [k for k, v in sell_checks.items() if not v]

    return {
        "side": side,
        "prob": float(np.clip(prob, 0.01, 0.99)),
        "buy_pass": buy_pass,
        "sell_pass": sell_pass,
        "need": need,
        "total_checks": n,
        "all_buy": buy_pass == n,
        "all_sell": sell_pass == n,
        "require_all": require_all,
        "buy_checks": buy_checks,
        "sell_checks": sell_checks,
        "failed_buy": failed_buy,
        "failed_sell": failed_sell,
        "price": close,
        "rsi": None if np.isnan(rsi) else round(rsi, 2),
        "adx": None if np.isnan(adx) else round(adx, 2),
        "atr_pct": None if np.isnan(atr_pct) else round(atr_pct, 5),
        "reasons": _reasons(side, buy_checks, sell_checks),
        "features": [
            float(x)
            for x in (
                0.0 if np.isnan(rsi) else rsi / 100,
                0.0 if np.isnan(adx) else adx / 50,
                0.0 if np.isnan(atr_pct) else atr_pct * 10,
                0.0 if np.isnan(hist) else np.tanh(hist),
                1.0 if buy_checks.get("ema_stack_bull") else 0.0,
                1.0 if buy_checks.get("supertrend_bull") else 0.0,
                1.0 if buy_checks.get("ichimoku_bull") else 0.0,
                buy_pass / n,
            )
        ],
    }


def _reasons(side: str, buy: dict[str, bool], sell: dict[str, bool]) -> list[str]:
    if side == "BUY":
        return [f"BUY:{k}" for k, v in buy.items() if v]
    if side == "SELL":
        return [f"SELL:{k}" for k, v in sell.items() if v]
    miss_b = [k for k, v in buy.items() if not v][:3]
    miss_s = [k for k, v in sell.items() if not v][:3]
    return [f"HOLD missing_buy={miss_b}", f"missing_sell={miss_s}"]


def _empty(msg: str) -> dict[str, Any]:
    return {
        "side": "HOLD",
        "prob": 0.5,
        "buy_pass": 0,
        "sell_pass": 0,
        "need": 10,
        "total_checks": 10,
        "all_buy": False,
        "all_sell": False,
        "require_all": True,
        "buy_checks": {},
        "sell_checks": {},
        "failed_buy": [],
        "failed_sell": [],
        "price": None,
        "reasons": [msg],
        "features": [0.0] * 8,
    }


# Regional practice universe (Yahoo symbols)
REGIONAL_UNIVERSE: dict[str, list[str]] = {
    "US": ["AAPL", "MSFT", "NVDA", "GOOGL", "AMZN", "META", "TSLA", "SPY", "QQQ", "JPM"],
    "India": [
        "RELIANCE.NS",
        "TCS.NS",
        "INFY.NS",
        "HDFCBANK.NS",
        "SBIN.NS",
        "ICICIBANK.NS",
        "BHARTIARTL.NS",
        "ITC.NS",
        "LT.NS",
        "AXISBANK.NS",
    ],
    "China": [
        "BABA",
        "PDD",
        "JD",
        "BIDU",
        "NIO",
        "0700.HK",
        "9988.HK",
        "3690.HK",
        "1211.HK",
    ],
    "Japan": [
        "7203.T",
        "6758.T",
        "9984.T",
        "6861.T",
        "8306.T",
        "9432.T",
        "4063.T",
    ],
    "Crypto": ["BTC-USD", "ETH-USD", "SOL-USD", "BNB-USD", "XRP-USD"],
    # Yahoo FX pairs
    "Forex": [
        "EURUSD=X",
        "GBPUSD=X",
        "USDJPY=X",
        "USDINR=X",
        "AUDUSD=X",
        "USDCNH=X",
        "USDCHF=X",
        "USDCAD=X",
    ],
    "Europe": ["SAP.DE", "ASML.AS", "SIE.DE", "AIR.PA", "MC.PA"],
}

# UI labels / order
REGION_OPTIONS: list[dict[str, str]] = [
    {"id": "India", "label": "India (NSE)", "desc": "RELIANCE, TCS, banks…"},
    {"id": "US", "label": "United States", "desc": "AAPL, NVDA, SPY…"},
    {"id": "China", "label": "China / HK", "desc": "BABA, Tencent, BYD…"},
    {"id": "Japan", "label": "Japan", "desc": "Toyota, Sony, SoftBank…"},
    {"id": "Crypto", "label": "Crypto", "desc": "BTC, ETH, SOL…"},
    {"id": "Forex", "label": "Forex", "desc": "EURUSD, USDINR, USDJPY…"},
    {"id": "Europe", "label": "Europe", "desc": "SAP, ASML, LVMH…"},
]


def available_regions() -> list[dict[str, Any]]:
    out = []
    for opt in REGION_OPTIONS:
        rid = opt["id"]
        syms = REGIONAL_UNIVERSE.get(rid, [])
        out.append({**opt, "count": len(syms), "sample": syms[:4]})
    return out


def flat_universe(regions: list[str] | None = None) -> list[str]:
    regions = regions or list(REGIONAL_UNIVERSE.keys())
    out: list[str] = []
    seen = set()
    for r in regions:
        key = r.strip()
        # normalize aliases
        aliases = {
            "india": "India",
            "us": "US",
            "usa": "US",
            "china": "China",
            "japan": "Japan",
            "crypto": "Crypto",
            "forex": "Forex",
            "fx": "Forex",
            "europe": "Europe",
            "eu": "Europe",
        }
        key = aliases.get(key.lower(), key)
        for s in REGIONAL_UNIVERSE.get(key, []):
            if s not in seen:
                seen.add(s)
                out.append(s)
    return out
