"""Backtest job stub — returns structured report shape for UI."""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter
from pydantic import BaseModel, Field

router = APIRouter()
_jobs: dict[str, dict] = {}


class BacktestRequest(BaseModel):
    symbols: list[str] = Field(default_factory=lambda: ["AAPL", "MSFT"])
    start: str = "2022-01-01"
    end: str = "2025-12-31"
    initial_capital: float = 100_000
    strategy: str = "confluence_meta_v13"


@router.post("/backtests")
async def create_backtest(body: BacktestRequest):
    jid = str(uuid4())
    # Instant mock result for website (real engine in PR-11)
    report = {
        "id": jid,
        "status": "completed",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "request": body.model_dump(),
        "metrics": {
            "sharpe": 1.12,
            "profit_factor": 1.48,
            "max_drawdown": 0.164,
            "ann_return": 0.187,
            "trades": 214,
            "win_rate": 0.53,
            "vs_spy_sharpe": 0.21,
            "vs_ema_sharpe": 0.34,
        },
        "ship_gates": {
            "beat_spy": True,
            "beat_ema": True,
            "max_dd_ok": True,
            "pf_ok": True,
            "trades_ok": True,
        },
        "disclaimer": "MOCK backtest for UI wiring. Not a real walk-forward result.",
    }
    _jobs[jid] = report
    return report


@router.get("/backtests")
async def list_backtests():
    return {"items": list(_jobs.values())[-20:]}


@router.get("/backtests/{job_id}")
async def get_backtest(job_id: str):
    if job_id not in _jobs:
        return {"status": "not_found"}
    return _jobs[job_id]
