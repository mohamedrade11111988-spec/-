"""Token-protected dashboard API (paper trading figures)."""
import secrets
from datetime import UTC
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.core.config import get_settings
from app.db.events import recent
from app.db.models import Grid, Snapshot
from app.db.session import session
from app.exchange.bitget import BitgetSpot
from app.execution.control import kill
from app.performance import performance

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


@lru_cache
def get_public():
    return BitgetSpot()


def card(row) -> dict:
    g = row["grid"]
    return {
        "id": g.id, "symbol": g.symbol, "status": g.status, "portfolio": g.portfolio,
        "capital": float(g.capital), "lower": float(g.lower), "upper": float(g.upper),
        "price": float(row["price"]), "realized": float(row["realized"]),
        "floating": float(row["floating"]), "fees": float(row["fees"]),
        "cycles": row["cycles"],
        "buys": sum(o.side == "buy" for o in row["open"]),
        "sells": sum(o.side == "sell" for o in row["open"]),
    }


def rows_or_502(db, public):
    try:
        return performance(db, public.price)
    except Exception as exc:
        raise HTTPException(502, "market data unavailable") from exc


@router.get("/")
def page():
    return FileResponse(Path(__file__).with_name("index.html"))


@router.get("/api/overview", dependencies=[Depends(auth)])
def overview(db=Depends(get_db), public=Depends(get_public)):
    history = db.scalars(select(Snapshot).order_by(Snapshot.id.desc()).limit(720)).all()
    return {
        "grids": [card(r) for r in rows_or_502(db, public)],
        "history": [{"time": int(s.created_at.replace(tzinfo=UTC).timestamp()),
                     "value": float(s.realized + s.floating)} for s in reversed(history)],
        "events": recent(db, 60),
    }


@router.get("/api/grids/{grid_id}/chart", dependencies=[Depends(auth)])
def chart(grid_id: int, tf: str = Query("1h", pattern="^(15m|1h|4h|1d)$"),
          db=Depends(get_db), public=Depends(get_public)):
    if not db.get(Grid, grid_id):
        raise HTTPException(404)
    row = next(r for r in rows_or_502(db, public) if r["grid"].id == grid_id)
    try:
        candles = public.ohlc(row["grid"].symbol, tf)
    except Exception as exc:
        raise HTTPException(502, "market data unavailable") from exc
    return {
        "candles": candles,
        "orders": [{"side": o.side, "price": float(o.price)} for o in row["open"]],
        "avg_cost": float(row["avg_cost"]) if row["avg_cost"] else None,
    }


@router.post("/api/stop", dependencies=[Depends(auth)])
def stop(grid_id: int | None = None, db=Depends(get_db)):
    kill(db, grid_id=grid_id)
    return {"ok": True}
