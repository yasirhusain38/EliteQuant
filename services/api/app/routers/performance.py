"""Performance analytics — equity curve simulation for dashboard (demo until real blotter)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
from fastapi import APIRouter, Query

from app import state

router = APIRouter()


@router.get("/performance/summary")
async def summary():
    port = state.get_portfolio()
    hist = state.get_equity_history(500)
    fills = state.get_fills(500)
    if len(hist) >= 5:
        eqs = np.array([h["equity"] for h in hist], dtype=float)
        rets = np.diff(eqs) / np.maximum(eqs[:-1], 1e-9)
        sharpe = float(np.mean(rets) / (np.std(rets) + 1e-9) * np.sqrt(252)) if len(rets) else 0.0
        peak = np.maximum.accumulate(eqs)
        dd = (peak - eqs) / np.maximum(peak, 1e-9)
        mode = "paper_session"
        metrics = {
            "sharpe_sim": round(sharpe, 3),
            "max_dd_sim": round(float(dd.max()) if len(dd) else port.drawdown_pct, 4),
            "ann_return_sim": round(float(eqs[-1] / eqs[0] - 1), 4),
            "profit_factor_sim": None,
            "win_rate_sim": None,
            "trades_sim": len(fills),
        }
    else:
        rng = np.random.default_rng(7)
        daily = rng.normal(0.0008, 0.01, 120)
        equity = 100_000 * np.cumprod(1 + daily)
        peak = np.maximum.accumulate(equity)
        dd = (peak - equity) / peak
        rets = daily
        sharpe = float(np.mean(rets) / (np.std(rets) + 1e-9) * np.sqrt(252))
        mode = "demo_sim"
        metrics = {
            "sharpe_sim": round(sharpe, 3),
            "max_dd_sim": round(float(dd.max()), 4),
            "ann_return_sim": round(float((equity[-1] / equity[0]) ** (252 / len(equity)) - 1), 4),
            "profit_factor_sim": 1.45,
            "win_rate_sim": 0.54,
            "trades_sim": 86,
        }
    return {
        "mode": mode,
        "equity": port.equity,
        "cash": port.cash,
        "open_positions": port.open_positions,
        "drawdown_pct": port.drawdown_pct,
        "metrics": metrics,
        "disclaimer": "Session metrics from paper fills when available; else UI simulation. Not financial advice.",
    }


@router.get("/performance/equity-curve")
async def equity_curve(days: int = Query(120, ge=30, le=500)):
    hist = state.get_equity_history(500)
    if len(hist) >= 3:
        points = []
        for h in hist:
            ts = h.get("ts", "")
            points.append(
                {
                    "date": str(ts)[:10] if ts else "",
                    "equity": float(h["equity"]),
                }
            )
        # collapse same-day to last
        by_day: dict[str, float] = {}
        for p in points:
            if p["date"]:
                by_day[p["date"]] = p["equity"]
        points = [{"date": k, "equity": v} for k, v in sorted(by_day.items())]
        return {"points": points, "mode": "paper_session"}

    rng = np.random.default_rng(7)
    daily = rng.normal(0.0008, 0.01, days)
    equity = 100_000 * np.cumprod(1 + daily)
    start = datetime.now(timezone.utc) - timedelta(days=days)
    points = []
    for i, e in enumerate(equity):
        points.append(
            {
                "date": (start + timedelta(days=i)).date().isoformat(),
                "equity": round(float(e), 2),
            }
        )
    return {"points": points, "mode": "demo_sim"}


@router.get("/performance/monthly")
async def monthly_returns():
    rng = np.random.default_rng(11)
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return {
        "items": [{"month": m, "return_pct": round(float(rng.normal(1.2, 3.5)), 2)} for m in months],
        "mode": "demo_sim",
    }
