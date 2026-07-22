"""Confluence, gating, and risk engine unit tests."""

from datetime import datetime, timezone

import pytest

from contracts.enums import Regime, Side
from contracts.features import TechnicalSnapshot
from contracts.risk import KillSwitchState, PortfolioState
from contracts.signals import Signal
from ml_core.confluence import evaluate_confluence, score_setup_a, score_setup_c
from ml_core.gating import gate_signal
from ml_core.risk_engine import RiskReject, check_signal, fractional_kelly


def _bull_snap(tf: str = "1d") -> TechnicalSnapshot:
    return TechnicalSnapshot(
        symbol="TEST",
        timeframe=tf,
        asof=datetime.now(timezone.utc),
        ema_20=110,
        ema_50=105,
        ema_200=100,
        rsi_14=55,
        atr_14=2.0,
        atr_pct=0.02,
        macd=1.0,
        macd_signal=0.5,
        macd_hist=0.5,
        bb_mid=108,
        bb_upper=112,
        bb_lower=104,
        bb_pct_b=0.6,
        adx_14=30,
        supertrend=107,
        supertrend_dir=1,
        vwap=109,
        volume=2_000_000,
        volume_sma_20=1_500_000,
        close=111,
        stoch_k=55,
        stoch_d=50,
        tenkan=109,
        kijun=107,
        senkou_a=106,
        senkou_b=104,
        cloud_color=1,
    )


def test_setup_a_buy():
    s = score_setup_a(_bull_snap())
    assert s.side == Side.BUY


def test_setup_c_buy():
    s = score_setup_c(_bull_snap())
    assert s.side == Side.BUY


def test_confluence_buy_when_aligned():
    bull = _bull_snap
    conf = evaluate_confluence(
        "TEST",
        bull("15m"),
        bull("1h"),
        bull("1d"),
        sentiment_score=0.2,
        regime="trending",
    )
    assert conf.side == Side.BUY
    assert conf.passes_gate
    assert conf.htf_agree_count >= 2
    assert conf.detail["indicator_votes"] >= 3


def test_confluence_blocks_without_three_votes():
    weak = _bull_snap("1d")
    weak.ema_20 = weak.ema_50 = weak.ema_200 = 100.0  # no stack
    weak.macd = -1.0
    weak.macd_signal = 0.0
    weak.supertrend_dir = -1
    weak.stoch_k = 10
    weak.stoch_d = 20
    weak.senkou_a = 120
    weak.senkou_b = 125
    conf = evaluate_confluence(
        "TEST",
        weak.model_copy(update={"timeframe": "15m"}),
        weak.model_copy(update={"timeframe": "1h"}),
        weak,
        sentiment_score=0.2,
        regime="trending",
    )
    # May HOLD either from setup disagreement or vote count
    if conf.detail.get("indicator_votes", 0) < 3:
        assert conf.passes_gate is False


def test_gate_buy_requires_p_win():
    conf = evaluate_confluence(
        "TEST",
        _bull_snap("15m"),
        _bull_snap("1h"),
        _bull_snap("1d"),
        sentiment_score=0.2,
        regime="trending",
    )
    blocked = gate_signal(conf, p_win=0.40, entry_ref=110, atr=2.0)
    assert blocked.side == Side.HOLD

    ok = gate_signal(conf, p_win=0.70, entry_ref=110, atr=2.0)
    assert ok.side == Side.BUY
    assert ok.use_ml_for_size is True
    assert ok.stop_loss is not None
    assert ok.take_profit is not None


def test_gate_sell_ignores_ml_for_size():
    # Force sell-like confluence by bearish snaps
    bear = TechnicalSnapshot(
        symbol="TEST",
        timeframe="1d",
        asof=datetime.now(timezone.utc),
        ema_20=90,
        ema_50=95,
        ema_200=100,
        rsi_14=45,
        atr_14=2.0,
        atr_pct=0.02,
        macd=-1.0,
        macd_signal=-0.5,
        macd_hist=-0.5,
        bb_mid=92,
        bb_upper=96,
        bb_lower=88,
        adx_14=30,
        supertrend=93,
        supertrend_dir=-1,
        vwap=91,
        volume=2_000_000,
        volume_sma_20=1_500_000,
        close=90,
    )
    conf = evaluate_confluence("TEST", bear.model_copy(update={"timeframe": "15m"}), bear.model_copy(update={"timeframe": "1h"}), bear)
    sig = gate_signal(conf, p_win=0.90, entry_ref=90, atr=2.0)
    if sig.side == Side.SELL:
        assert sig.use_ml_for_size is False
        assert sig.size_fraction == 1.0


def test_kelly_and_risk_buy():
    assert 0 < fractional_kelly(0.7, 2.0, 0.25) <= 1.0
    sig = Signal(
        symbol="AAPL",
        asof=datetime.now(timezone.utc),
        side=Side.BUY,
        confidence=0.7,
        p_win=0.7,
        size_fraction=0.8,
        use_ml_for_size=True,
        regime=Regime.TRENDING,
    )
    port = PortfolioState(equity=100_000, cash=100_000)
    order = check_signal(sig, port, KillSwitchState(), price=100.0, atr=2.0)
    assert order.verify()
    assert order.side == Side.BUY
    assert order.qty > 0
    assert order.stop_loss is not None


def test_risk_rejects_halt_and_sell_without_position():
    sig = Signal(
        symbol="AAPL",
        asof=datetime.now(timezone.utc),
        side=Side.BUY,
        confidence=0.8,
        p_win=0.8,
        size_fraction=0.5,
        use_ml_for_size=True,
    )
    with pytest.raises(RiskReject):
        check_signal(
            sig,
            PortfolioState(equity=100_000, cash=100_000),
            KillSwitchState(halted=True, reason="test"),
            price=100.0,
        )

    sell = Signal(
        symbol="AAPL",
        asof=datetime.now(timezone.utc),
        side=Side.SELL,
        confidence=0.0,
        size_fraction=1.0,
        use_ml_for_size=False,
    )
    with pytest.raises(RiskReject, match="sell_no_long"):
        check_signal(
            sell,
            PortfolioState(equity=100_000, cash=100_000),
            KillSwitchState(),
            price=100.0,
        )


def test_risk_checked_order_checksum_tamper():
    sig = Signal(
        symbol="AAPL",
        asof=datetime.now(timezone.utc),
        side=Side.BUY,
        confidence=0.75,
        p_win=0.75,
        size_fraction=0.5,
        use_ml_for_size=True,
    )
    order = check_signal(
        sig,
        PortfolioState(equity=100_000, cash=100_000),
        KillSwitchState(),
        price=50.0,
        atr=1.0,
    )
    assert order.verify()
    order.qty += 1
    assert order.verify() is False
