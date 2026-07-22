from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app import state

router = APIRouter()


class FlattenBody(BaseModel):
    symbol: str | None = Field(default=None, description="If set, flatten one symbol only")


class MarkBody(BaseModel):
    prices: dict[str, float]


@router.get("/portfolio")
async def get_portfolio():
    p = state.get_portfolio()
    return {
        "portfolio": p.model_dump(mode="json"),
        "positions": state.get_positions_detail(),
        "equity_history": state.get_equity_history(120),
        "disclaimer": "Paper demo portfolio. Not a brokerage account. Not financial advice.",
    }


@router.get("/positions")
async def get_positions():
    return {"items": state.get_positions_detail()}


@router.get("/orders")
async def get_orders():
    return {
        "items": [o.model_dump(mode="json") for o in state.risk_orders[:50]],
        "rejects": state.risk_rejects[:20],
        "fills": state.get_fills(50),
    }


@router.get("/activity")
async def activity(limit: int = 40):
    return {"items": state.get_activity(limit)}


@router.get("/portfolio/equity-history")
async def equity_history(limit: int = 200):
    return {"points": state.get_equity_history(limit)}


@router.post("/portfolio/reset")
async def reset_portfolio():
    p = state.reset_portfolio()
    return {"portfolio": p.model_dump(mode="json"), "ok": True}


@router.post("/portfolio/mark")
async def mark(body: MarkBody):
    p = state.mark_to_market(body.prices)
    return {"portfolio": p.model_dump(mode="json")}


@router.post("/positions/flatten")
async def flatten(body: FlattenBody | None = None):
    """Paper flatten: sell all (or one symbol) at last mark/avg."""
    from contracts.enums import ExecutionMode, Side
    from contracts.risk import RiskCheckedOrder

    detail = state.get_positions_detail()
    if body and body.symbol:
        detail = [p for p in detail if p["symbol"] == body.symbol.upper()]
    if not detail:
        raise HTTPException(400, "no_positions")

    fills = []
    for pos in detail:
        order = RiskCheckedOrder(
            symbol=pos["symbol"],
            side=Side.SELL,
            qty=pos["qty"],
            execution_mode=ExecutionMode.PAPER,
            size_fraction=1.0,
            risk_notes=["manual_flatten"],
        ).seal()
        state.record_order(order)
        fill = state.apply_paper_fill(order, pos["mark_price"] or pos["avg_price"])
        fills.append(fill)
    return {"fills": fills, "portfolio": state.get_portfolio().model_dump(mode="json")}
