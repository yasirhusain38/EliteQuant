"""Feature flags + paper/live mode for website toggle (in-process MVP)."""

from __future__ import annotations

from threading import Lock

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from common.config import get_settings

router = APIRouter()
_lock = Lock()

_settings = get_settings()
_flags = {
    "paper_trading": _settings.ff_paper_trading,
    "live_trading": _settings.ff_live_trading,
    "rl_policy": _settings.ff_rl_policy,
    "tv_webhooks": _settings.ff_tv_webhooks,
    "finbert": _settings.ff_finbert,
    "execution_mode": "PAPER",  # PAPER | LIVE
    # Auto paper-trade when chart/scanner emits BUY/SELL
    "auto_paper_trade": True,
}


class FlagsPatch(BaseModel):
    paper_trading: bool | None = None
    live_trading: bool | None = None
    rl_policy: str | None = Field(default=None, pattern="^(shadow|primary|off)$")
    tv_webhooks: bool | None = None
    finbert: bool | None = None
    execution_mode: str | None = Field(default=None, pattern="^(PAPER|LIVE)$")
    auto_paper_trade: bool | None = None


@router.get("/flags")
async def get_flags():
    with _lock:
        return dict(_flags)


@router.patch("/flags")
async def patch_flags(body: FlagsPatch):
    with _lock:
        data = body.model_dump(exclude_none=True)
        if data.get("execution_mode") == "LIVE" and not _flags.get("live_trading"):
            # Require explicit live flag; block accidental enable
            if not data.get("live_trading"):
                raise HTTPException(
                    400,
                    "Cannot set LIVE while live_trading flag is false. "
                    "Complete paper soak checklist first.",
                )
        if data.get("live_trading") is True:
            # Still force soak awareness — allow flag but mode stays PAPER until explicit
            pass
        _flags.update(data)
        if _flags.get("execution_mode") == "LIVE" and not _flags.get("live_trading"):
            _flags["execution_mode"] = "PAPER"
        return dict(_flags)
