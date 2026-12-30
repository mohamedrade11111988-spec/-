from sqlalchemy import select

from app.db.events import log
from app.db.models import Grid, Order


def kill(db, exchange=None, cancel=False, grid_id=None):
    """Stop new orders (persisted). Cancel open orders only when asked. Never sells."""
    query = select(Grid).where(Grid.status != "draft")
    if grid_id is not None:
        query = query.where(Grid.id == grid_id)
    for grid in db.scalars(query).all():
        grid.status = "stopped"
        log(db, grid.id, "إيقاف")
        db.commit()  # the stop is saved before any exchange call
        if cancel:
            for o in db.scalars(select(Order).where(
                    Order.grid_id == grid.id, Order.status == "open")).all():
                exchange.cancel(grid.symbol, o.client_order_id)
