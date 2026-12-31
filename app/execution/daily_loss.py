"""Portfolio daily loss limit: all active grids become sell-only. Nothing is sold at market."""
from decimal import Decimal

from app.db.events import log
from app.db.settings import get, put
from app.performance import performance


def check_daily(db, price_of, today: str) -> int:
    """Returns how many grids were switched to sell-only."""
    rows = performance(db, price_of)
    net = sum((r["realized"] + r["floating"] for r in rows), Decimal(0))
    day, _, base = get(db, "day").partition(",")
    if day != today:  # first check of the day sets the baseline (UTC)
        put(db, "day", f"{today},{net:.4f}")
        return 0
    active = [r["grid"] for r in rows if r["grid"].status == "active"]
    capital = sum((g.capital for g in active), Decimal(0))
    limit = Decimal(get(db, "daily", "5")) / 100
    if not active or Decimal(base) - net < capital * limit:
        return 0
    for grid in active:
        grid.status = "retiring"  # the worker cancels its buy orders
        log(db, grid.id, "حد يومي", f"خسارة اليوم {Decimal(base) - net:.2f}")
    db.commit()
    return len(active)
