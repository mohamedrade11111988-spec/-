from datetime import datetime
from decimal import Decimal as D
from math import sin

from sqlalchemy import select
from test_engine import M, setup

from app.db.models import Order
from app.execution.engine import sync
from app.execution.rebalance import due, locked_capital, rebalance


def test_successor_keeps_sells_and_uses_free_capital():
    db, grid, ex = setup()
    sync(db, grid, ex)
    ex.tick(D(86000))
    sync(db, grid, ex)
    sync(db, grid, ex)
    sells = [o for o in ex.orders.values() if o["side"] == "sell"]
    candles = [(p * 1.005, p * 0.995, p) for p in (110000 + 2000 * sin(i / 3) for i in range(200))]
    now = datetime(2027, 1, 1)
    new = rebalance(db, grid, ex, M, D(110000), candles, now)
    assert new and grid.status == "retiring"
    assert new.capital == grid.capital - locked_capital(db, grid) < grid.capital
    assert sells and all(o["status"] == "open" for o in sells)
    assert not db.scalars(select(Order).where(
        Order.grid_id == grid.id, Order.side == "buy", Order.status == "open")).all()
    assert not due(db, new, D(150000), now)  # cooldown


def test_inside_range_does_nothing():
    db, grid, ex = setup()
    assert rebalance(db, grid, ex, M, D(90000), []) is None
