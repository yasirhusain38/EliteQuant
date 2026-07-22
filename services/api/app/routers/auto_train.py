"""Auto-training control + status for continuous model updates."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app import auto_trainer

router = APIRouter()


class EnableBody(BaseModel):
    enabled: bool = True


class TrainBody(BaseModel):
    symbols: list[str] | None = None


@router.get("/auto-train/status")
async def status():
    st = auto_trainer.get_status()
    return {
        **st,
        "disclaimer": "Auto-training is research-only. Accuracy is in-sample/OOS split heuristic, not future profit.",
    }


@router.post("/auto-train/run")
async def run_now(body: TrainBody | None = None):
    symbols = body.symbols if body else None
    st = auto_trainer.train_once(symbols)
    return {"ok": True, "status": st}


@router.post("/auto-train/enable")
async def enable(body: EnableBody):
    st = auto_trainer.set_enabled(body.enabled)
    return {"ok": True, "status": st}


@router.get("/auto-train/latest")
async def latest_signals():
    st = auto_trainer.get_status()
    items = list((st.get("latest_signals") or {}).values())
    # sort buys first
    def key(x):
        side = x.get("side") or "HOLD"
        conf = float(x.get("confidence") or 0)
        order = 0 if side == "BUY" else 1 if side == "SELL" else 2
        return (order, -conf)

    items.sort(key=key)
    return {
        "items": items,
        "model_version": st.get("model_version"),
        "last_train_at": st.get("last_train_at"),
        "disclaimer": "Auto signals from continuous training loop. Not financial advice.",
    }
