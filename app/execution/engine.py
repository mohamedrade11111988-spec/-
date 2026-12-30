"""Restart-safe grid execution: persist intent first, look up by client id before sending."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.events import log
from app.db.models import Grid, GridLevel, Order
from app.execution.risk import buy_block_reason
from app.strategy.grid import floor_to


def _order(grid_id, level: GridLevel, side, cycle) -> Order:
    buy = side == "buy"
    return Order(grid_id=grid_id, level=level.level, side=side, cycle=cycle,
                 client_order_id=f"g{grid_id}-l{level.level}-{side}-{cycle}",
                 price=level.buy_price if buy else level.sell_price,
                 qty=level.buy_qty if buy else level.sell_qty, filled=0, status="pending")


def start(db: Session, grid: Grid, plan, price):
    if grid.status != "draft":
        raise ValueError("grid already started")
    for i, c in enumerate(plan):
        level = GridLevel(grid_id=grid.id, level=i, buy_price=c.buy_price,
                          sell_price=c.sell_price, buy_qty=c.buy_qty, sell_qty=c.sell_qty)
        db.add(level)
        if c.buy_price < price:  # never buy above the market
            db.add(_order(grid.id, level, "buy", 0))
    grid.status = "active"
    log(db, grid.id, "بدء الشبكة", grid.symbol)
    db.commit()


def sync(db: Session, grid: Grid, exchange, market=None, price=None, limits=None):
    query = select(Order).where(Order.grid_id == grid.id, Order.status.in_(["pending", "open"]))
    for order in db.scalars(query.order_by(Order.id)).all():
        state = exchange.find(grid.symbol, order.client_order_id)
        if state is None:
            # Stopped grids send nothing new. A vanished "open" order is never resent.
            blocked = (limits and order.side == "buy"
                       and buy_block_reason(db, order, price, limits))
            may_send = grid.status == "active" or (grid.status == "retiring" and order.side == "sell")
            if order.status == "pending" and may_send and not blocked:
                exchange.create_limit(grid.symbol, order.side, order.qty, order.price,
                                      order.client_order_id)
                order.status = "open"
                db.commit()
            continue
        if state.status != order.status and state.status in ("filled", "canceled"):
            kind = {"filled": "تنفيذ", "canceled": "إلغاء"}[state.status]
            side = {"buy": "شراء", "sell": "بيع"}[order.side]
            log(db, grid.id, f"{kind} {side}", f"{order.price:f} × {state.filled:f}")
        order.status, order.filled = state.status, state.filled
        partial_buy = (state.status == "canceled" and order.side == "buy"
                       and state.filled > 0 and market is not None)
        if state.status == "canceled" and order.side == "sell":
            grid.status = "needs_review"  # inventory is left without a sell order
        if state.status == "filled" or partial_buy:
            level = db.scalars(select(GridLevel).where(
                GridLevel.grid_id == grid.id, GridLevel.level == order.level)).one()
            side, cycle = (("sell", order.cycle) if order.side == "buy"
                           else ("buy", order.cycle + 1))
            follow = _order(grid.id, level, side, cycle)
            if partial_buy:
                follow.qty = floor_to(state.filled * (1 - market.fee_rate), market.qty_step)
                if follow.qty * follow.price < market.min_notional:
                    grid.status = "needs_review"
                    db.commit()
                    continue
            db.add(follow)
        db.commit()
