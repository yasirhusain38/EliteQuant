"""
Market data — global equities via Yahoo Finance (research).
Supports US, India (.NS/.BO), UK (.L), Europe, Japan (.T), HK (.HK), etc.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException, Query

router = APIRouter()

# Help users map exchanges (Yahoo Finance suffixes)
EXCHANGE_HINTS = {
    "US": "No suffix (AAPL, MSFT) or .US",
    "India NSE": ".NS  e.g. RELIANCE.NS, TCS.NS, INFY.NS",
    "India BSE": ".BO  e.g. RELIANCE.BO",
    "UK LSE": ".L   e.g. BP.L, HSBA.L",
    "Germany": ".DE  e.g. SAP.DE, BMW.DE",
    "Japan": ".T   e.g. 7203.T (Toyota)",
    "Hong Kong": ".HK  e.g. 0700.HK",
    "Canada": ".TO  e.g. SHOP.TO",
    "Australia": ".AX  e.g. BHP.AX",
    "Crypto (Yahoo)": "-USD e.g. BTC-USD",
    "FX": "=X    e.g. EURUSD=X",
}


def _synthetic(symbol: str, n: int = 180, seed: int | None = None) -> pd.DataFrame:
    rng = np.random.default_rng(seed if seed is not None else abs(hash(symbol)) % (2**32))
    rets = rng.normal(0.0005, 0.012, n)
    close = 100 * np.exp(np.cumsum(rets))
    high = close * (1 + rng.uniform(0.002, 0.015, n))
    low = close * (1 - rng.uniform(0.002, 0.015, n))
    open_ = np.roll(close, 1)
    open_[0] = close[0]
    vol = rng.integers(5e5, 5e6, n).astype(float)
    idx = pd.date_range(end=datetime.now(timezone.utc), periods=n, freq="B")
    return pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": vol},
        index=idx,
    )


def normalize_symbol(symbol: str) -> str:
    s = symbol.strip().upper()
    # common aliases
    aliases = {
        "RELIANCE": "RELIANCE.NS",
        "TCS": "TCS.NS",
        "INFY": "INFY.NS",
        "HDFCBANK": "HDFCBANK.NS",
        "SBIN": "SBIN.NS",
        "BTC": "BTC-USD",
        "ETH": "ETH-USD",
    }
    return aliases.get(s, s)


def fetch_ohlcv(symbol: str, period: str = "6mo", interval: str = "1d") -> tuple[pd.DataFrame, str]:
    symbol = normalize_symbol(symbol)
    try:
        import yfinance as yf

        t = yf.Ticker(symbol)
        df = t.history(period=period, interval=interval, auto_adjust=True)
        if df is None or len(df) < 5:
            df = yf.download(
                symbol, period=period, interval=interval, progress=False, auto_adjust=True, threads=False
            )
        if df is None or len(df) < 5:
            raise RuntimeError("short")
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [str(c[0]).lower() for c in df.columns]
        else:
            df.columns = [str(c).lower() for c in df.columns]
        # rename adj close if present
        rename = {}
        for c in list(df.columns):
            if c in ("adj close", "adj_close"):
                rename[c] = "close"
        if rename:
            df = df.rename(columns=rename)
        cols = ["open", "high", "low", "close", "volume"]
        for c in cols:
            if c not in df.columns:
                raise RuntimeError(f"missing {c}")
        out = df[cols].dropna()
        if len(out) < 5:
            raise RuntimeError("short_after_drop")
        return out, "yfinance"
    except Exception:
        return _synthetic(symbol), "synthetic"


def yahoo_search(query: str, limit: int = 15) -> list[dict[str, Any]]:
    """Search global symbols via Yahoo Finance public search API."""
    q = query.strip()
    if not q:
        return []
    url = (
        "https://query1.finance.yahoo.com/v1/finance/search?"
        + urllib.parse.urlencode(
            {
                "q": q,
                "quotesCount": limit,
                "newsCount": 0,
                "listsCount": 0,
                "enableFuzzyQuery": "true",
            }
        )
    )
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (EliteQuant/0.3; research)",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception as e:
        # fallback: try yfinance Search if available
        try:
            import yfinance as yf

            if hasattr(yf, "Search"):
                s = yf.Search(q, max_results=limit)
                quotes = getattr(s, "quotes", None) or []
                out = []
                for item in quotes[:limit]:
                    if isinstance(item, dict):
                        out.append(
                            {
                                "symbol": item.get("symbol") or item.get("ticker"),
                                "name": item.get("shortname") or item.get("longname") or item.get("name"),
                                "exchange": item.get("exchange") or item.get("exchDisp"),
                                "type": item.get("quoteType") or item.get("typeDisp"),
                                "region": item.get("region"),
                            }
                        )
                if out:
                    return out
        except Exception:
            pass
        raise HTTPException(502, f"search_unavailable: {e}") from e

    out: list[dict[str, Any]] = []
    for item in data.get("quotes") or []:
        sym = item.get("symbol")
        if not sym:
            continue
        # Prefer equities / ETFs / crypto
        qtype = (item.get("quoteType") or "").upper()
        out.append(
            {
                "symbol": sym,
                "name": item.get("shortname") or item.get("longname") or sym,
                "exchange": item.get("exchDisp") or item.get("exchange") or "",
                "type": item.get("quoteType") or item.get("typeDisp") or "",
                "region": item.get("region") or "",
                "score": item.get("score"),
            }
        )
    return out[:limit]


@router.get("/market/exchanges")
async def exchanges():
    return {
        "hints": EXCHANGE_HINTS,
        "note": "Yahoo Finance symbols. Append exchange suffix for non-US listings.",
        "examples": [
            "AAPL",
            "MSFT",
            "RELIANCE.NS",
            "TCS.NS",
            "7203.T",
            "0700.HK",
            "SAP.DE",
            "BP.L",
            "BTC-USD",
        ],
    }


@router.get("/market/search")
async def search(q: str = Query(..., min_length=1, max_length=80), limit: int = Query(15, ge=1, le=40)):
    try:
        items = yahoo_search(q, limit=limit)
    except HTTPException:
        # soft fail with empty + message
        return {
            "query": q,
            "items": [],
            "error": "Search provider unavailable. Try full Yahoo symbol e.g. RELIANCE.NS",
        }
    return {"query": q, "items": items, "count": len(items)}


@router.get("/market/quote")
async def quote(symbol: str = Query(..., min_length=1, max_length=64)):
    symbol = normalize_symbol(symbol)
    df, source = fetch_ohlcv(symbol, period="5d", interval="1d")
    last = df.iloc[-1]
    prev = df.iloc[-2] if len(df) > 1 else last
    close = float(last["close"])
    prev_c = float(prev["close"])
    chg = close - prev_c
    chg_pct = chg / prev_c * 100 if prev_c else 0.0
    meta: dict[str, Any] = {}
    try:
        import yfinance as yf

        info = yf.Ticker(symbol).fast_info
        meta = {
            "currency": getattr(info, "currency", None),
            "exchange": getattr(info, "exchange", None),
            "timezone": getattr(info, "timezone", None),
        }
    except Exception:
        pass
    return {
        "symbol": symbol,
        "price": round(close, 4),
        "change": round(chg, 4),
        "change_pct": round(chg_pct, 3),
        "high": round(float(last["high"]), 4),
        "low": round(float(last["low"]), 4),
        "volume": float(last["volume"]),
        "asof": df.index[-1].isoformat(),
        "source": source,
        **{k: v for k, v in meta.items() if v},
    }


@router.get("/market/candles")
async def candles(
    symbol: str = Query(..., min_length=1, max_length=64),
    period: str = Query("6mo"),
    interval: str = Query("1d"),
):
    symbol = normalize_symbol(symbol)
    df, source = fetch_ohlcv(symbol, period=period, interval=interval)
    bars: list[dict[str, Any]] = []
    for ts, row in df.iterrows():
        tstr = ts.isoformat() if hasattr(ts, "isoformat") else str(ts)
        bars.append(
            {
                "time": tstr,
                "open": round(float(row["open"]), 4),
                "high": round(float(row["high"]), 4),
                "low": round(float(row["low"]), 4),
                "close": round(float(row["close"]), 4),
                "volume": float(row["volume"]),
            }
        )
    return {
        "symbol": symbol,
        "source": source,
        "interval": interval,
        "period": period,
        "bars": bars,
        "count": len(bars),
    }


@router.get("/market/quotes")
async def quotes(
    symbols: str = Query(
        "AAPL,MSFT,NVDA,RELIANCE.NS,TCS.NS,7203.T,SAP.DE,BP.L,0700.HK,BTC-USD"
    ),
):
    out = []
    for s in [x.strip() for x in symbols.split(",") if x.strip()]:
        try:
            out.append(await quote(s))
        except Exception as e:
            out.append({"symbol": s, "error": str(e)})
    return {"items": out}


@router.get("/market/chart-signals")
async def chart_signals(
    symbol: str = Query(..., min_length=1, max_length=64),
    period: str = Query("1y"),
    interval: str = Query("1d"),
    min_votes: int = Query(3, ge=2, le=8),
    paper_trade: bool = Query(
        True,
        description="If true and auto_paper_trade flag is on, paper-fill latest BUY/SELL",
    ),
):
    """
    OHLCV + automatic BUY/SELL markers for chart overlay (no manual generate).
    Optionally auto paper-trades the *latest* signal via risk engine.
    """
    from common.config import load_defaults
    from ml_core.chart_signals import generate_chart_signals
    from app import auto_trainer
    from app.paper_auto import maybe_paper_trade_latest

    symbol = normalize_symbol(symbol)
    df, source = fetch_ohlcv(symbol, period=period, interval=interval)
    defaults = load_defaults()
    ind = defaults.get("indicators", {})
    model = auto_trainer.get_model()
    payload = generate_chart_signals(
        df,
        indicator_params=ind,
        min_votes=min_votes,
        p_win_model=model,
    )
    latest = payload["latest"]
    latest["symbol"] = symbol

    paper_result = None
    if paper_trade and latest.get("side") in ("BUY", "SELL"):
        # Use last marker levels when available
        lm = latest.get("last_marker") or {}
        paper_result = maybe_paper_trade_latest(
            symbol=symbol,
            side=str(latest["side"]),
            price=float(latest.get("price") or 0),
            confidence=float(latest.get("confidence") or lm.get("confidence") or 0.55),
            stop_loss=lm.get("stop_loss"),
            take_profit=lm.get("take_profit"),
            regime="trending" if (latest.get("adx") or 0) >= 25 else "ranging",
        )

    return {
        "symbol": symbol,
        "source": source,
        "period": period,
        "interval": interval,
        "bars": payload["bars"],
        "markers": payload["markers"],
        "latest": latest,
        "stats": payload["stats"],
        "paper": paper_result,
        "portfolio": None,
        "model_version": auto_trainer.get_status().get("model_version"),
        "disclaimer": (
            "Automatic chart BUY/SELL markers + optional paper trading. "
            "Not financial advice. Not live capital. Research only."
        ),
    }
