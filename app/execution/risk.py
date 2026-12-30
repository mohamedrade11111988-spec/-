"""Deterministic limits. They gate new BUY orders; sells only reduce exposure."""
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select

from app.db.models import Order


@dataclass(frozen=True)
class Limits:
    max_open_orders: int = 40
    max_exposure: Decimal = Decimal("1000")
    max_price_deviation: Decimal = Decimal("0.20")


def buy_block_reason(db, order, price, limits: Limits) -> str | None:
    rows = db.scalars(select(Order)).all()
    open_rows = [o for o in rows if o.status == "open"]
    if len(open_rows) >= limits.max_open_orders:
        return "max open orders"
    if abs(order.price - price) / price > limits.max_price_deviation:
        return "price deviation"
    bought = sum(o.filled * o.price for o in rows if o.side == "buy" and o.status != "open")
    sold = sum(o.filled * o.price for o in rows if o.side == "sell")
    pending = sum(o.qty * o.price for o in open_rows if o.side == "buy")
    if max(bought - sold, 0) + pending + order.qty * order.price > limits.max_exposure:
        return "max exposure"
    return None
