"""
Online reinforcement learner for strategy weighting + action selection.
- Contextual bandit / linear Q-style updates from paper trade rewards
- Mistake memory: dampens actions near past losing state vectors

Not a full market-beating guarantee — self-play research loop on paper fills.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from ml_core.strategies_intraday import STRATEGIES


@dataclass
class Experience:
    state: list[float]
    action: str  # BUY / SELL / HOLD
    reward: float
    symbol: str
    strategies: dict[str, float]
    ts: str
    note: str = ""


@dataclass
class OnlineRLAgent:
    """
    Learns strategy weights and a simple action preference from rewards.
    reward ≈ signed return of paper trade (or negative for stop-out).
    """

    lr: float = 0.08
    discount: float = 0.9
    explore: float = 0.12
    strategy_weights: dict[str, float] = field(default_factory=dict)
    action_bias: dict[str, float] = field(default_factory=lambda: {"BUY": 0.0, "SELL": 0.0, "HOLD": 0.05})
    mistakes: list[Experience] = field(default_factory=list)
    wins: list[Experience] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)
    episodes: int = 0
    total_reward: float = 0.0

    def __post_init__(self) -> None:
        if not self.strategy_weights:
            self.strategy_weights = {k: 1.0 for k in STRATEGIES}

    def choose(
        self,
        ensemble: dict[str, Any],
        *,
        rng: np.random.Generator | None = None,
    ) -> dict[str, Any]:
        """Blend ensemble decision with learned bias + mistake damping."""
        rng = rng or np.random.default_rng()
        side = ensemble.get("side", "HOLD")
        prob = float(ensemble.get("prob", 0.5))
        state = ensemble.get("features") or []

        # mistake proximity penalty
        penalty = self._mistake_penalty(state)
        adj_prob = float(np.clip(prob - penalty + 0.05 * self.action_bias.get(side, 0.0), 0.02, 0.98))

        # exploration
        if rng.random() < self.explore:
            side_try = rng.choice(["BUY", "HOLD", "HOLD", "SELL"])  # favor hold explore
            return {
                "side": side_try,
                "prob": adj_prob,
                "raw_prob": prob,
                "penalty": penalty,
                "explored": True,
                "reason": "epsilon exploration",
            }

        # require stronger edge after mistakes
        min_p = 0.58 + min(0.12, penalty)
        if side == "BUY" and adj_prob < min_p:
            side = "HOLD"
        if side == "SELL" and (1 - adj_prob) < min_p * 0.9:
            # SELL/exit still allowed if ensemble short score strong
            if float(ensemble.get("short_score") or 0) < 0.3:
                side = "HOLD"

        return {
            "side": side,
            "prob": adj_prob,
            "raw_prob": prob,
            "penalty": penalty,
            "explored": False,
            "reason": "policy+ensemble",
            "min_prob_gate": min_p,
        }

    def _mistake_penalty(self, state: list[float]) -> float:
        if not state or not self.mistakes:
            return 0.0
        s = np.array(state, dtype=float)
        pens = []
        for m in self.mistakes[-80:]:
            ms = np.array(m.state, dtype=float)
            if ms.shape != s.shape:
                continue
            # cosine distance
            denom = (np.linalg.norm(s) * np.linalg.norm(ms)) + 1e-9
            sim = float(np.dot(s, ms) / denom)
            if sim > 0.85:
                pens.append((sim - 0.85) * 0.8)
        return float(min(0.35, sum(pens))) if pens else 0.0

    def update_from_trade(
        self,
        *,
        state: list[float],
        action: str,
        reward: float,
        symbol: str,
        strategy_votes: dict[str, Any] | None = None,
        note: str = "",
    ) -> None:
        """TD-style update of strategy weights that agreed with the action."""
        self.episodes += 1
        self.total_reward += reward
        exp = Experience(
            state=list(state or []),
            action=action,
            reward=reward,
            symbol=symbol,
            strategies={},
            ts=datetime.now(timezone.utc).isoformat(),
            note=note,
        )
        if reward < 0:
            self.mistakes.append(exp)
            self.mistakes = self.mistakes[-200:]
            # punish agreeing strategies
            if strategy_votes:
                for name, v in strategy_votes.items():
                    agreed = (action == "BUY" and v.get("side", 0) > 0) or (
                        action == "SELL" and v.get("side", 0) < 0
                    )
                    if agreed:
                        self.strategy_weights[name] = max(
                            0.25, self.strategy_weights.get(name, 1.0) * (1.0 + self.lr * reward)
                        )
            self.action_bias[action] = self.action_bias.get(action, 0.0) + self.lr * reward
        else:
            self.wins.append(exp)
            self.wins = self.wins[-200:]
            if strategy_votes:
                for name, v in strategy_votes.items():
                    agreed = (action == "BUY" and v.get("side", 0) > 0) or (
                        action == "SELL" and v.get("side", 0) < 0
                    )
                    if agreed:
                        self.strategy_weights[name] = min(
                            2.5, self.strategy_weights.get(name, 1.0) * (1.0 + self.lr * min(reward, 0.5))
                        )
            self.action_bias[action] = self.action_bias.get(action, 0.0) + self.lr * min(reward, 0.5)
            # slight HOLD bias reduction when wins happen
            self.action_bias["HOLD"] = max(-0.2, self.action_bias.get("HOLD", 0.0) - 0.01)

        self.history.append(
            {
                "ts": exp.ts,
                "symbol": symbol,
                "action": action,
                "reward": round(reward, 5),
                "note": note,
                "weights": dict(self.strategy_weights),
            }
        )
        self.history = self.history[-300:]

    def stats(self) -> dict[str, Any]:
        wr = 0.0
        n = len(self.wins) + len(self.mistakes)
        if n:
            wr = len(self.wins) / n
        return {
            "episodes": self.episodes,
            "total_reward": round(self.total_reward, 5),
            "win_rate_closed": round(wr, 4),
            "n_wins": len(self.wins),
            "n_mistakes": len(self.mistakes),
            "strategy_weights": {k: round(v, 3) for k, v in sorted(self.strategy_weights.items())},
            "action_bias": {k: round(v, 3) for k, v in self.action_bias.items()},
            "explore": self.explore,
        }

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "strategy_weights": self.strategy_weights,
                    "action_bias": self.action_bias,
                    "episodes": self.episodes,
                    "total_reward": self.total_reward,
                    "mistakes": [
                        {"state": m.state, "action": m.action, "reward": m.reward, "symbol": m.symbol, "ts": m.ts}
                        for m in self.mistakes[-100:]
                    ],
                },
                indent=2,
            ),
            encoding="utf-8",
        )

    @classmethod
    def load(cls, path: Path) -> "OnlineRLAgent":
        agent = cls()
        if not path.exists():
            return agent
        data = json.loads(path.read_text(encoding="utf-8"))
        agent.strategy_weights = data.get("strategy_weights") or agent.strategy_weights
        agent.action_bias = data.get("action_bias") or agent.action_bias
        agent.episodes = int(data.get("episodes") or 0)
        agent.total_reward = float(data.get("total_reward") or 0)
        for m in data.get("mistakes") or []:
            agent.mistakes.append(
                Experience(
                    state=m.get("state") or [],
                    action=m.get("action") or "HOLD",
                    reward=float(m.get("reward") or 0),
                    symbol=m.get("symbol") or "",
                    strategies={},
                    ts=m.get("ts") or "",
                )
            )
        return agent
