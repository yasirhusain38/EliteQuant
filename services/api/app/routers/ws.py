"""WebSocket stream for desk live updates."""

from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app import state

router = APIRouter()


@router.websocket("/ws/v1/stream")
async def stream(ws: WebSocket):
    await ws.accept()
    try:
        while True:
            port = state.get_portfolio()
            payload = {
                "type": "snapshot",
                "ts": port.model_dump(mode="json").get("equity"),
                "portfolio": port.model_dump(mode="json"),
                "kill": state.get_kill().model_dump(mode="json"),
                "activity": state.get_activity(8),
                "signals": [s.model_dump(mode="json") for s in state.list_signals(5)],
            }
            await ws.send_text(json.dumps(payload, default=str))
            await asyncio.sleep(3)
    except WebSocketDisconnect:
        return
    except Exception:
        try:
            await ws.close()
        except Exception:
            pass
