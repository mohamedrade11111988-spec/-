from decimal import Decimal as D

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.db.events import recent
from app.db.models import Base, Grid, Order
from app.exchange.bitget import BitgetSpot
from app.exchange.paper import PaperExchange
from app.execution.control import kill
from app.execution.engine import start, sync
from app.execution.risk import Limits
from app.strategy.grid import Market, plan_grid

M = Market(D("0.01"), D("0.000001"), D("1"), D("0.001"))


def setup():
    db_engine = create_engine("sqlite://")
    Base.metadata.create_all(db_engine)
    db = Session(db_engine)
    grid = Grid(symbol="BTC/USDT", capital=D(370), lower=D(80000), upper=D(100000))
    db.add(grid)
    db.commit()
    start(db, grid, plan_grid(D(370), D(80000), D(100000), 10, M), D(90000))
    return db, grid, PaperExchange(D(370), M.fee_rate)


def test_full_cycle_and_no_duplicates():
    db, grid, ex = setup()
    sync(db, grid, ex)
    buys = len(ex.orders)
    sync(db, grid, ex)
    assert len(ex.orders) == buys > 0
    for price in (D(85000), D(101000)):
        ex.tick(price)
        sync(db, grid, ex)  # records fills
        sync(db, grid, ex)  # sends follow-ups
    assert ex.quote + sum(o["qty"] * o["price"] for o in ex.orders.values()
                          if o["status"] == "open") > D(370)


def test_crash_after_send_does_not_resend():
    db, grid, ex = setup()
    sync(db, grid, ex)
    sent = len(ex.orders)
    for o in db.scalars(select(Order)):
        o.status = "pending"  # as if the process died before saving
    db.commit()
    sync(db, grid, ex)
    assert len(ex.orders) == sent


def test_stopped_grid_sends_nothing():
    db, grid, ex = setup()
    grid.status = "stopped"
    sync(db, grid, ex)
    assert not ex.orders


def test_live_orders_blocked_by_default():
    with pytest.raises(PermissionError):
        BitgetSpot(client=object()).create_limit("BTC/USDT", "buy", D(1), D(1), "x")


def test_restart_restores_paper_state():
    db, grid, ex = setup()
    sync(db, grid, ex)
    ex.tick(D(85000))
    sync(db, grid, ex)
    sync(db, grid, ex)
    new = PaperExchange(D(370), M.fee_rate)
    new.restore(db.scalars(select(Order)).all())
    assert (new.quote, new.base) == pytest.approx((ex.quote, ex.base))


def test_partial_buy_gets_a_sell():
    db, grid, ex = setup()
    sync(db, grid, ex)
    cid, o = next(iter(ex.orders.items()))
    o["status"], o["filled"] = "canceled", o["qty"] / 2
    sync(db, grid, ex, M)
    sell = db.scalars(select(Order).where(Order.side == "sell")).one()
    assert 0 < sell.qty < o["filled"]


def test_exposure_limit_and_kill_switch():
    db, grid, ex = setup()
    sync(db, grid, ex, M, D(90000), Limits(max_exposure=D(50)))
    assert len(ex.orders) == 1
    kill(db, ex, cancel=True)
    assert grid.status == "stopped"
    assert all(o["status"] == "canceled" for o in ex.orders.values())


def test_operations_are_logged():
    db, grid, ex = setup()
    sync(db, grid, ex)
    ex.tick(D(85000))
    sync(db, grid, ex)
    kill(db, grid_id=grid.id)
    text = "\n".join(recent(db, 50))
    assert "بدء الشبكة" in text and "تنفيذ شراء" in text and "إيقاف" in text
