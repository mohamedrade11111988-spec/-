"""Re-centre a grid by retiring it and opening a successor with the FREE capital only.

The old grid keeps its sell orders, so held coins are never dumped or sold twice.
"""
from datetime import UTC, datetime, timedelta
from decimal import ROUND_UP, Decimal

from sqlalchemy import select

from app.db.events import log
from app.db.models import Grid, GridLevel, Order, Rebalance
from app.db.settings import get, pop
from app.execution.engine import start, sync
from app.strategy.analysis import suggest
from app.strategy.grid import plan_grid

THRESHOLD = Decimal("0.02")
COOLDOWN = timedelta(hours=6)
MAX_PER_DAY = 2


def due(db, grid, price, now) -> bool:
    forced = get(db, f"force:{grid.id}") == "1"
    outside = (price > grid.upper * (1 + THRESHOLD) or price < grid.lower * (1 - THRESHOLD))
    if grid.status != "active" or not (outside or forced):
        return False
    if forced:
        return True
    times = db.scalars(select(Rebalance.created_at).where(
        Rebalance.symbol == grid.symbol, Rebalance.created_at > now - timedelta(days=1))).all()
    return len(times) < MAX_PER_DAY and all(now - t >= COOLDOWN for t in times)


def locked_capital(db, grid) -> Decimal:
    levels = {x.level: x for x in db.scalars(
        select(GridLevel).where(GridLevel.grid_id == grid.id))}
    sells = db.scalars(select(Order).where(
        Order.grid_id == grid.id, Order.side == "sell", Order.status != "filled"))
    return sum((levels[o.level].buy_price * levels[o.level].buy_qty for o in sells), Decimal(0)).quantize(
        Decimal("0.00000001"), rounding=ROUND_UP)


def cancel_buys(db, grid, exchange):
    for o in db.scalars(select(Order).where(
            Order.grid_id == grid.id, Order.side == "buy",
            Order.status.in_(["open", "pending"]))).all():
        if exchange.find(grid.symbol, o.client_order_id) is None:
            o.status = "canceled"
        else:
            exchange.cancel(grid.symbol, o.client_order_id)
    db.commit()


def rebalance(db, grid, exchange, market, price, candles, now=None) -> Grid | None:
    now = now or datetime.now(UTC).replace(tzinfo=None)
    if not due(db, grid, price, now):
        return None
    free = grid.capital - locked_capital(db, grid)
    try:  # validate the successor BEFORE cancelling anything
        s = suggest(candles, free, market)
        plan = plan_grid(free, s.lower, s.upper, s.levels, market)
    except ValueError:
        return None
    grid.status = "retiring"
    db.commit()
    cancel_buys(db, grid, exchange)
    sync(db, grid, exchange, market, price)  # record cancels and any fills
    cancel_buys(db, grid, exchange)  # cancel buy follow-ups created by fills while retiring
    if grid.status != "retiring":
        return None
    # A buy may have filled during the cancel: recompute, never over-allocate.
    free = grid.capital - locked_capital(db, grid)
    try:
        plan = plan_grid(free, s.lower, s.upper, s.levels, market)
    except ValueError:
        return None
    new = Grid(symbol=grid.symbol, mode=grid.mode, capital=free, lower=s.lower,
               upper=s.upper, portfolio=grid.portfolio)
    db.add(new)
    db.flush()
    db.add(Rebalance(symbol=grid.symbol, old_id=grid.id, new_id=new.id, created_at=now,
                     reason=f"price {price} left range; {s.regime}, ADX {s.adx:.0f}"))
    log(db, grid.id, "إعادة تمركز", f"إلى #{new.id} عند {price}")
    start(db, new, plan, price)
    pop(db, f"force:{grid.id}")
    return new
