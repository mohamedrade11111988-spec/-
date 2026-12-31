"""Paper-trading worker using public Bitget prices. It cannot place real orders."""
import logging
import time
from decimal import Decimal
from datetime import UTC, datetime

from sqlalchemy import select, text

from app.db.models import Grid, Order, Rebalance
from app.db.session import session
from app.db.locks import process_lock
from app.db.events import log as log_event
from app.db.settings import get, take
from app.exchange.bitget import BitgetSpot
from app.exchange.paper import PaperExchange
from app.execution.engine import start, sync
from app.execution.loss import check_loss
from app.execution.daily_loss import check_daily
from app.execution.rebalance import due as rebalance_due
from app.execution.rebalance import rebalance, cancel_buys, locked_capital
from app.execution.risk import Limits
from app.strategy.grid import plan_grid
from app.telegram.api import notify

log = logging.getLogger("worker")
MAX_FAILURES = 5


def run_grid(db, grid, public):
    market, price = public.market(grid.symbol), public.price(grid.symbol)
    paper = PaperExchange(grid.capital, market.fee_rate)
    paper.restore(db.scalars(select(Order).where(Order.grid_id == grid.id)).all())
    # Apply queued edits by creating a successor grid with free capital only.
    edit = take(db, f"edit:{grid.id}")
    if edit and grid.status != "active":
        log.warning("discarding queued edit for non-active grid %s", grid.id)
        edit = ""
    if edit:
        try:
            lower_s, upper_s, levels_s = edit.split("|")
            lower, upper, levels = Decimal(lower_s), Decimal(upper_s), int(levels_s)
            grid.status = "retiring"
            db.commit()
            cancel_buys(db, grid, paper)
            paper.tick(price)  # preserve SELL fills while retiring the old grid
            sync(db, grid, paper, market, price)
            cancel_buys(db, grid, paper)
            free = grid.capital - locked_capital(db, grid)
            plan = plan_grid(free, lower, upper, levels, market)
            successor = Grid(symbol=grid.symbol, mode=grid.mode, capital=free,
                             lower=lower, upper=upper, portfolio=grid.portfolio)
            db.add(successor)
            db.flush()
            now = datetime.now(UTC).replace(tzinfo=None)
            db.add(Rebalance(symbol=grid.symbol, old_id=grid.id, new_id=successor.id,
                             created_at=now, reason=f"manual grid edit from #{grid.id}"))
            log_event(db, grid.id, "تعديل الشبكة", f"إنشاء شبكة بديلة #{successor.id}")
            start(db, successor, plan, price)
            notify(f"تم تطبيق التعديل بإنشاء الشبكة الورقية #{successor.id}.")
        except Exception as exc:
            db.rollback()
            log.error("grid %s edit failed (%s); old grid remains sell-only", grid.id,
                      type(exc).__name__)
            notify(f"تعذر تطبيق تعديل الشبكة #{grid.id}. بقيت الشبكة القديمة بوضع بيع فقط.")
        return

    # A retiring grid cancels BUY orders only and preserves all SELL inventory orders.
    if grid.status == "retiring":
        cancel_buys(db, grid, paper)
        paper.tick(price)  # existing SELL orders remain executable after stop/end
        sync(db, grid, paper, market, price)
        cancel_buys(db, grid, paper)
        return
    paper.tick(price)
    query = select(Order).where(Order.grid_id == grid.id, Order.status == "filled")
    before = {o.id for o in db.scalars(query)}
    for _ in range(2):  # record fills, then send follow-ups
        sync(db, grid, paper, market, price, Limits(max_exposure=Decimal(get(db, 'exposure', '1000'))))
    for o in db.scalars(query):
        if o.id not in before:
            side = "شراء" if o.side == "buy" else "بيع"
            notify(f"[ورقي] تنفيذ {side} {grid.symbol}\nالسعر {o.price:f}\nالكمية {o.filled:f}")
    if check_loss(db, grid, paper, market, price):
        notify(f"🛑 حد الخسارة {get(db, 'loss', '10')}% للشبكة #{grid.id} {grid.symbol} عند {price}\n"
               "أُلغي الشراء وبقيت أوامر البيع. لم يُبع شيء بسعر السوق.")
        return
    if rebalance_due(db, grid, price, datetime.now(UTC).replace(tzinfo=None)):
        timeframe = get(db, f"rebalance_tf:{grid.id}", "1h")
        try:
            candles = public.candles(grid.symbol, timeframe=timeframe)
        except TypeError:  # compatibility with test adapters and legacy market providers
            candles = public.candles(grid.symbol)
        new = rebalance(db, grid, paper, market, price, candles)
        if new:
            notify(f"[ورقي] إعادة تمركز {grid.symbol}: #{grid.id} ← #{new.id}\n"
                   f"النطاق الجديد {new.lower:f} - {new.upper:f}\nالسعر {price}")
        elif grid.status == "retiring":
            notify(f"⚠️ #{grid.id}: أُلغي الشراء ولم تُنشأ شبكة بديلة، راجعها")



def enforce_daily_loss(db, public, today: str) -> int:
    """Apply the portfolio daily loss limit and immediately retire active paper grids."""
    stopped = check_daily(db, public.price, today)
    if stopped:
        retiring = db.scalars(select(Grid).where(
            Grid.status == "retiring", Grid.mode == "paper")).all()
        for grid in retiring:
            run_grid(db, grid, public)
        notify(f"🛑 تم تفعيل حد الخسارة اليومي وإيقاف الشراء في {stopped} شبكة. أوامر البيع باقية.")
    return stopped

def _run_worker(lock_connection):
    public, failures = BitgetSpot(), {}
    last_daily_check = 0.0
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
            if time.monotonic() - last_daily_check >= 30:
                try:
                    enforce_daily_loss(db, public, datetime.now(UTC).date().isoformat())
                except Exception as exc:
                    log.warning("daily portfolio risk check failed (%s)", type(exc).__name__)
                last_daily_check = time.monotonic()
            try:
                lock_connection.execute(text("SELECT 1"))
            except Exception:
                log.error("Worker singleton lock connection was lost; stopping this worker")
                return
            time.sleep(10)


def main():
    logging.basicConfig(level=logging.INFO)
    try:
        with process_lock("paper-trading-worker") as lock_connection:
            if lock_connection is None:
                return
            _run_worker(lock_connection)
    except Exception as exc:
        log.error("Worker could not acquire/maintain its singleton lock (%s)",
                  type(exc).__name__)


if __name__ == "__main__":
    main()
