from test_engine import M, D, setup

from app.execution.engine import sync
from app.execution.loss import check_loss


def test_loss_stop_cancels_buys_and_keeps_sells():
    db, grid, ex = setup()
    sync(db, grid, ex)
    assert not check_loss(db, grid, ex, M, D(90000))
    ex.tick(D(60000))  # every buy fills, then the market is far lower
    sync(db, grid, ex)
    sync(db, grid, ex)
    assert check_loss(db, grid, ex, M, D(60000))
    assert grid.status == "retiring"
    open_sides = {o["side"] for o in ex.orders.values() if o["status"] == "open"}
    assert open_sides == {"sell"}


def test_per_grid_loss_uses_configured_percentage():
    from app.db.settings import put

    db, grid, ex = setup()
    sync(db, grid, ex)
    put(db, "loss", "5")
    ex.equity = lambda price: grid.capital * D("0.94")
    assert check_loss(db, grid, ex, M, D(90000))
    assert grid.status == "retiring"
