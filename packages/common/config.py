"""Configuration loader — normative defaults + env settings."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _project_root() -> Path:
    # packages/common/config.py -> packages/common -> packages -> root
    return Path(__file__).resolve().parents[2]


@lru_cache
def load_defaults(path: str | None = None) -> dict[str, Any]:
    """Load configs/defaults.yaml (normative design defaults)."""
    cfg_path = Path(path) if path else _project_root() / "configs" / "defaults.yaml"
    if not cfg_path.exists():
        # Fallback when installed in container with /app/configs
        alt = Path("/app/configs/defaults.yaml")
        cfg_path = alt if alt.exists() else cfg_path
    with open(cfg_path, encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = Field(
        default="postgresql+asyncpg://elitequant:elitequant_dev_change_me@localhost:5432/elitequant",
        alias="DATABASE_URL",
    )
    redis_url: str = Field(default="redis://localhost:6379/0", alias="REDIS_URL")
    jwt_secret: str = Field(default="dev-insecure-change-me", alias="JWT_SECRET")
    cors_origins: str = Field(default="http://localhost:3000", alias="CORS_ORIGINS")
    api_host: str = Field(default="0.0.0.0", alias="API_HOST")
    api_port: int = Field(default=8000, alias="API_PORT")

    polygon_api_key: str = Field(default="", alias="POLYGON_API_KEY")
    alpaca_api_key: str = Field(default="", alias="ALPACA_API_KEY")
    alpaca_api_secret: str = Field(default="", alias="ALPACA_API_SECRET")
    alpaca_base_url: str = Field(
        default="https://paper-api.alpaca.markets", alias="ALPACA_BASE_URL"
    )

    tv_webhook_secret: str = Field(default="dev-tv-secret", alias="TV_WEBHOOK_SECRET")
    tv_webhook_path_token: str = Field(default="dev-path-token", alias="TV_WEBHOOK_PATH_TOKEN")

    ff_paper_trading: bool = Field(default=True, alias="FF_PAPER_TRADING")
    ff_live_trading: bool = Field(default=False, alias="FF_LIVE_TRADING")
    ff_rl_policy: str = Field(default="shadow", alias="FF_RL_POLICY")
    ff_finbert: bool = Field(default=False, alias="FF_FINBERT")
    ff_tv_webhooks: bool = Field(default=False, alias="FF_TV_WEBHOOKS")

    auto_flatten_on_halt: bool = Field(default=False, alias="AUTO_FLATTEN_ON_HALT")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


def project_root() -> Path:
    return _project_root()
