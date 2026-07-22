"""
EliteQuant RL environment skeleton (Gymnasium).
MVP action: MultiDiscrete([3, 5]) = side × size_bin
Obs: Dict of technical + sentiment + portfolio + regime
Reward: excess return − λ_vol·vol − λ_cost·cost − λ_dd·dd²

Install (optional): pip install gymnasium stable-baselines3 torch
"""

from __future__ import annotations

from typing import Any

import numpy as np

try:
    import gymnasium as gym
    from gymnasium import spaces
except ImportError:  # pragma: no cover
    gym = None  # type: ignore
    spaces = None  # type: ignore


SIZE_BIN_TO_FRAC = np.array([0.0, 0.25, 0.5, 0.75, 1.0], dtype=np.float32)
SIDE_MAP = {0: "HOLD", 1: "BUY", 2: "SELL"}  # SELL = long exit only


def make_obs_space():
    assert spaces is not None
    return spaces.Dict(
        {
            "tech": spaces.Box(low=-10.0, high=10.0, shape=(32,), dtype=np.float32),
            "sentiment": spaces.Box(low=-1.0, high=1.0, shape=(4,), dtype=np.float32),
            "portfolio": spaces.Box(low=-5.0, high=5.0, shape=(8,), dtype=np.float32),
            "regime": spaces.Discrete(4),  # trending, ranging, high_vol, crisis
        }
    )


def make_action_space():
    assert spaces is not None
    # side ∈ {HOLD,BUY,SELL}, size_bin ∈ {0..4}
    return spaces.MultiDiscrete([3, 5])


class EliteQuantTradingEnv(gym.Env if gym else object):
    """
    Single-symbol env with exogenous portfolio context (DESIGN v1.2/1.3).
    Replace `_load_episode` with feature panels from FeatureSchemaV1.
    """

    metadata = {"render_modes": []}

    def __init__(
        self,
        feature_panel: np.ndarray | None = None,
        *,
        lambda_vol: float = 0.10,
        lambda_cost: float = 1.0,
        lambda_dd: float = 5.0,
        dd_soft: float = 0.05,
        reward_clip: float = 5.0,
        cost_bps: float = 5.0,
        risk_free_daily: float = 0.0,
        seed: int | None = None,
    ):
        if gym is None:
            raise ImportError("pip install gymnasium")
        super().__init__()
        self.observation_space = make_obs_space()
        self.action_space = make_action_space()
        self.lambda_vol = lambda_vol
        self.lambda_cost = lambda_cost
        self.lambda_dd = lambda_dd
        self.dd_soft = dd_soft
        self.reward_clip = reward_clip
        self.cost_bps = cost_bps
        self.risk_free_daily = risk_free_daily
        self._panel = feature_panel  # shape [T, F] optional
        self._t = 0
        self._position = 0.0  # fraction long [0,1]
        self._equity = 1.0
        self._peak = 1.0
        self._rng = np.random.default_rng(seed)

    def _obs(self) -> dict[str, Any]:
        if self._panel is not None and self._t < len(self._panel):
            row = self._panel[self._t].astype(np.float32)
            tech = np.zeros(32, dtype=np.float32)
            tech[: min(32, len(row))] = row[:32]
        else:
            tech = self._rng.normal(0, 0.1, 32).astype(np.float32)
        return {
            "tech": tech,
            "sentiment": np.array([0.0, 0.0, 0.0, 0.0], dtype=np.float32),
            "portfolio": np.array(
                [
                    self._position,
                    self._equity - 1.0,
                    (self._peak - self._equity) / max(self._peak, 1e-9),
                    0.0,
                    0.0,
                    0.0,
                    0.0,
                    0.0,
                ],
                dtype=np.float32,
            ),
            "regime": int(0),
        }

    def reset(self, *, seed: int | None = None, options: dict | None = None):
        if seed is not None:
            self._rng = np.random.default_rng(seed)
        self._t = 0
        self._position = 0.0
        self._equity = 1.0
        self._peak = 1.0
        return self._obs(), {}

    def step(self, action):
        side_i, size_i = int(action[0]), int(action[1])
        side = SIDE_MAP[side_i]
        size = float(SIZE_BIN_TO_FRAC[size_i])

        # Synthetic next return if no panel prices
        ret = float(self._rng.normal(0.0002, 0.01))
        if self._panel is not None and self._t + 1 < len(self._panel):
            # assume last feature channel is close return if provided
            ret = float(self._panel[self._t + 1, -1]) if self._panel.shape[1] else ret

        target = 0.0
        if side == "BUY":
            target = size
        elif side == "SELL":
            target = max(0.0, self._position * (1.0 - size))  # reduce long
        else:
            target = self._position

        turnover = abs(target - self._position)
        cost = turnover * (self.cost_bps / 1e4)
        port_ret = self._position * ret - cost
        excess = port_ret - self.risk_free_daily
        self._position = target
        self._equity *= 1.0 + port_ret
        self._peak = max(self._peak, self._equity)
        dd = (self._peak - self._equity) / max(self._peak, 1e-9)
        dd_pen = max(0.0, dd - self.dd_soft) ** 2
        vol_proxy = abs(port_ret)

        r = excess - self.lambda_vol * vol_proxy - self.lambda_cost * cost - self.lambda_dd * dd_pen
        r = float(np.clip(r, -self.reward_clip, self.reward_clip))

        self._t += 1
        term = self._panel is not None and self._t >= len(self._panel) - 1
        trunc = self._t >= 2000
        if dd > 0.25:
            term = True
            r -= 1.0

        return self._obs(), r, term, trunc, {"equity": self._equity, "dd": dd, "side": side}


def train_ppo_skeleton(total_timesteps: int = 10_000) -> None:
    """Optional SB3 training entrypoint."""
    try:
        from stable_baselines3 import PPO
    except ImportError as e:
        raise ImportError("pip install stable-baselines3 torch") from e

    env = EliteQuantTradingEnv()
    model = PPO(
        "MultiInputPolicy",
        env,
        verbose=1,
        n_steps=256,
        batch_size=64,
        learning_rate=3e-4,
        gamma=0.99,
        ent_coef=0.01,
    )
    model.learn(total_timesteps=total_timesteps)
    model.save("checkpoints/eq_ppo_multidiscrete")
    print("Saved checkpoints/eq_ppo_multidiscrete")


if __name__ == "__main__":
    if gym is None:
        print("Install gymnasium to run env smoke test")
    else:
        env = EliteQuantTradingEnv()
        obs, _ = env.reset(seed=0)
        for _ in range(5):
            a = env.action_space.sample()
            obs, r, term, trunc, info = env.step(a)
            print(f"r={r:.5f} equity={info['equity']:.4f} side={info['side']}")
            if term or trunc:
                break
