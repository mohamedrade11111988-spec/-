"""Replays closed candles through the real engine. Bounds use only PAST candles."""
from decimal import Decimal

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.db.models import Base, Grid, Order
from app.exchange.paper import PaperExchange
from app.execution.engine import start, sync
from app.execution.loss import check_loss
from app.strategy.analysis import suggest
from app.strategy.grid import plan_grid

WARMUP = 200


def backtest(candles, capital: Decimal, market) -> dict:
    if len(candles) < WARMUP + 100:
        raise ValueError("not enough history")
    past, future = candles[:WARMUP], candles[WARMUP:]
    # Simulate downtrend starts too: skipping them would hide the bad cases.
    s = suggest(past, capital, market, allow_downtrend=True)
    plan = plan_grid(capital, s.lower, s.upper, s.levels, market)
    first = Decimal(str(past[-1][2]))
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        grid = Grid(symbol="TEST", capital=capital, lower=s.lower, upper=s.upper)
        db.add(grid)
        db.flush()
        start(db, grid, plan, first)
        exchange = PaperExchange(capital, market.fee_rate)
        sync(db, grid, exchange)
        peak, drawdown, price, stopped = capital, Decimal(0), first, False
        for high, low, close in future:
            price = Decimal(str(close))
            # Orders created by this candle's fills cannot fill inside the same candle.
            exchange.tick(Decimal(str(low)))
            exchange.tick(Decimal(str(high)))
            sync(db, grid, exchange, market, price)
            sync(db, grid, exchange, market, price)
            stopped = check_loss(db, grid, exchange, market, price) or stopped
            equity = exchange.equity(price)
            peak = max(peak, equity)
            drawdown = max(drawdown, (peak - equity) / peak)
        cycles = db.scalar(select(func.count()).select_from(Order).where(
            Order.side == "sell", Order.status == "filled"))
        profit = exchange.equity(price) - capital
    engine.dispose()
    return {
        "candles": len(future), "regime": s.regime, "levels": s.levels, "cycles": cycles, "stopped": stopped,
        "profit": profit, "profit_pct": profit / capital * 100, "drawdown_pct": drawdown * 100,
        "hold_pct": (price * (1 - market.fee_rate) ** 2 / first - 1) * 100,
    }
