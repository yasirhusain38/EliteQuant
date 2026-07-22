"""
Live opportunity scanner — ranks global symbols by confluence + confidence.
Research only: not financial advice, not guaranteed edge.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from common.config import load_defaults
from contracts.enums import Side
from contracts.features import TechnicalSnapshot
from indicators.core import compute_all
from ml_core.confluence import evaluate_confluence
from ml_core.gating import gate_signal
from ml_core.regime import simple_regime_from_features
from app.routers.market import fetch_ohlcv, normalize_symbol

router = APIRouter()

# India / US / China / Japan / Crypto (aligned with master indicator universe)
from ml_core.master_indicator import flat_universe

DEFAULT_UNIVERSE = flat_universe(["India", "US", "China", "Japan", "Crypto"])


def _to_snap(df: pd.DataFrame, symbol: str, tf: str) -> TechnicalSnapshot:
    row = df.iloc[-1]
    ts = df.index[-1]
    asof = ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else datetime.now(timezone.utc)
    if getattr(asof, "tzinfo", None) is None:
        asof = asof.replace(tzinfo=timezone.utc)

    def f(col: str):
        if col not in df.columns:
            return None
        v = row[col]
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return None
        return float(v)

    return TechnicalSnapshot(
        symbol=symbol,
        timeframe=tf,
        asof=asof,
        ema_20=f("ema_20"),
        ema_50=f("ema_50"),
        ema_200=f("ema_200"),
        rsi_14=f("rsi_14"),
        atr_14=f("atr_14"),
        atr_pct=f("atr_pct"),
        macd=f("macd"),
        macd_signal=f("macd_signal"),
        macd_hist=f("macd_hist"),
        bb_mid=f("bb_mid"),
        bb_upper=f("bb_upper"),
        bb_lower=f("bb_lower"),
        bb_pct_b=f("bb_pct_b"),
        adx_14=f("adx_14"),
        supertrend=f("supertrend"),
        supertrend_dir=int(row["supertrend_dir"])
        if "supertrend_dir" in df.columns and pd.notna(row["supertrend_dir"])
        else None,
        vwap=f("vwap"),
        obv=f("obv"),
        volume=f("volume"),
        volume_sma_20=f("volume_sma_20"),
        close=f("close"),
        stoch_k=f("stoch_k"),
        stoch_d=f("stoch_d"),
        tenkan=f("tenkan"),
        kijun=f("kijun"),
        senkou_a=f("senkou_a"),
        senkou_b=f("senkou_b"),
        cloud_color=int(row["cloud_color"])
        if "cloud_color" in df.columns and pd.notna(row["cloud_color"])
        else None,
    )


def analyze_symbol(symbol: str, defaults: dict[str, Any], sentiment: float = 0.1) -> dict[str, Any]:
    symbol = normalize_symbol(symbol)
    try:
        raw, source = fetch_ohlcv(symbol, period="2y", interval="1d")
        if len(raw) < 60:
            return {"symbol": symbol, "side": "HOLD", "error": "insufficient_history", "source": source}

        ind = defaults.get("indicators", {})
        htf = compute_all(raw, ind)
        # Daily-only multi-TF approximation for scan speed
        snap_h = _to_snap(htf, symbol, "1d")
        snap_i = _to_snap(htf, symbol, "1h")
        snap_l = _to_snap(htf, symbol, "15m")

        regime = simple_regime_from_features(snap_h)
        conf = evaluate_confluence(
            symbol,
            snap_l,
            snap_i,
            snap_h,
            defaults,
            sentiment_score=sentiment,
            regime=regime.value,
        )
        price = float(snap_h.close or htf["close"].iloc[-1])
        atr = snap_h.atr_14
        # Stub meta-label boosted by vote count
        votes = int(conf.detail.get("indicator_votes") or 0)
        p_win = float(np.clip(0.50 + 0.04 * votes + 0.05 * sentiment, 0.45, 0.85))

        stops = defaults.get("risk", {}).get("regime_stops", {}).get(regime.value, {})
        k_sl = float(stops.get("k_sl", 1.5))
        k_tp = float(stops.get("k_tp", 2.5))

        sig = gate_signal(
            conf,
            p_win=p_win,
            regime=regime,
            entry_ref=price,
            atr=atr,
            k_sl=k_sl,
            k_tp=k_tp,
            sentiment_score=sentiment,
            defaults=defaults,
        )

        score = 0.0
        if sig.side == Side.BUY:
            score = sig.confidence * 100 + votes * 2
        elif sig.side == Side.SELL:
            score = 40 + votes  # exit interest
        else:
            score = votes * 0.5

        return {
            "symbol": symbol,
            "side": sig.side.value,
            "confidence": round(sig.confidence, 4),
            "p_win": round(p_win, 4),
            "score": round(score, 2),
            "price": round(price, 4),
            "stop_loss": sig.stop_loss,
            "take_profit": sig.take_profit,
            "regime": regime.value,
            "votes": votes,
            "vote_names": conf.detail.get("indicator_vote_names") or [],
            "passes_gate": conf.passes_gate,
            "reasons": sig.reasons[:4],
            "source": source,
            "asof": datetime.now(timezone.utc).isoformat(),
        }
    except Exception as e:
        return {
            "symbol": symbol,
            "side": "HOLD",
            "confidence": 0.0,
            "score": 0.0,
            "error": str(e),
            "asof": datetime.now(timezone.utc).isoformat(),
        }


class ScanBody(BaseModel):
    symbols: list[str] | None = None
    sentiment: float = Field(default=0.1, ge=-1.0, le=1.0)
    max_workers: int = Field(default=6, ge=1, le=12)


@router.get("/scanner/live")
async def live_scan(
    symbols: str | None = Query(
        default=None,
        description="Comma-separated Yahoo symbols. Default = multi-region liquid set.",
    ),
    top: int = Query(15, ge=1, le=50),
):
    defaults = load_defaults()
    syms = (
        [normalize_symbol(s.strip()) for s in symbols.split(",") if s.strip()]
        if symbols
        else list(DEFAULT_UNIVERSE)
    )
    # de-dupe preserve order
    seen = set()
    ordered = []
    for s in syms:
        if s not in seen:
            seen.add(s)
            ordered.append(s)

    results: list[dict[str, Any]] = []
    with ThreadPoolExecutor(max_workers=min(8, max(2, len(ordered)))) as ex:
        futs = {ex.submit(analyze_symbol, s, defaults): s for s in ordered}
        for fut in as_completed(futs):
            results.append(fut.result())

    # Rank: BUY first by score, then SELL, then HOLD
    side_rank = {"BUY": 0, "SELL": 1, "HOLD": 2}
    results.sort(key=lambda r: (side_rank.get(r.get("side", "HOLD"), 9), -float(r.get("score") or 0)))

    buys = [r for r in results if r.get("side") == "BUY" and r.get("passes_gate")]
    sells = [r for r in results if r.get("side") == "SELL"]

    return {
        "asof": datetime.now(timezone.utc).isoformat(),
        "scanned": len(results),
        "top": results[:top],
        "best_buys": buys[:10],
        "exits": sells[:10],
        "universe": ordered,
        "disclaimer": (
            "RESEARCH SCAN ONLY — not financial advice, not a recommendation to buy/sell. "
            "High risk of loss. Signals use delayed research data (Yahoo) + rules/meta heuristics. "
            "No guaranteed profits. Always verify on TradingView and manage risk."
        ),
    }


@router.post("/scanner/run")
async def run_scan(body: ScanBody):
    defaults = load_defaults()
    syms = body.symbols or list(DEFAULT_UNIVERSE)
    results = []
    with ThreadPoolExecutor(max_workers=body.max_workers) as ex:
        futs = [ex.submit(analyze_symbol, s, defaults, body.sentiment) for s in syms]
        for fut in as_completed(futs):
            results.append(fut.result())
    side_rank = {"BUY": 0, "SELL": 1, "HOLD": 2}
    results.sort(key=lambda r: (side_rank.get(r.get("side", "HOLD"), 9), -float(r.get("score") or 0)))
    return {
        "asof": datetime.now(timezone.utc).isoformat(),
        "items": results,
        "best_buys": [r for r in results if r.get("side") == "BUY"][:10],
        "disclaimer": "Research only. Not financial advice.",
    }
