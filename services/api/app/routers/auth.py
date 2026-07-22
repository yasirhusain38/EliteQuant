"""Demo authentication — single-operator shell (not production-grade)."""

from __future__ import annotations

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field

from app import state

router = APIRouter()

# Demo credentials (documented in UI) — replace with Auth.js later
_DEMO_EMAIL = "operator@elitequant.local"
_DEMO_PASSWORD = "papertrade"


class LoginBody(BaseModel):
    email: str = Field(min_length=3)
    password: str = Field(min_length=4)


@router.post("/auth/login")
async def login(body: LoginBody):
    email = body.email.strip().lower()
    if email != _DEMO_EMAIL or body.password != _DEMO_PASSWORD:
        # Allow any email with password "papertrade" for local demos
        if body.password != _DEMO_PASSWORD:
            raise HTTPException(401, "Invalid credentials")
    session = state.create_session(email=email or _DEMO_EMAIL, name=email.split("@")[0].title())
    return {
        **session,
        "hint": f"Demo password is always '{_DEMO_PASSWORD}'. Not for production.",
    }


@router.post("/auth/logout")
async def logout(authorization: str | None = Header(default=None)):
    token = _bearer(authorization)
    if token:
        state.destroy_session(token)
    return {"ok": True}


@router.get("/auth/me")
async def me(authorization: str | None = Header(default=None)):
    token = _bearer(authorization)
    user = state.get_session(token)
    if not user:
        raise HTTPException(401, "Not authenticated")
    return {"user": user}


def _bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    if authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return authorization.strip()
