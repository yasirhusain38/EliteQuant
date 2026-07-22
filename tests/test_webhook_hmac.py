"""HMAC webhook auth tests."""

import hashlib
import hmac
import json
import time

from fastapi.testclient import TestClient

from app.main import app
from common.config import get_settings

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_tv_disabled_by_default():
    r = client.post("/webhooks/tradingview", content=b"{}")
    assert r.status_code == 403


def test_hmac_accept_when_enabled(monkeypatch):
    monkeypatch.setenv("FF_TV_WEBHOOKS", "true")
    monkeypatch.setenv("TV_WEBHOOK_SECRET", "test-secret")
    get_settings.cache_clear()

    # Rebuild client path uses cached settings — clear and re-import path
    from common.config import get_settings as gs

    gs.cache_clear()
    secret = "test-secret"
    payload = {
        "alert_id": f"a-{time.time()}",
        "symbol": "AAPL",
        "side": "BUY",
        "price": 100.0,
        "ts": int(time.time()),
    }
    body = json.dumps(payload).encode()
    sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    # Need app to see new settings — patch settings on module
    import app.routers.webhooks as wh

    class S:
        ff_tv_webhooks = True
        tv_webhook_secret = secret

    monkeypatch.setattr(wh, "get_settings", lambda: S())

    r = client.post(
        "/webhooks/tradingview",
        content=body,
        headers={
            "X-EliteQuant-Signature": sig,
            "X-EliteQuant-Timestamp": str(int(time.time())),
            "Content-Type": "application/json",
        },
    )
    assert r.status_code == 200
    assert r.json()["status"] == "accepted"
