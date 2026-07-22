"""
Deterministic multi-timeframe confluence (Setup A/B/C).
Rules match DESIGN.md v1.2 normative tables.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from contracts.enums import Side, SetupId
from contracts.features import TechnicalSnapshot
from contracts.signals import ConfluenceResult, SetupScore


def _cfg(defaults: dict[str, Any] | None) -> dict[str, Any]:
    conf = (defaults or {}).get("confluence", {})
    ind = (defaults or {}).get("indicators", {})
    return {
        "rsi_buy_low": conf.get("setup_a", {}).get("rsi_buy_low", 40),
        "rsi_buy_high": conf.get("setup_a", {}).get("rsi_buy_high", 65),
        "rsi_sell_low": conf.get("setup_a", {}).get("rsi_sell_low", 35),
        "rsi_sell_high": conf.get("setup_a", {}).get("rsi_sell_high", 60),
        "atr_pct_min": conf.get("setup_a", {}).get("atr_pct_min", 0.005),
        "atr_pct_max": conf.get("setup_a", {}).get("atr_pct_max", 0.08),
        "volume_mult": conf.get("setup_b", {}).get("volume_mult", 1.0),
        "adx_min": conf.get("setup_c", {}).get("adx_min", 20),
        "stoch_os": conf.get("setup_d", {}).get("stoch_os", 20),
        "stoch_ob": conf.get("setup_d", {}).get("stoch_ob", 80),
        "ichi_adx_min": conf.get("setup_e", {}).get("adx_min", 20),
        "w_ltf": conf.get("w_ltf", 0.25),
        "w_itf": conf.get("w_itf", 0.35),
        "w_htf": conf.get("w_htf", 0.40),
        "min_htf": conf.get("min_setups_agree_htf", 2),
        "min_itf": conf.get("min_setups_agree_itf", 2),
        "min_indicator_votes": conf.get("min_indicator_votes", 3),
        "require_sentiment_align": conf.get("require_sentiment_align", True),
        "require_regime_align": conf.get("require_regime_align", True),
        "sentiment_buy_min": conf.get("sentiment_buy_min", -0.15),
        "sentiment_sell_max": conf.get("sentiment_sell_max", 0.15),
        "ema_fast": ind.get("ema_fast", 20),
    }


def score_setup_a(snap: TechnicalSnapshot, cfg: dict[str, Any] | None = None) -> SetupScore:
    """EMA(20/50/200) + RSI(14) + ATR% band — trend + momentum + volatility."""
    c = _cfg({"confluence": {"setup_a": (cfg or {})}, "indicators": {}}) if cfg else _cfg(None)
    if cfg:
        c.update(cfg)
    reasons: list[str] = []
    side = Side.HOLD
    score = 0.0

    if snap.close is None or snap.ema_20 is None or snap.ema_50 is None or snap.ema_200 is None:
        return SetupScore(
            setup_id=SetupId.A, timeframe=snap.timeframe, side=Side.HOLD, score=0.0, reasons=["insufficient data"]
        )

    bull_stack = snap.ema_20 > snap.ema_50 > snap.ema_200
    bear_stack = snap.ema_20 < snap.ema_50 < snap.ema_200
    price_above = snap.close > snap.ema_20
    price_below = snap.close < snap.ema_20
    rsi_ok_buy = snap.rsi_14 is not None and c["rsi_buy_low"] <= snap.rsi_14 <= c["rsi_buy_high"]
    rsi_ok_sell = snap.rsi_14 is not None and c["rsi_sell_low"] <= snap.rsi_14 <= c["rsi_sell_high"]
    atr_ok = (
        snap.atr_pct is not None
        and c["atr_pct_min"] <= snap.atr_pct <= c["atr_pct_max"]
    )

    if bull_stack and price_above and rsi_ok_buy and atr_ok:
        side = Side.BUY
        score = 1.0
        reasons.append("EMA bull stack + price>EMA20 + RSI band + ATR ok")
    elif bear_stack and price_below and rsi_ok_sell and atr_ok:
        # Long-only: bear stack signals exit bias, not short open
        side = Side.SELL
        score = -1.0
        reasons.append("EMA bear stack + price<EMA20 + RSI band (exit bias)")
    else:
        reasons.append("Setup A no clear side")

    return SetupScore(
        setup_id=SetupId.A,
        timeframe=snap.timeframe,
        side=side,
        score=score,
        reasons=reasons,
    )


def score_setup_b(snap: TechnicalSnapshot, cfg: dict[str, Any] | None = None) -> SetupScore:
    """VWAP + SuperTrend + Volume/OBV — institutional / intraday confirmation."""
    c = _cfg(None)
    if cfg:
        c.update(cfg)
    reasons: list[str] = []
    side = Side.HOLD
    score = 0.0

    if snap.close is None or snap.supertrend_dir is None or snap.vwap is None:
        return SetupScore(
            setup_id=SetupId.B, timeframe=snap.timeframe, side=Side.HOLD, score=0.0, reasons=["insufficient data"]
        )

    vol_ok = True
    if snap.volume is not None and snap.volume_sma_20 is not None and snap.volume_sma_20 > 0:
        vol_ok = snap.volume >= c["volume_mult"] * snap.volume_sma_20

    bull = snap.supertrend_dir > 0 and snap.close >= snap.vwap and vol_ok
    bear = snap.supertrend_dir < 0 and snap.close <= snap.vwap

    if bull:
        side = Side.BUY
        score = 1.0
        reasons.append("SuperTrend bull + close>=VWAP + volume ok")
    elif bear:
        side = Side.SELL
        score = -1.0
        reasons.append("SuperTrend bear + close<=VWAP (exit bias)")
    else:
        reasons.append("Setup B no clear side")

    return SetupScore(
        setup_id=SetupId.B,
        timeframe=snap.timeframe,
        side=side,
        score=score,
        reasons=reasons,
    )


def score_setup_c(snap: TechnicalSnapshot, cfg: dict[str, Any] | None = None) -> SetupScore:
    """MACD(12,26,9) + BB(20,2) + ADX(14) — momentum + mean-reversion context + trend strength."""
    c = _cfg(None)
    if cfg:
        c.update(cfg)
    reasons: list[str] = []
    side = Side.HOLD
    score = 0.0

    if (
        snap.macd is None
        or snap.macd_signal is None
        or snap.bb_mid is None
        or snap.adx_14 is None
        or snap.close is None
    ):
        return SetupScore(
            setup_id=SetupId.C, timeframe=snap.timeframe, side=Side.HOLD, score=0.0, reasons=["insufficient data"]
        )

    adx_ok = snap.adx_14 >= c["adx_min"]
    macd_bull = snap.macd > snap.macd_signal and (snap.macd_hist is None or snap.macd_hist > 0)
    macd_bear = snap.macd < snap.macd_signal and (snap.macd_hist is None or snap.macd_hist < 0)
    # Prefer long when price reclaims mid-band with rising MACD in trending ADX
    price_above_mid = snap.close >= snap.bb_mid
    price_below_mid = snap.close < snap.bb_mid

    if adx_ok and macd_bull and price_above_mid:
        side = Side.BUY
        score = 1.0
        reasons.append("ADX ok + MACD bull + close>=BB mid")
    elif adx_ok and macd_bear and price_below_mid:
        side = Side.SELL
        score = -1.0
        reasons.append("ADX ok + MACD bear + close<BB mid (exit bias)")
    else:
        if not adx_ok:
            reasons.append(f"ADX {snap.adx_14:.1f} < {c['adx_min']} (ranging filter)")
        else:
            reasons.append("Setup C no clear side")

    return SetupScore(
        setup_id=SetupId.C,
        timeframe=snap.timeframe,
        side=side,
        score=score,
        reasons=reasons,
    )


def score_setup_d(snap: TechnicalSnapshot, cfg: dict[str, Any] | None = None) -> SetupScore:
    """
    Stochastic + Bollinger — mean-reversion at extremes, breakout when %K crosses %D
    with price outside mid-band momentum.
    """
    c = _cfg(None)
    if cfg:
        c.update(cfg)
    reasons: list[str] = []
    if snap.stoch_k is None or snap.stoch_d is None or snap.bb_pct_b is None or snap.close is None:
        return SetupScore(
            setup_id=SetupId.D, timeframe=snap.timeframe, side=Side.HOLD, score=0.0, reasons=["insufficient data"]
        )

    # Mean-reversion long: oversold stochastic + near lower band
    mr_buy = snap.stoch_k < c["stoch_os"] and snap.stoch_k > snap.stoch_d and (snap.bb_pct_b or 0) < 0.25
    # Breakout long: stoch cross up from mid with %B rising through mid
    bo_buy = (
        snap.stoch_k > snap.stoch_d
        and 40 <= snap.stoch_k <= 70
        and (snap.bb_pct_b or 0) >= 0.5
        and (snap.macd_hist is None or snap.macd_hist >= 0)
    )
    mr_sell = snap.stoch_k > c["stoch_ob"] and snap.stoch_k < snap.stoch_d and (snap.bb_pct_b or 1) > 0.75
    bo_sell = snap.stoch_k < snap.stoch_d and snap.stoch_k <= 50 and (snap.bb_pct_b or 1) < 0.5

    if mr_buy or bo_buy:
        return SetupScore(
            setup_id=SetupId.D,
            timeframe=snap.timeframe,
            side=Side.BUY,
            score=1.0,
            reasons=["Stoch+BB mean-rev buy" if mr_buy else "Stoch+BB breakout buy"],
        )
    if mr_sell or bo_sell:
        return SetupScore(
            setup_id=SetupId.D,
            timeframe=snap.timeframe,
            side=Side.SELL,
            score=-1.0,
            reasons=["Stoch+BB exit/mean-rev sell"],
        )
    reasons.append("Setup D no clear side")
    return SetupScore(setup_id=SetupId.D, timeframe=snap.timeframe, side=Side.HOLD, score=0.0, reasons=reasons)


def score_setup_e(snap: TechnicalSnapshot, cfg: dict[str, Any] | None = None) -> SetupScore:
    """Ichimoku cloud + ADX — trend strength filter."""
    c = _cfg(None)
    if cfg:
        c.update(cfg)
    if (
        snap.tenkan is None
        or snap.kijun is None
        or snap.senkou_a is None
        or snap.senkou_b is None
        or snap.close is None
        or snap.adx_14 is None
    ):
        return SetupScore(
            setup_id=SetupId.E, timeframe=snap.timeframe, side=Side.HOLD, score=0.0, reasons=["insufficient data"]
        )

    cloud_top = max(snap.senkou_a, snap.senkou_b)
    cloud_bot = min(snap.senkou_a, snap.senkou_b)
    adx_ok = snap.adx_14 >= c["ichi_adx_min"]
    bull = (
        adx_ok
        and snap.close > cloud_top
        and snap.tenkan >= snap.kijun
        and (snap.cloud_color is None or snap.cloud_color >= 0)
    )
    bear = (
        adx_ok
        and snap.close < cloud_bot
        and snap.tenkan <= snap.kijun
        and (snap.cloud_color is None or snap.cloud_color <= 0)
    )
    if bull:
        return SetupScore(
            setup_id=SetupId.E,
            timeframe=snap.timeframe,
            side=Side.BUY,
            score=1.0,
            reasons=["Price above cloud + Tenkan>=Kijun + ADX ok"],
        )
    if bear:
        return SetupScore(
            setup_id=SetupId.E,
            timeframe=snap.timeframe,
            side=Side.SELL,
            score=-1.0,
            reasons=["Price below cloud + Tenkan<=Kijun + ADX ok (exit)"],
        )
    return SetupScore(
        setup_id=SetupId.E,
        timeframe=snap.timeframe,
        side=Side.HOLD,
        score=0.0,
        reasons=["Ichimoku/ADX no clear side"],
    )


def count_indicator_votes(snap: TechnicalSnapshot, side: Side) -> tuple[int, list[str]]:
    """
    Count independent indicator-level votes on HTF snapshot.
    Probability motivation: under weak dependence, P(false BUY) ≈ ∏ P(I_i false),
    so requiring k≥3 independent confirmations reduces type-I error vs single oscillator.
    """
    if side == Side.HOLD:
        return 0, []
    votes: list[str] = []
    if side == Side.BUY:
        if snap.ema_20 and snap.ema_50 and snap.ema_200 and snap.ema_20 > snap.ema_50 > snap.ema_200:
            votes.append("EMA_stack")
        if snap.rsi_14 is not None and 40 <= snap.rsi_14 <= 65:
            votes.append("RSI")
        if snap.macd is not None and snap.macd_signal is not None and snap.macd > snap.macd_signal:
            votes.append("MACD")
        if snap.supertrend_dir is not None and snap.supertrend_dir > 0:
            votes.append("SuperTrend")
        if snap.adx_14 is not None and snap.adx_14 >= 20:
            votes.append("ADX")
        if snap.stoch_k is not None and snap.stoch_d is not None and snap.stoch_k > snap.stoch_d:
            votes.append("Stochastic")
        if (
            snap.close is not None
            and snap.senkou_a is not None
            and snap.senkou_b is not None
            and snap.close > max(snap.senkou_a, snap.senkou_b)
        ):
            votes.append("Ichimoku")
        if snap.vwap is not None and snap.close is not None and snap.close >= snap.vwap:
            votes.append("VWAP")
    else:  # SELL / exit
        if snap.ema_20 and snap.ema_50 and snap.ema_200 and snap.ema_20 < snap.ema_50 < snap.ema_200:
            votes.append("EMA_stack")
        if snap.rsi_14 is not None and 35 <= snap.rsi_14 <= 60:
            votes.append("RSI")
        if snap.macd is not None and snap.macd_signal is not None and snap.macd < snap.macd_signal:
            votes.append("MACD")
        if snap.supertrend_dir is not None and snap.supertrend_dir < 0:
            votes.append("SuperTrend")
        if snap.adx_14 is not None and snap.adx_14 >= 20:
            votes.append("ADX")
        if snap.stoch_k is not None and snap.stoch_d is not None and snap.stoch_k < snap.stoch_d:
            votes.append("Stochastic")
        if (
            snap.close is not None
            and snap.senkou_a is not None
            and snap.senkou_b is not None
            and snap.close < min(snap.senkou_a, snap.senkou_b)
        ):
            votes.append("Ichimoku")
        if snap.vwap is not None and snap.close is not None and snap.close <= snap.vwap:
            votes.append("VWAP")
    return len(votes), votes


def _side_from_scores(scores: list[SetupScore]) -> Side:
    buys = sum(1 for s in scores if s.side == Side.BUY)
    sells = sum(1 for s in scores if s.side == Side.SELL)
    if buys > sells and buys > 0:
        return Side.BUY
    if sells > buys and sells > 0:
        return Side.SELL
    return Side.HOLD


def evaluate_confluence(
    symbol: str,
    ltf: TechnicalSnapshot,
    itf: TechnicalSnapshot,
    htf: TechnicalSnapshot,
    defaults: dict[str, Any] | None = None,
    asof: datetime | None = None,
    sentiment_score: float = 0.0,
    regime: str | None = None,
) -> ConfluenceResult:
    """
    Score setups A–E multi-TF; require HTF/ITF setup agreement AND
    ≥ min_indicator_votes independent HTF indicator votes + sentiment + regime alignment.
    """
    from contracts.enums import Regime
    from ml_core.regime import simple_regime_from_features

    cfg = _cfg(defaults)
    all_scores: list[SetupScore] = []
    for snap in (ltf, itf, htf):
        all_scores.extend(
            [
                score_setup_a(snap, cfg),
                score_setup_b(snap, cfg),
                score_setup_c(snap, cfg),
                score_setup_d(snap, cfg),
                score_setup_e(snap, cfg),
            ]
        )

    def tf_scores(tf: str) -> list[SetupScore]:
        return [s for s in all_scores if s.timeframe == tf]

    htf_s = tf_scores(htf.timeframe)
    itf_s = tf_scores(itf.timeframe)
    ltf_s = tf_scores(ltf.timeframe)

    htf_side = _side_from_scores(htf_s)
    itf_side = _side_from_scores(itf_s)
    ltf_side = _side_from_scores(ltf_s)

    def agree_count(scores: list[SetupScore], side: Side) -> int:
        if side == Side.HOLD:
            return 0
        return sum(1 for s in scores if s.side == side)

    htf_agree = agree_count(htf_s, htf_side)
    itf_agree = agree_count(itf_s, itf_side)

    def side_val(side: Side) -> float:
        return 1.0 if side == Side.BUY else (-1.0 if side == Side.SELL else 0.0)

    raw = (
        cfg["w_ltf"] * side_val(ltf_side)
        + cfg["w_itf"] * side_val(itf_side)
        + cfg["w_htf"] * side_val(htf_side)
    )

    # Dominant side from HTF then ITF (setup-level)
    if htf_side != Side.HOLD and htf_agree >= cfg["min_htf"] and itf_agree >= cfg["min_itf"]:
        if htf_side == itf_side or itf_side == Side.HOLD:
            final_side = htf_side
        elif ltf_side == htf_side:
            final_side = htf_side
        else:
            final_side = Side.HOLD
    else:
        final_side = Side.HOLD

    # --- Indicator votes (≥3), sentiment, regime (v1.3 gate) ---
    n_votes, vote_names = count_indicator_votes(htf, final_side)
    votes_ok = n_votes >= int(cfg["min_indicator_votes"]) if final_side != Side.HOLD else False

    sent_ok = True
    if cfg["require_sentiment_align"] and final_side == Side.BUY:
        sent_ok = sentiment_score >= float(cfg["sentiment_buy_min"])
    elif cfg["require_sentiment_align"] and final_side == Side.SELL:
        sent_ok = sentiment_score <= float(cfg["sentiment_sell_max"])

    reg = regime or simple_regime_from_features(htf).value
    # Crisis / high_vol: block new BUYs (reduce exposure); allow SELL exits
    regime_ok = True
    if cfg["require_regime_align"] and final_side == Side.BUY:
        regime_ok = reg not in (Regime.CRISIS.value, "crisis")
        # high_vol allowed but will be size-scaled in risk engine

    # Hard gate: setups + ≥3 indicator votes + sentiment + regime
    if final_side != Side.HOLD and (not votes_ok or not sent_ok or not regime_ok):
        final_side = Side.HOLD
        votes_ok = False

    passes = final_side != Side.HOLD and votes_ok and sent_ok and regime_ok

    return ConfluenceResult(
        symbol=symbol,
        asof=asof or datetime.now(timezone.utc),
        side=final_side if passes else Side.HOLD,
        setups=all_scores,
        htf_agree_count=htf_agree,
        itf_agree_count=itf_agree,
        raw_score=float(raw),
        passes_gate=passes,
        detail={
            "htf_side": htf_side.value,
            "itf_side": itf_side.value,
            "ltf_side": ltf_side.value,
            "min_htf": cfg["min_htf"],
            "min_itf": cfg["min_itf"],
            "indicator_votes": n_votes,
            "indicator_vote_names": vote_names,
            "min_indicator_votes": cfg["min_indicator_votes"],
            "sentiment_score": sentiment_score,
            "sentiment_ok": sent_ok,
            "regime": reg,
            "regime_ok": regime_ok,
            "votes_ok": votes_ok,
        },
    )
