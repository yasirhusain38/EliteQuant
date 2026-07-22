"""
Generate sample EliteQuant v1.3 signals for 3 symbols (US + India research).
Uses yfinance if available; otherwise synthetic paths labeled as SIM.

  python scripts/sample_signals.py
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packages"))

from common.config import load_defaults
from contracts.enums import Side
from contracts.features import TechnicalSnapshot
from indicators.core import compute_all
from ml_core.confluence import evaluate_confluence
from ml_core.gating import gate_signal
from ml_core.regime import simple_regime_from_features
from ml_core.risk_engine import RiskReject, check_signal
from contracts.risk import KillSwitchState, PortfolioState

SYMBOLS = [
    ("AAPL", "US", 0.35),       # sentiment stub
    ("MSFT", "US", 0.25),
    ("RELIANCE.NS", "IN", 0.10),
]


def fetch_daily(symbol: str, period: str = "2y") -> tuple[pd.DataFrame, str]:
    try:
        import yfinance as yf

        df = yf.download(symbol, period=period, interval="1d", progress=False, auto_adjust=True)
        if df is None or len(df) < 80:
            raise RuntimeError("short data")
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [c[0].lower() for c in df.columns]
        else:
            df.columns = [str(c).lower() for c in df.columns]
        df = df.rename(columns={"adj close": "close"})
        need = ["open", "high", "low", "close", "volume"]
        for c in need:
            if c not in df.columns:
                raise RuntimeError(f"missing {c}")
        return df[need].dropna(), "yfinance"
    except Exception:
        rng = np.random.default_rng(abs(hash(symbol)) % (2**32))
        n = 400
        rets = rng.normal(0.0004, 0.015, n)
        close = 100 * np.exp(np.cumsum(rets))
        high = close * (1 + rng.uniform(0.002, 0.02, n))
        low = close * (1 - rng.uniform(0.002, 0.02, n))
        open_ = np.roll(close, 1)
        open_[0] = close[0]
        vol = rng.integers(1e6, 8e6, n).astype(float)
        idx = pd.date_range(end=datetime.now(timezone.utc), periods=n, freq="B")
        df = pd.DataFrame(
            {"open": open_, "high": high, "low": low, "close": close, "volume": vol},
            index=idx,
        )
        return df, "synthetic"


def to_snap(df: pd.DataFrame, symbol: str, tf: str) -> TechnicalSnapshot:
    row = df.iloc[-1]
    ts = df.index[-1]
    asof = ts.to_pydatetime() if hasattr(ts, "to_pydatetime") else datetime.now(timezone.utc)

    def f(col: str):
        v = row.get(col) if hasattr(row, "get") else row[col]
        if v is None or (isinstance(v, float) and np.isnan(v)):
            return None
        return float(v)

    return TechnicalSnapshot(
        symbol=symbol,
        timeframe=tf,
        asof=asof if getattr(asof, "tzinfo", None) else asof.replace(tzinfo=timezone.utc),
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
        supertrend_dir=int(row["supertrend_dir"]) if pd.notna(row.get("supertrend_dir", np.nan)) else None,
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
        cloud_color=int(row["cloud_color"]) if pd.notna(row.get("cloud_color", np.nan)) else None,
    )


def resample_ohlcv(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    return (
        df.resample(rule)
        .agg({"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
        .dropna()
    )


def signal_for(symbol: str, market: str, sentiment: float, defaults: dict) -> dict:
    raw, source = fetch_daily(symbol)
    ind = defaults.get("indicators", {})
    # Daily as HTF; invent ITF/LTF by finer synthetic resampling of daily for demo
    htf = compute_all(raw, ind)
    # For daily-only data, use same panel for LTF/ITF demo (production uses true multi-TF)
    itf = htf
    ltf = htf
    snap_h = to_snap(htf, symbol, "1d")
    snap_i = to_snap(itf, symbol, "1h")
    snap_l = to_snap(ltf, symbol, "15m")
    # relabel timeframes
    snap_i.timeframe = "1h"
    snap_l.timeframe = "15m"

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
    price = snap_h.close or float(htf["close"].iloc[-1])
    atr = snap_h.atr_14
    p_win = 0.58 + 0.1 * max(0.0, sentiment)  # stub meta-label
    p_win = float(np.clip(p_win, 0.45, 0.80))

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

    risk_out = None
    port = PortfolioState(equity=100_000.0, cash=100_000.0)
    if sig.side != Side.HOLD:
        try:
            order = check_signal(
                sig, port, KillSwitchState(), price=price, defaults=defaults, atr=atr, sector=market
            )
            risk_out = {
                "status": "approved",
                "qty": order.qty,
                "stop_loss": order.stop_loss,
                "take_profit": order.take_profit,
                "risk_notes": order.risk_notes,
                "checksum_ok": order.verify(),
            }
        except RiskReject as e:
            risk_out = {"status": "rejected", "reason": e.reason}

    return {
        "symbol": symbol,
        "market": market,
        "data_source": source,
        "asof": conf.asof.isoformat(),
        "price": round(price, 4),
        "side": sig.side.value,
        "confidence_pct": round(sig.confidence * 100, 2),
        "p_win": round(p_win, 4),
        "size_fraction": round(sig.size_fraction, 4),
        "stop_loss": sig.stop_loss,
        "take_profit": sig.take_profit,
        "regime": regime.value,
        "sentiment": sentiment,
        "indicator_votes": conf.detail.get("indicator_votes"),
        "vote_names": conf.detail.get("indicator_vote_names"),
        "passes_gate": conf.passes_gate,
        "reasons": sig.reasons,
        "risk": risk_out,
        "disclaimer": "SIMULATION / RESEARCH ONLY. Not financial advice. High risk of loss.",
    }


def main():
    defaults = load_defaults()
    print("=" * 72)
    print("EliteQuant AI v1.3 — Sample Signals (US + India research)")
    print("NOT FINANCIAL ADVICE — FOR ARCHITECTURE DEMO ONLY")
    print("=" * 72)
    rows = []
    for sym, mkt, sent in SYMBOLS:
        out = signal_for(sym, mkt, sent, defaults)
        rows.append(out)
        print(f"\n### {sym} ({mkt})  source={out['data_source']}")
        print(f"  Side: {out['side']} | Conf: {out['confidence_pct']}% | p_win: {out['p_win']}")
        print(f"  Price: {out['price']} | Regime: {out['regime']} | Sentiment: {out['sentiment']}")
        print(f"  Votes: {out['indicator_votes']} {out['vote_names']}")
        print(f"  SL/TP: {out['stop_loss']} / {out['take_profit']}")
        print(f"  Risk:  {out['risk']}")
        print(f"  Reasons: {out['reasons'][:4]}")

    # Metrics table template (no real walk-forward yet)
    print("\n" + "=" * 72)
    print("BACKTEST RESULTS FORMAT (template — fill after PR-11 walk-forward)")
    print("=" * 72)
    print(
        f"{'Metric':<28} {'OOS':>10} {'Train':>10} {'Baseline SPY':>14} {'Gate':>8}"
    )
    print("-" * 72)
    for metric, oos, tr, base, gate in [
        ("Sharpe", "TBD", "TBD", "TBD", "beat both"),
        ("Profit Factor", "TBD", "TBD", "—", ">1.2"),
        ("Max Drawdown", "TBD", "TBD", "TBD", "<25%"),
        ("Ann. Return", "TBD", "TBD", "TBD", "report"),
        ("# Trades", "TBD", "TBD", "—", "≥200"),
        ("Win Rate", "TBD", "TBD", "—", "report"),
    ]:
        print(f"{metric:<28} {oos:>10} {tr:>10} {base:>14} {gate:>8}")

    out_path = ROOT / "artifacts" / "sample_signals.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(rows, indent=2, default=str), encoding="utf-8")
    print(f"\nWrote {out_path}")


if __name__ == "__main__":
    main()
