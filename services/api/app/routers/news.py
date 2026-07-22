"""News + sentiment feed (stub / research) for website news desk."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi import APIRouter, Query

router = APIRouter()

_SEED = [
    {
        "symbol": "AAPL",
        "headline": "Apple supplier chain sees steady iPhone demand into holiday cycle",
        "source": "stub-wire",
        "sentiment": 0.42,
        "event_type": "demand",
    },
    {
        "symbol": "MSFT",
        "headline": "Cloud growth remains resilient; enterprise AI attach rates rise",
        "source": "stub-wire",
        "sentiment": 0.38,
        "event_type": "earnings_related",
    },
    {
        "symbol": "NVDA",
        "headline": "GPU supply still tight; data-center backlog extends",
        "source": "stub-wire",
        "sentiment": 0.55,
        "event_type": "supply",
    },
    {
        "symbol": "RELIANCE.NS",
        "headline": "Reliance retail and Jio segments in focus ahead of results",
        "source": "stub-wire",
        "sentiment": 0.12,
        "event_type": "earnings",
    },
    {
        "symbol": "INFY.NS",
        "headline": "IT services deal pipeline mixed amid client cost scrutiny",
        "source": "stub-wire",
        "sentiment": -0.08,
        "event_type": "sector",
    },
    {
        "symbol": "SPY",
        "headline": "Macro: mixed jobless claims keep rate-cut path uncertain",
        "source": "stub-wire",
        "sentiment": -0.15,
        "event_type": "macro",
    },
    {
        "symbol": "MARKET",
        "headline": "Geopolitical headline risk elevated; vol of vol ticks higher",
        "source": "stub-wire",
        "sentiment": -0.35,
        "event_type": "geopolitical",
    },
]


@router.get("/news")
async def list_news(
    symbol: str | None = None,
    limit: int = Query(30, ge=1, le=100),
):
    now = datetime.now(timezone.utc)
    items = []
    for i, row in enumerate(_SEED):
        if symbol and row["symbol"].upper() not in (symbol.upper(), "MARKET", "SPY"):
            continue
        items.append(
            {
                "id": str(uuid4()),
                "symbol": row["symbol"],
                "headline": row["headline"],
                "source": row["source"],
                "sentiment": row["sentiment"],
                "event_type": row["event_type"],
                "published_at": (now - timedelta(hours=i * 3 + 1)).isoformat(),
                "ingested_at": (now - timedelta(hours=i * 3)).isoformat(),
            }
        )
    return {
        "items": items[:limit],
        "mode": "stub",
        "disclaimer": "Stub headlines for UI. Wire Polygon/NewsAPI/X later. Not financial advice.",
    }


@router.get("/news/sentiment/{symbol}")
async def symbol_sentiment(symbol: str):
    scores = [r["sentiment"] for r in _SEED if r["symbol"].upper() == symbol.upper()]
    if not scores:
        scores = [0.0]
    avg = sum(scores) / len(scores)
    return {
        "symbol": symbol.upper(),
        "sentiment": round(avg, 3),
        "n": len(scores),
        "source": "stub_avg",
    }
