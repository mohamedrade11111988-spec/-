"""Per-grid paper performance. Fees are assumed to be 0.1% per side."""
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select

from app.db.models import Grid, GridLevel, Order, Snapshot

FEE = Decimal("0.001")


def performance(db, price_of) -> list[dict]:
    """price_of(symbol) -> Decimal. Raises if a needed price is unavailable."""
    rows, prices = [], {}
    for grid in db.scalars(select(Grid).where(Grid.status != "draft").order_by(Grid.id)).all():
        levels = {x.level: x for x in db.scalars(
            select(GridLevel).where(GridLevel.grid_id == grid.id))}
        orders = db.scalars(select(Order).where(Order.grid_id == grid.id)).all()
        cost = {k: x.buy_price * x.buy_qty for k, x in levels.items()}
        sells = [o for o in orders if o.side == "sell"]
        closed = [o for o in sells if o.status == "filled"]
        held = [o for o in sells if o.status != "filled"]
        realized = sum((o.filled * o.price * (1 - FEE) - cost[o.level] for o in closed),
                       Decimal(0))
        fees = sum((o.filled * o.price * FEE for o in orders), Decimal(0))
        if grid.symbol not in prices:
            prices[grid.symbol] = price_of(grid.symbol)
        price = prices[grid.symbol]
        floating = sum((o.qty * price * (1 - FEE) - cost[o.level] for o in held), Decimal(0))
        qty = sum((o.qty for o in held), Decimal(0))
        rows.append(dict(
            grid=grid, price=price, realized=realized, floating=floating, fees=fees,
            cycles=len(closed), avg_cost=sum(cost[o.level] for o in held) / qty if qty else None,
            open=[o for o in orders if o.status == "open"]))
    return rows


def snapshot(db, price_of, now) -> bool:
    """Save total profit at most once per hour, for the dashboard curve."""
    recent = select(Snapshot.id).where(Snapshot.created_at > now - timedelta(hours=1))
    if db.scalar(recent.limit(1)):
        return False
    rows = performance(db, price_of)
    if not rows:
        return False
    db.add(Snapshot(created_at=now, realized=sum(r["realized"] for r in rows),
                    floating=sum(r["floating"] for r in rows)))
    db.commit()
    return True
