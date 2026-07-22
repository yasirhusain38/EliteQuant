"""TradingView webhook — HMAC-SHA256 only (no secret in body)."""

from __future__ import annotations

import hashlib
import hmac
import time
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, Field

from common.config import get_settings

router = APIRouter()

# Simple in-memory dedupe (Redis in production)
_seen_alerts: dict[str, float] = {}


class TVAlert(BaseModel):
    alert_id: str
    symbol: str
    side: str
    price: float | None = None
    strategy: str | None = None
    timeframe: str | None = None
    ts: int | None = Field(default=None, description="Unix seconds from alert")
    # NEVER include secret in body — auth is HMAC header only


def _verify_hmac(body: bytes, signature: str, secret: str) -> bool:
    digest = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    # Accept raw hex or sha256=<hex>
    sig = signature.removeprefix("sha256=").strip()
    return hmac.compare_digest(digest, sig)


@router.post("/webhooks/tradingview")
async def tradingview_webhook(
    request: Request,
    x_elitequant_signature: str | None = Header(default=None, alias="X-EliteQuant-Signature"),
    x_elitequant_timestamp: str | None = Header(default=None, alias="X-EliteQuant-Timestamp"),
):
    settings = get_settings()
    if not settings.ff_tv_webhooks:
        raise HTTPException(403, "TV webhooks disabled (FF_TV_WEBHOOKS=false)")

    body = await request.body()
    if not x_elitequant_signature:
        raise HTTPException(401, "missing X-EliteQuant-Signature")

    # Timestamp skew ≤ 5 minutes
    if x_elitequant_timestamp:
        try:
            ts = int(x_elitequant_timestamp)
        except ValueError as e:
            raise HTTPException(401, "invalid timestamp") from e
        if abs(time.time() - ts) > 300:
            raise HTTPException(401, "timestamp skew > 5m")

    if not _verify_hmac(body, x_elitequant_signature, settings.tv_webhook_secret):
        raise HTTPException(401, "invalid signature")

    import json

    try:
        payload = json.loads(body)
        alert = TVAlert.model_validate(payload)
    except Exception as e:
        raise HTTPException(400, f"invalid payload: {e}") from e

    # Replay protection
    now = time.time()
    # purge old
    for k, v in list(_seen_alerts.items()):
        if now - v > 86400:
            del _seen_alerts[k]
    if alert.alert_id in _seen_alerts:
        raise HTTPException(409, "duplicate alert_id")
    _seen_alerts[alert.alert_id] = now

    # Confirm-mode default for live: native ML required — here we acknowledge only
    return {
        "status": "accepted",
        "mode": "confirm_or_shadow",
        "alert_id": alert.alert_id,
        "symbol": alert.symbol,
        "side": alert.side,
        "note": "HMAC verified. Live confirm-mode requires native ML/rules agreement.",
    }


@router.get("/webhooks/tradingview/health")
async def tv_health():
    settings = get_settings()
    return {
        "enabled": settings.ff_tv_webhooks,
        "auth": "HMAC-SHA256 header X-EliteQuant-Signature",
        "max_skew_seconds": 300,
    }
