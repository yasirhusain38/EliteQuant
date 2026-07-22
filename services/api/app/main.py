"""EliteQuant AI — FastAPI modular monolith entrypoint."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
_pkg_root = str(_ROOT / "packages")
if _pkg_root not in sys.path:
    sys.path.insert(0, _pkg_root)
_api_root = str(_ROOT / "services" / "api")
if _api_root not in sys.path:
    sys.path.insert(0, _api_root)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from common.config import get_settings, load_defaults
from app.routers import (
    health,
    signals,
    portfolio,
    risk,
    webhooks,
    market,
    watchlist,
    performance,
    backtest,
    flags,
    auth,
    news,
    ws,
    scanner,
    auto_train,
    autopilot_api,
)

settings = get_settings()
defaults = load_defaults()

app = FastAPI(
    title="EliteQuant AI",
    description=(
        "AI-powered stock trading API — multi-strategy ensemble, online RL, autopilot paper $1000. "
        "Not financial advice. Paper trading only by default."
    ),
    version="0.7.1",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, tags=["health"])
app.include_router(signals.router, prefix="/api/v1", tags=["signals"])
app.include_router(portfolio.router, prefix="/api/v1", tags=["portfolio"])
app.include_router(risk.router, prefix="/api/v1", tags=["risk"])
app.include_router(market.router, prefix="/api/v1", tags=["market"])
app.include_router(watchlist.router, prefix="/api/v1", tags=["watchlist"])
app.include_router(performance.router, prefix="/api/v1", tags=["performance"])
app.include_router(backtest.router, prefix="/api/v1", tags=["backtest"])
app.include_router(flags.router, prefix="/api/v1", tags=["flags"])
app.include_router(auth.router, prefix="/api/v1", tags=["auth"])
app.include_router(news.router, prefix="/api/v1", tags=["news"])
app.include_router(scanner.router, prefix="/api/v1", tags=["scanner"])
app.include_router(auto_train.router, prefix="/api/v1", tags=["auto-train"])
app.include_router(autopilot_api.router, prefix="/api/v1", tags=["autopilot"])
app.include_router(ws.router, tags=["websocket"])
app.include_router(webhooks.router, tags=["webhooks"])


@app.on_event("startup")
async def _startup_light():
    """Keep startup light so the event loop never blocks."""
    try:
        from app import state

        if state.get_portfolio().open_positions == 0:
            state.reset_portfolio_to(1000.0)
    except Exception as e:
        print(f"[startup] portfolio init: {e}")
    print("[startup] Ready. Autopilot starts when user enables it from UI.")


@app.get("/")
async def root():
    return {
        "name": "EliteQuant AI",
        "version": "0.7.1",
        "docs": "/docs",
        "disclaimer": "For research and education. Not financial advice. Capital at risk.",
        "flags": {
            "paper": settings.ff_paper_trading,
            "live": settings.ff_live_trading,
            "rl": settings.ff_rl_policy,
        },
        "design_defaults_version": defaults.get("version"),
    }
