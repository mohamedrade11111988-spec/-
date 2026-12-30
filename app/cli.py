"""python -m app.cli create BTC/USDT 370 80000 100000 10 | stop | status"""
import sys
from decimal import Decimal as D

from sqlalchemy import select

from app.db.models import Grid
from app.db.session import session
from app.exchange.bitget import BitgetSpot
from app.execution.control import kill
from app.execution.engine import start
from app.strategy.grid import plan_grid


def main(argv):
    with session() as db:
        if argv[0] == "create":
            symbol, (capital, lower, upper) = argv[1], map(D, argv[2:5])
            public = BitgetSpot()
            plan = plan_grid(capital, lower, upper, int(argv[5]), public.market(symbol))
            grid = Grid(symbol=symbol, capital=capital, lower=lower, upper=upper)
            db.add(grid)
            db.flush()
            start(db, grid, plan, public.price(symbol))
        elif argv[0] == "stop":
            kill(db)
        for g in db.scalars(select(Grid)):
            print(g.id, g.symbol, g.mode, g.status)


if __name__ == "__main__":
    main(sys.argv[1:])
