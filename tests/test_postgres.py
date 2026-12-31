"""Real PostgreSQL flow: migrations, bot, worker, rebalance, dashboard. Needs TEST_DATABASE_URL."""
import os
from decimal import Decimal as D
from math import sin

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from test_bot import Public
from cryptography.fernet import Fernet

from app.core.config import get_settings
from app.dashboard.api import summary
from app.db.models import Grid, Rebalance
from app.db.session import session
from app.telegram.handlers import MENU, handle
from app.worker import run_grid

URL = os.getenv("TEST_DATABASE_URL")


@pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL not set")
def test_full_paper_flow(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", URL)
    get_settings.cache_clear()
    config = Config("alembic.ini")
    command.downgrade(config, "base")
    command.upgrade(config, "head")

    class Market(Public):
        now = D(90000)

        def price(self, symbol):
            return self.now

        def candles(self, symbol):
            mid = float(self.now)
            closes = [mid + mid * 0.02 * sin(i / 2) for i in range(200)]
            return [(p * 1.005, p * 0.995, p) for p in closes]

    public, state, key = Market(), {}, Fernet.generate_key().decode()
    with session() as db:
        for text in (MENU[1], "BTC", "370", "تلقائي", "نعم"):
            reply = handle(text, state, db, public, key)
        assert "بدأت" in reply
        for price in (90000, 87000, 93000, 89000, 115000, 115000):
            public.now = D(price)
            for grid in db.scalars(select(Grid).order_by(Grid.id)).all():
                run_grid(db, grid, public)
        assert db.scalars(select(Rebalance)).all()
        rows = [summary(db, g) for g in db.scalars(select(Grid))]
        assert sum(r["profit"] for r in rows) > 0
    get_settings.cache_clear()
