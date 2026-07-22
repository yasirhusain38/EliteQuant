"""
Auto buy/sell signal markers on price history (no manual generate).
Uses multi-indicator votes + optional trained meta-labeler for confidence.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from indicators.core import compute_all


def _vote_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Per-bar independent indicator votes (long-only oriented)."""
    out = pd.DataFrame(index=df.index)
    out["ema_bull"] = (df["ema_20"] > df["ema_50"]) & (df["ema_50"] > df["ema_200"])
    out["ema_bear"] = (df["ema_20"] < df["ema_50"]) & (df["ema_50"] < df["ema_200"])
    out["rsi_bull"] = (df["rsi_14"] >= 40) & (df["rsi_14"] <= 65)
    out["rsi_bear"] = (df["rsi_14"] >= 35) & (df["rsi_14"] <= 60)
    out["macd_bull"] = df["macd"] > df["macd_signal"]
    out["macd_bear"] = df["macd"] < df["macd_signal"]
    out["st_bull"] = df["supertrend_dir"] > 0
    out["st_bear"] = df["supertrend_dir"] < 0
    out["adx_ok"] = df["adx_14"] >= 20
    out["stoch_bull"] = df["stoch_k"] > df["stoch_d"]
    out["stoch_bear"] = df["stoch_k"] < df["stoch_d"]
    cloud_top = df[["senkou_a", "senkou_b"]].max(axis=1)
    cloud_bot = df[["senkou_a", "senkou_b"]].min(axis=1)
    out["ichi_bull"] = (df["close"] > cloud_top) & (df["tenkan"] >= df["kijun"])
    out["ichi_bear"] = (df["close"] < cloud_bot) & (df["tenkan"] <= df["kijun"])
    out["vwap_bull"] = df["close"] >= df["vwap"]
    out["vwap_bear"] = df["close"] <= df["vwap"]

    buy_cols = ["ema_bull", "rsi_bull", "macd_bull", "st_bull", "adx_ok", "stoch_bull", "ichi_bull", "vwap_bull"]
    sell_cols = ["ema_bear", "rsi_bear", "macd_bear", "st_bear", "adx_ok", "stoch_bear", "ichi_bear", "vwap_bear"]
    out["buy_votes"] = out[buy_cols].sum(axis=1)
    out["sell_votes"] = out[sell_cols].sum(axis=1)
    return out


