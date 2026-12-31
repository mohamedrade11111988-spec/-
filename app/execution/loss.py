"""Loss stop: cancel buys, keep sells working, never sell at market."""
from decimal import Decimal

from app.db.events import log
from app.db.settings import get
from app.execution.engine import sync
from app.execution.rebalance import cancel_buys

MAX_LOSS = Decimal("0.10")


def check_loss(db, grid, paper, market, price) -> bool:
    limit = Decimal(get(db, "loss", str(int(MAX_LOSS * 100)))) / 100
    if grid.status != "active" or paper.equity(price) >= grid.capital * (1 - limit):
        return False
    grid.status = "retiring"
    log(db, grid.id, "حد الخسارة", f"عند {price}")
    db.commit()
    cancel_buys(db, grid, paper)
    sync(db, grid, paper, market, price)
    cancel_buys(db, grid, paper)
    return True
