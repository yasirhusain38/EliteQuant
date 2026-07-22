"""In-memory watchlist for MVP website."""

from __future__ import annotations

from threading import Lock

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.routers.market import quote

router = APIRouter()
_lock = Lock()
_watchlist: list[str] = [
    "AAPL",
    "MSFT",
    "NVDA",
    "RELIANCE.NS",
    "TCS.NS",
    "7203.T",
    "SAP.DE",
    "0700.HK",
    "BTC-USD",
]


class WatchAdd(BaseModel):
    symbol: str = Field(min_length=1, max_length=64)


@router.get("/watchlist")
async def get_watchlist():
    with _lock:
        symbols = list(_watchlist)
    items = []
    for s in symbols:
        try:
            items.append(await quote(s))
        except Exception:
            items.append({"symbol": s, "price": None, "error": "quote_failed"})
    return {"symbols": symbols, "items": items}


@router.post("/watchlist")
async def add_symbol(body: WatchAdd):
    sym = body.symbol.upper().strip()
    with _lock:
        if sym not in _watchlist:
            _watchlist.append(sym)
        return {"symbols": list(_watchlist)}


@router.delete("/watchlist/{symbol}")
async def remove_symbol(symbol: str):
    sym = symbol.upper().strip()
    with _lock:
        if sym not in _watchlist:
            raise HTTPException(404, "not in watchlist")
        _watchlist.remove(sym)
        return {"symbols": list(_watchlist)}
