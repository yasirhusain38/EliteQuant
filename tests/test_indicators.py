"""Indicator sanity + determinism tests."""

import numpy as np
import pandas as pd

from indicators.core import atr, bollinger, compute_all, ema, macd, rsi


def _sample_df(n: int = 300, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    close = 100 + np.cumsum(rng.normal(0, 1, n))
    high = close + rng.uniform(0.1, 1.0, n)
    low = close - rng.uniform(0.1, 1.0, n)
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    volume = rng.integers(1e5, 1e6, n).astype(float)
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume}
    )


def test_ema_rsi_finite():
    df = _sample_df()
    e = ema(df["close"], 20)
    r = rsi(df["close"], 14)
    assert e.dropna().shape[0] > 0
    assert r.dropna().between(0, 100).all()


def test_macd_bb_defaults():
    df = _sample_df()
    line, sig, hist = macd(df["close"], 12, 26, 9)
    mid, up, lo, pct_b = bollinger(df["close"], 20, 2.0)
    assert line.dropna().shape[0] > 0
    assert (up.dropna() >= mid.dropna()).all()
    assert (lo.dropna() <= mid.dropna()).all()


def test_compute_all_columns():
    df = _sample_df()
    out = compute_all(df)
    for col in (
        "ema_20",
        "ema_50",
        "ema_200",
        "rsi_14",
        "atr_14",
        "macd",
        "bb_mid",
        "adx_14",
        "supertrend",
        "vwap",
        "obv",
    ):
        assert col in out.columns


def test_atr_positive():
    df = _sample_df()
    a = atr(df["high"], df["low"], df["close"], 14).dropna()
    assert (a > 0).all()
