"""Paper performance. Fees are assumed to be 0.1% per side."""
from decimal import Decimal

from sqlalchemy import select

from app.db.models import Grid, GridLevel, Order

FEE = Decimal("0.001")


def report(db, public) -> str:
    lines, prices, total_done, total_open = [], {}, Decimal(0), Decimal(0)
    for grid in db.scalars(select(Grid).where(Grid.status != "draft").order_by(Grid.id)).all():
        cost = {x.level: x.buy_price * x.buy_qty for x in db.scalars(
            select(GridLevel).where(GridLevel.grid_id == grid.id))}
        sells = db.scalars(select(Order).where(
            Order.grid_id == grid.id, Order.side == "sell")).all()
        done = sum((o.filled * o.price * (1 - FEE) - cost[o.level]
                    for o in sells if o.status == "filled"), Decimal(0))
        held = [o for o in sells if o.status != "filled"]
        floating = Decimal(0)
        if held:
            if grid.symbol not in prices:
                try:
                    prices[grid.symbol] = public.price(grid.symbol)
                except Exception:
                    return "تعذر جلب الأسعار، حاول بعد قليل."
            price = prices[grid.symbol]
            floating = sum((o.qty * price * (1 - FEE) - cost[o.level] for o in held), Decimal(0))
        total_done += done
        total_open += floating
        if done or floating:
            lines.append(f"#{grid.id} {grid.symbol}: محقق {done:+.3f} | عائم {floating:+.3f}")
    lines.append(f"\nالربح المحقق: {total_done:+.3f} USDT\n"
                 f"العائم (عملات لم تُبع): {total_open:+.3f} USDT\n"
                 f"الصافي التقديري (ورقي): {total_done + total_open:+.3f} USDT")
    return "\n".join(lines)
