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
