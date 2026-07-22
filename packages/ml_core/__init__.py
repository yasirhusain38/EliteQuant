"""ML core: confluence scoring, gating, regime helpers, meta-label interface."""

from ml_core.confluence import (
    score_setup_a,
    score_setup_b,
    score_setup_c,
    score_setup_d,
    score_setup_e,
    evaluate_confluence,
    count_indicator_votes,
)
from ml_core.gating import gate_signal
from ml_core.regime import simple_regime_from_features

__all__ = [
    "score_setup_a",
    "score_setup_b",
    "score_setup_c",
    "score_setup_d",
    "score_setup_e",
    "evaluate_confluence",
    "count_indicator_votes",
    "gate_signal",
    "simple_regime_from_features",
]
