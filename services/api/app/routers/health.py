from fastapi import APIRouter

from common.config import get_settings, load_defaults

router = APIRouter()


@router.get("/api/v1/health")
@router.get("/health")
async def health():
    settings = get_settings()
    defaults = load_defaults()
    return {
        "status": "ok",
        "service": "elitequant-api",
        "paper_trading": settings.ff_paper_trading,
        "live_trading": settings.ff_live_trading,
        "rl_policy": settings.ff_rl_policy,
        "defaults_version": defaults.get("version"),
    }
