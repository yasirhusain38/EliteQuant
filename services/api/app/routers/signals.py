"""Signal generation demo endpoints (rules confluence + stub meta-label p_win)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from common.config import load_defaults
from contracts.enums import Side
from contracts.features import TechnicalSnapshot
from indicators.core import compute_all
from ml_core.confluence import evaluate_confluence
from ml_core.gating import gate_signal
from ml_core.regime import simple_regime_from_features
from ml_core.risk_engine import RiskReject, check_signal
from app import state

router = APIRouter()


class DemoBarRequest(BaseModel):
    """Generate a demo signal from synthetic or provided OHLCV."""

    symbol: str = "AAPL"
    bars: list[dict[str, Any]] | None = None
    p_win: float | None = Field(
        default=None,
        description="Optional meta-labeler P(win|signal); demo defaults to 0.62",
    )
    sentiment_score: float = Field(
        default=0.1,
        ge=-1.0,
        le=1.0,
        description="Fused news/social sentiment in [-1,1]",
    )
    apply_risk: bool = True


def _synthetic_bars(n: int = 300, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rets = rng.normal(0.0003, 0.01, n)
    close = 100 * np.exp(np.cumsum(rets))
    high = close * (1 + rng.uniform(0.001, 0.01, n))
    low = close * (1 - rng.uniform(0.001, 0.01, n))
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    volume = rng.integers(1_000_000, 5_000_000, n).astype(float)
    idx = pd.date_range(end=datetime.now(timezone.utc), periods=n, freq="15min")
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume},
        index=idx,
    )


def _f(row, col: str):
    if col not in row.index or pd.isna(row[col]):
        return None
    return float(row[col])


def _snapshot(df: pd.DataFrame, timeframe: str) -> TechnicalSnapshot:
    row = df.iloc[-1]
    return TechnicalSnapshot(
        symbol="",
        timeframe=timeframe,
        asof=df.index[-1].to_pydatetime()
        if hasattr(df.index[-1], "to_pydatetime")
        else datetime.now(timezone.utc),
        ema_20=_f(row, "ema_20"),
        ema_50=_f(row, "ema_50"),
        ema_200=_f(row, "ema_200"),
        rsi_14=_f(row, "rsi_14"),
        atr_14=_f(row, "atr_14"),
        atr_pct=_f(row, "atr_pct"),
        macd=_f(row, "macd"),
        macd_signal=_f(row, "macd_signal"),
        macd_hist=_f(row, "macd_hist"),
        bb_mid=_f(row, "bb_mid"),
        bb_upper=_f(row, "bb_upper"),
        bb_lower=_f(row, "bb_lower"),
        bb_pct_b=_f(row, "bb_pct_b"),
        adx_14=_f(row, "adx_14"),
        supertrend=_f(row, "supertrend"),
        supertrend_dir=int(row["supertrend_dir"]) if pd.notna(row.get("supertrend_dir", np.nan)) else None,
        vwap=_f(row, "vwap"),
        obv=_f(row, "obv"),
        volume=_f(row, "volume"),
        volume_sma_20=_f(row, "volume_sma_20"),
        close=float(row["close"]),
        stoch_k=_f(row, "stoch_k"),
        stoch_d=_f(row, "stoch_d"),
        tenkan=_f(row, "tenkan"),
        kijun=_f(row, "kijun"),
        senkou_a=_f(row, "senkou_a"),
        senkou_b=_f(row, "senkou_b"),
        cloud_color=int(row["cloud_color"]) if "cloud_color" in row.index and pd.notna(row["cloud_color"]) else None,
    )


def _resample_ohlcv(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    ohlc = df.resample(rule).agg(
        {
            "open": "first",
            "high": "max",
            "low": "min",
            "close": "last",
            "volume": "sum",
        }
    ).dropna()
    return ohlc


@router.get("/signals")
async def list_signals(limit: int = Query(50, ge=1, le=200)):
    return {"items": [s.model_dump(mode="json") for s in state.list_signals(limit)]}


@router.get("/signals/{signal_id}")
async def get_signal(signal_id: UUID):
    sig = state.get_signal(signal_id)
    if not sig:
        raise HTTPException(404, "signal not found")
    return sig.model_dump(mode="json")


@router.post("/signals/demo")
async def demo_signal(body: DemoBarRequest):
    """
    Run confluence + gating (+ optional risk) on synthetic multi-TF data.
    Production path will use feature service completed bars only.
    """
    defaults = load_defaults()
    ind = defaults.get("indicators", {})

    if body.bars:
        df = pd.DataFrame(body.bars)
        if "ts" in df.columns:
            df["ts"] = pd.to_datetime(df["ts"], utc=True)
            df = df.set_index("ts")
        else:
            df.index = pd.date_range(end=datetime.now(timezone.utc), periods=len(df), freq="15min")
    else:
        df = _synthetic_bars()

    ltf_raw = df.copy()
    itf_raw = _resample_ohlcv(df, "1h")
    htf_raw = _resample_ohlcv(df, "1D")

    # Need enough bars for EMA200 on HTF — if short, pad by using LTF indicators only on each
    def safe_compute(raw: pd.DataFrame) -> pd.DataFrame:
        if len(raw) < 50:
            # fall back: expand with synthetic if needed for demo
            extra = _synthetic_bars(300)
            raw = pd.concat([extra, raw]).iloc[-max(len(raw), 250) :]
        return compute_all(raw, ind)

    ltf = safe_compute(ltf_raw)
    itf = safe_compute(itf_raw if len(itf_raw) >= 30 else ltf_raw)
    htf = safe_compute(htf_raw if len(htf_raw) >= 30 else ltf_raw)

    snap_ltf = _snapshot(ltf, "15m")
    snap_itf = _snapshot(itf, "1h")
    snap_htf = _snapshot(htf, "1d")
    for s in (snap_ltf, snap_itf, snap_htf):
        s.symbol = body.symbol

    regime = simple_regime_from_features(snap_htf)
    conf = evaluate_confluence(
        body.symbol,
        snap_ltf,
        snap_itf,
        snap_htf,
        defaults,
        sentiment_score=body.sentiment_score,
        regime=regime.value,
    )
    p_win = body.p_win if body.p_win is not None else 0.62
    atr = snap_ltf.atr_14
    price = snap_ltf.close or float(ltf["close"].iloc[-1])

    k_sl, k_tp = 1.5, 2.5
    stops = defaults.get("risk", {}).get("regime_stops", {}).get(regime.value, {})
    k_sl = float(stops.get("k_sl", k_sl))
    k_tp = float(stops.get("k_tp", k_tp))

    sig = gate_signal(
        conf,
        p_win=p_win,
        regime=regime,
        entry_ref=price,
        atr=atr,
        k_sl=k_sl,
        k_tp=k_tp,
        sentiment_score=body.sentiment_score,
        defaults=defaults,
        rl_mode=defaults.get("ml", {}).get("rl_mode", "shadow"),
    )
    state.add_signal(sig)

    risk_result: dict[str, Any] | None = None
    fill_result: dict[str, Any] | None = None
    if body.apply_risk and sig.side != Side.HOLD:
        try:
            order = check_signal(
                sig,
                state.get_portfolio(),
                state.get_kill(),
                price=price,
                defaults=defaults,
                atr=atr,
            )
            state.record_order(order)
            risk_result = {"status": "approved", "order": order.model_dump(mode="json")}
            # Auto paper-fill approved orders so the website portfolio is interactive
            try:
                fill_result = state.apply_paper_fill(order, float(price))
            except ValueError as ve:
                fill_result = {"status": "fill_failed", "reason": str(ve)}
        except RiskReject as e:
            state.record_reject(e.reason, body.symbol)
            risk_result = {"status": "rejected", "reason": e.reason}

    return {
        "signal": sig.model_dump(mode="json"),
        "confluence": conf.model_dump(mode="json"),
        "regime": regime.value,
        "price": price,
        "risk": risk_result,
        "fill": fill_result,
        "portfolio": state.get_portfolio().model_dump(mode="json"),
        "votes": conf.detail.get("indicator_votes"),
        "vote_names": conf.detail.get("indicator_vote_names"),
        "sentiment_score": body.sentiment_score,
        "disclaimer": "Demo only. Not financial advice.",
    }
