"""Autopilot control API — autonomous paper trading brain."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter()


def _pilot():
    from app import autopilot

    return autopilot


class EnableBody(BaseModel):
    enabled: bool = True


class CycleBody(BaseModel):
    symbols: list[str] | None = None


class ConfigBody(BaseModel):
    require_all: bool | None = Field(
        default=None,
        description="If true, BUY only when ALL master indicator conditions pass",
    )
    interval_sec: int | None = Field(default=None, ge=3, le=300)
    regions: list[str] | None = None


@router.get("/autopilot/status")
async def status():
    from ml_core.master_indicator import available_regions

    st = _pilot().get_status()
    st["available_regions"] = available_regions()
    return st


@router.get("/autopilot/regions")
async def regions():
    from ml_core.master_indicator import available_regions, REGIONAL_UNIVERSE

    return {
        "regions": available_regions(),
        "keys": list(REGIONAL_UNIVERSE.keys()),
        "note": "Select one or more regions for autopilot scanning/trading.",
    }


@router.post("/autopilot/enable")
async def enable(body: EnableBody):
    ap = _pilot()
    if body.enabled:
        ap.start_background(interval_sec=30)
    return ap.set_enabled(body.enabled)


@router.post("/autopilot/config")
async def config(body: ConfigBody):
    return _pilot().set_config(
        require_all=body.require_all,
        interval_sec=body.interval_sec,
        regions=body.regions,
    )


@router.post("/autopilot/run")
async def run_now(body: CycleBody | None = None):
    ap = _pilot()
    symbols = body.symbols if body else None
    result = ap.run_cycle(symbols)
    return {
        "ok": True,
        "result": result,
        "status": ap.get_status(),
        "disclaimer": ap.get_status().get("disclaimer"),
    }


@router.post("/autopilot/reset-1000")
async def reset_1000():
    from app import state

    state.reset_portfolio_to(1000.0)
    return {
        "ok": True,
        "portfolio": state.get_portfolio().model_dump(mode="json"),
        "message": "Paper capital reset to $1,000",
    }
