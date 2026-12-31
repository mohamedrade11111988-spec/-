from sqlalchemy import select
from test_engine import D, setup

from app.db.models import Order
from app.execution.daily_loss import check_daily
from app.execution.engine import sync


def test_daily_limit_switches_to_sell_only_once():
    db, grid, ex = setup()
    sync(db, grid, ex)
    ex.tick(D(85000))
    sync(db, grid, ex)
    assert check_daily(db, lambda s: D(90000), "2027-01-01") == 0  # baseline
    assert check_daily(db, lambda s: D(89000), "2027-01-01") == 0
    assert db.scalars(select(Order)).first()
    assert check_daily(db, lambda s: D(40000), "2027-01-01") == 1
    assert grid.status == "retiring"
    assert check_daily(db, lambda s: D(30000), "2027-01-01") == 0


def test_worker_enforces_daily_loss_and_cancels_buys():
    from app.worker import enforce_daily_loss
    from test_engine import M

    class Public:
        price_now = D(90000)

        def price(self, symbol):
            return self.price_now

        def market(self, symbol):
            return M

    db, grid, ex = setup()
    sync(db, grid, ex)
    ex.tick(D(85000))
    sync(db, grid, ex)
    public = Public()
    assert enforce_daily_loss(db, public, "2027-01-01") == 0
    public.price_now = D(89000)
    assert enforce_daily_loss(db, public, "2027-01-01") == 0
    public.price_now = D(40000)
    assert enforce_daily_loss(db, public, "2027-01-01") == 1
    assert grid.status == "retiring"
    assert not db.scalars(select(Order).where(
        Order.side == "buy", Order.status.in_(["open", "pending"]))).all()
