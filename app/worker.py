"""Paper-trading worker using public Bitget prices. It cannot place real orders."""
import logging
import time
from datetime import UTC, datetime

from sqlalchemy import select

from app.db.models import Grid, Order
from app.db.session import session
from app.exchange.bitget import BitgetSpot
from app.exchange.paper import PaperExchange
from app.execution.engine import sync
from app.execution.loss import check_loss
from app.execution.rebalance import due as rebalance_due
from app.execution.rebalance import rebalance
from app.execution.risk import Limits
from app.telegram.api import notify

log = logging.getLogger("worker")
MAX_FAILURES = 5


def run_grid(db, grid, public):
    market, price = public.market(grid.symbol), public.price(grid.symbol)
    paper = PaperExchange(grid.capital, market.fee_rate)
    paper.restore(db.scalars(select(Order).where(Order.grid_id == grid.id)).all())
    paper.tick(price)
    query = select(Order).where(Order.grid_id == grid.id, Order.status == "filled")
    before = {o.id for o in db.scalars(query)}
    for _ in range(2):  # record fills, then send follow-ups
        sync(db, grid, paper, market, price, Limits())
    for o in db.scalars(query):
        if o.id not in before:
            side = "شراء" if o.side == "buy" else "بيع"
            notify(f"[ورقي] تنفيذ {side} {grid.symbol}\nالسعر {o.price:f}\nالكمية {o.filled:f}")
    if check_loss(db, grid, paper, market, price):
        notify(f"🛑 حد الخسارة 10% للشبكة #{grid.id} {grid.symbol} عند {price}\n"
               "أُلغي الشراء وبقيت أوامر البيع. لم يُبع شيء بسعر السوق.")
        return
    if rebalance_due(db, grid, price, datetime.now(UTC).replace(tzinfo=None)):
        new = rebalance(db, grid, paper, market, price, public.candles(grid.symbol))
        if new:
            notify(f"[ورقي] إعادة تمركز {grid.symbol}: #{grid.id} ← #{new.id}\n"
                   f"النطاق الجديد {new.lower:f} - {new.upper:f}\nالسعر {price}")
        elif grid.status == "retiring":
            notify(f"⚠️ #{grid.id}: أُلغي الشراء ولم تُنشأ شبكة بديلة، راجعها")


def main():
    logging.basicConfig(level=logging.INFO)
    public, failures = BitgetSpot(), {}
    with session() as db:
        while True:
            # Stopped grids are still tracked so that resting orders can fill.
            query = select(Grid).where(Grid.status != "draft", Grid.mode == "paper")
            for grid in db.scalars(query).all():
                try:
                    run_grid(db, grid, public)
                    failures[grid.id] = 0
                except Exception as exc:
                    db.rollback()
                    failures[grid.id] = failures.get(grid.id, 0) + 1
                    log.error("grid %s: %s", grid.id, type(exc).__name__)
                    if failures[grid.id] >= MAX_FAILURES and grid.status == "active":
                        grid.status = "paused"
                        db.commit()
                        notify(f"⚠️ عُلقت الشبكة #{grid.id} بعد أخطاء متكررة")
            db.commit()
            time.sleep(10)


if __name__ == "__main__":
    main()