def generate_chart_signals(
    ohlcv: pd.DataFrame,
    *,
    indicator_params: dict[str, Any] | None = None,
    min_votes: int = 3,
    cooldown_bars: int = 5,
    p_win_model: Any | None = None,
) -> dict[str, Any]:
    """
    Returns candles + markers + latest signal for chart overlay.
    Markers only when side flips or re-confirms after cooldown.
    """
    df = compute_all(ohlcv.copy(), indicator_params)
    votes = _vote_frame(df)
    df = df.join(votes)

    markers: list[dict[str, Any]] = []
    last_side = "HOLD"
    last_i = -999
    sides = []

    for i in range(len(df)):
        row = df.iloc[i]
        bv = int(row["buy_votes"]) if pd.notna(row["buy_votes"]) else 0
        sv = int(row["sell_votes"]) if pd.notna(row["sell_votes"]) else 0
        side = "HOLD"
        if bv >= min_votes and bv > sv:
            side = "BUY"
        elif sv >= min_votes and sv > bv:
            side = "SELL"
        sides.append(side)

        emit = False
        if side in ("BUY", "SELL"):
            if side != last_side or (i - last_i) >= cooldown_bars:
                emit = True
        if not emit or pd.isna(row["close"]):
            continue

        conf = min(0.95, 0.45 + 0.07 * max(bv, sv))
        # optional model boost
        if p_win_model is not None and side == "BUY":
            try:
                feats = _feature_row(row)
                if hasattr(p_win_model, "predict_proba"):
                    pred = float(p_win_model.predict_proba(feats.reshape(1, -1))[0, 1])
                    conf = float(0.5 * conf + 0.5 * pred)
            except Exception:
                pass

        ts = df.index[i]
        tstr = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)
        day = tstr[:10]
        atr = float(row["atr_14"]) if pd.notna(row["atr_14"]) else None
        close = float(row["close"])
        sl = tp = None
        if atr and side == "BUY":
            sl = close - 1.5 * atr
            tp = close + 2.5 * atr
        elif atr and side == "SELL":
            sl = close + 1.5 * atr
            tp = close - 2.5 * atr

        markers.append(
            {
                "time": day,
                "position": "belowBar" if side == "BUY" else "aboveBar",
                "color": "#22c55e" if side == "BUY" else "#f43f5e",
                "shape": "arrowUp" if side == "BUY" else "arrowDown",
                "text": f"{side} {int(conf * 100)}%",
                "side": side,
                "confidence": round(conf, 3),
                "price": close,
                "votes": bv if side == "BUY" else sv,
                "stop_loss": sl,
                "take_profit": tp,
            }
        )
        last_side = side
        last_i = i

    bars = []
    for ts, row in df.iterrows():
        tstr = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)
        bars.append(
            {
                "time": tstr,
                "open": round(float(row["open"]), 4),
                "high": round(float(row["high"]), 4),
                "low": round(float(row["low"]), 4),
                "close": round(float(row["close"]), 4),
                "volume": float(row["volume"]) if pd.notna(row["volume"]) else 0.0,
            }
        )

    latest_side = sides[-1] if sides else "HOLD"
    latest_row = df.iloc[-1]
    latest = {
        "side": latest_side,
        "confidence": markers[-1]["confidence"] if markers and markers[-1]["side"] == latest_side else 0.0,
        "price": float(latest_row["close"]),
        "buy_votes": int(latest_row["buy_votes"]) if pd.notna(latest_row["buy_votes"]) else 0,
        "sell_votes": int(latest_row["sell_votes"]) if pd.notna(latest_row["sell_votes"]) else 0,
        "rsi": float(latest_row["rsi_14"]) if pd.notna(latest_row["rsi_14"]) else None,
        "adx": float(latest_row["adx_14"]) if pd.notna(latest_row["adx_14"]) else None,
        "asof": bars[-1]["time"] if bars else None,
    }
    if markers:
        # prefer most recent marker if still aligned
        latest["last_marker"] = markers[-1]

    return {
        "bars": bars,
        "markers": markers,
        "latest": latest,
        "stats": {
            "buy_markers": sum(1 for m in markers if m["side"] == "BUY"),
            "sell_markers": sum(1 for m in markers if m["side"] == "SELL"),
            "min_votes": min_votes,
        },
    }


def _feature_row(row: pd.Series) -> np.ndarray:
    keys = [
        "rsi_14",
        "atr_pct",
        "macd_hist",
        "bb_pct_b",
        "adx_14",
        "stoch_k",
        "buy_votes",
        "sell_votes",
    ]
    vals = []
    for k in keys:
        v = row.get(k, 0.0)
        vals.append(0.0 if v is None or (isinstance(v, float) and np.isnan(v)) else float(v))
    return np.array(vals, dtype=float)


def build_training_matrix(
    ohlcv: pd.DataFrame,
    indicator_params: dict[str, Any] | None = None,
    horizon: int = 5,
    min_votes: int = 3,
) -> tuple[np.ndarray, np.ndarray]:
    """
    Meta-label style: when buy_votes >= min, label = 1 if forward return > 0.
    """
    df = compute_all(ohlcv.copy(), indicator_params)
    votes = _vote_frame(df)
    df = df.join(votes)
    fwd = df["close"].shift(-horizon) / df["close"] - 1.0
    xs, ys = [], []
    for i in range(len(df) - horizon):
        row = df.iloc[i]
        if int(row["buy_votes"] or 0) < min_votes:
            continue
        xs.append(_feature_row(row))
        ys.append(1.0 if float(fwd.iloc[i]) > 0 else 0.0)
    if not xs:
        return np.zeros((0, 8)), np.zeros((0,))
    return np.vstack(xs), np.array(ys)
