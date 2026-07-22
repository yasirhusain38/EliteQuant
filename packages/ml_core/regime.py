"""Simple rule-based regime labels for MVP (GMM training lands in PR-07)."""

from __future__ import annotations

from contracts.enums import Regime
from contracts.features import TechnicalSnapshot


def simple_regime_from_features(
    snap: TechnicalSnapshot,
    *,
    atr_pct_high: float = 0.04,
    atr_pct_crisis: float = 0.07,
    adx_trend: float = 25.0,
) -> Regime:
    atr_pct = snap.atr_pct or 0.0
    adx = snap.adx_14 or 0.0

    if atr_pct >= atr_pct_crisis:
        return Regime.CRISIS
    if atr_pct >= atr_pct_high:
        return Regime.HIGH_VOL
    if adx >= adx_trend:
        return Regime.TRENDING
    return Regime.RANGING
