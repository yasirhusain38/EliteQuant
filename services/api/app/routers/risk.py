from fastapi import APIRouter
from pydantic import BaseModel, Field

from common.config import load_defaults
from ml_core.risk_engine import limits_from_defaults
from app import state

router = APIRouter()


class HaltBody(BaseModel):
    reason: str = Field(default="manual_halt")


@router.get("/risk/limits")
async def get_limits():
    lim = limits_from_defaults(load_defaults())
    return lim.model_dump()


@router.get("/risk/halt")
async def halt_status():
    return state.get_kill().model_dump(mode="json")


@router.post("/risk/halt")
async def engage_halt(body: HaltBody):
    ks = state.set_halt(body.reason)
    return {
        "kill_switch": ks.model_dump(mode="json"),
        "note": "New orders blocked. Auto-flatten is OFF by default.",
    }


@router.delete("/risk/halt")
async def clear_halt():
    ks = state.clear_halt()
    return {"kill_switch": ks.model_dump(mode="json")}
