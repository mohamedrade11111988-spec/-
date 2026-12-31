"""Token-protected dashboard API. Profit is an estimate that assumes a 0.1% fee."""
import secrets
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.core.config import get_settings
from app.db.events import recent
from app.db.models import Grid, GridLevel, Order
from app.db.session import session
from app.exchange.bitget import BitgetSpot
from app.execution.control import kill

FEE = Decimal("0.001")
router = APIRouter()


def auth(authorization: str = Header("")):
    token = get_settings().dashboard_token
    if not token:
        raise HTTPException(503, "DASHBOARD_TOKEN is not set")
    expected = f"Bearer {token.get_secret_value()}"
    if not secrets.compare_digest(authorization.encode(), expected.encode()):
        raise HTTPException(401)


def get_db():
    with session() as db:
        yield db


def get_public():
    return BitgetSpot()


def summary(db, grid) -> dict:
    levels = {x.level: x for x in db.scalars(
        select(GridLevel).where(GridLevel.grid_id == grid.id))}
    orders = db.scalars(select(Order).where(Order.grid_id == grid.id)).all()
    profit = sum((o.filled * o.price * (1 - FEE) - levels[o.level].buy_price
                  * levels[o.level].buy_qty for o in orders
                  if o.side == "sell" and o.status == "filled"), Decimal(0))
    open_orders = [o for o in orders if o.status == "open"]
    return {
        "id": grid.id, "symbol": grid.symbol, "status": grid.status, "mode": grid.mode,
        "capital": float(grid.capital), "lower": float(grid.lower),
        "upper": float(grid.upper), "profit": float(profit),
        "buys": sum(o.side == "buy" for o in open_orders),
        "sells": sum(o.side == "sell" for o in open_orders),
        "orders": [{"id": o.id, "level": o.level, "side": o.side,
                    "price": float(o.price), "qty": float(o.qty),
                    "filled": float(o.filled), "status": o.status}
                   for o in orders[-80:]],
        "levels": [{"level": x.level, "buy_price": float(x.buy_price),
                    "sell_price": float(x.sell_price), "buy_qty": float(x.buy_qty),
                    "sell_qty": float(x.sell_qty)}
                   for x in sorted(levels.values(), key=lambda item: item.level)],
        "level_count": len(levels),
        "open_orders": len(open_orders),
    }


@router.get("/")
def page():
    return FileResponse(Path(__file__).with_name("index.html"))


@router.get("/api/grids", dependencies=[Depends(auth)])
def grids(db=Depends(get_db)):
    query = select(Grid).where(Grid.status != "draft").order_by(Grid.id)
    return [summary(db, g) for g in db.scalars(query)]


@router.get("/api/grids/{grid_id}/chart", dependencies=[Depends(auth)])
def chart(grid_id: int, db=Depends(get_db), public=Depends(get_public)):
    grid = db.get(Grid, grid_id)
    if not grid:
        raise HTTPException(404)
    try:
        return [c[2] for c in public.candles(grid.symbol)]
    except Exception as exc:
        raise HTTPException(502, "market data unavailable") from exc


@router.get("/api/events", dependencies=[Depends(auth)])
def events(db=Depends(get_db)):
    return recent(db, 50)


@router.post("/api/stop", dependencies=[Depends(auth)])
def stop(grid_id: int | None = None, db=Depends(get_db)):
    kill(db, grid_id=grid_id)
    return {"ok": True}
