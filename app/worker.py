"""Paper-trading worker using public Bitget prices. It cannot place real orders."""
import logging
import time
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select

from app.db.models import Grid, Order
from app.db.session import session
from app.execution.daily_loss import check_daily
from app.db.settings import get, pop, take
from app.exchange.bitget import BitgetSpot
from app.exchange.paper import PaperExchange
from app.execution.engine import sync
from app.execution.loss import check_loss
from app.execution.rebalance import due as rebalance_due
from app.execution.rebalance import cancel_buys, rebalance
from app.execution.risk import Limits
from app.performance import snapshot
from app.telegram.api import notify
from app.telegram.daily import send_daily

log = logging.getLogger("worker")
MAX_FAILURES = 5


def run_grid(db, grid, public):
    market, price = public.market(grid.symbol), public.price(grid.symbol)
    paper = PaperExchange(grid.capital, market.fee_rate)
    paper.restore(db.scalars(select(Order).where(Order.grid_id == grid.id)).all())
    if grid.status == "retiring":
        cancel_buys(db, grid, paper)
    paper.tick(price)
    query = select(Order).where(Order.grid_id == grid.id, Order.status == "filled")
    before = {o.id for o in db.scalars(query)}
    for _ in range(2):  # record fills, then send follow-ups
        sync(db, grid, paper, market, price, Limits(max_exposure=Decimal(get(db, "exposure", "1000"))))
    for o in db.scalars(query):
        if o.id not in before:
            side = "شراء" if o.side == "buy" else "بيع"
            notify(f"[ورقي] تنفيذ {side} {grid.symbol}\nالسعر {o.price:f}\nالكمية {o.filled:f}")
    max_loss = Decimal(get(db, "loss", "10")) / 100
    if check_loss(db, grid, paper, market, price, max_loss):
        notify(f"🛑 حد الخسارة {max_loss:.0%} للشبكة #{grid.id} {grid.symbol} عند {price}\n"
               "أُلغي الشراء وبقيت أوامر البيع. لم يُبع شيء بسعر السوق.")
        return
    edit = take(db, f"edit:{grid.id}").split(",")
    bounds = (Decimal(edit[0]), Decimal(edit[1]), int(edit[2])) if len(edit) == 3 else None
    forced = pop(db, f"force:{grid.id}") or bounds is not None
    if forced or rebalance_due(db, grid, price, datetime.now(UTC).replace(tzinfo=None)):
        new = rebalance(db, grid, paper, market, price, public.candles(grid.symbol),
                        force=forced, bounds=bounds)
        if new:
            notify(f"[ورقي] إعادة تمركز {grid.symbol}: #{grid.id} ← #{new.id}\n"
                   f"النطاق الجديد {new.lower:f} - {new.upper:f}\nالسعر {price}")
        elif forced and grid.status == "active":
            notify(f"#{grid.id}: لم تتم إعادة التمركز، السوق أو رأس المال غير مناسب الآن")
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
            try:
                count = check_daily(db, public.price, datetime.now(UTC).date().isoformat())
                if count:
                    notify(f"🛑 حد الخسارة اليومي: {count} شبكات أصبحت بيع فقط. لم يُبع شيء.")
            except Exception as exc:
                db.rollback()
                log.error("daily loss: %s", type(exc).__name__)
            try:
                send_daily(db, public, datetime.now(UTC), notify)
                snapshot(db, public.price, datetime.now(UTC).replace(tzinfo=None))
            except Exception as exc:
                db.rollback()
                log.error("daily report: %s", type(exc).__name__)
            time.sleep(10)


if __name__ == "__main__":
    main()
