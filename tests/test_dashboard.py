from datetime import datetime

from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from test_engine import M, D

from app.core.config import get_settings
from app.dashboard.api import get_db, get_public
from app.performance import snapshot
from app.db.models import Base, Grid
from app.execution.engine import start
from app.main import app
from app.strategy.grid import plan_grid


class Market:
    def price(self, symbol):
        return D(90000)

    def ohlc(self, symbol, tf):
        return [dict(time=1, open=1, high=2, low=1, close=2)]


def test_auth_list_and_stop(monkeypatch):
    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    db = Session(engine)
    grid = Grid(symbol="BTC/USDT", capital=D(370), lower=D(80000), upper=D(100000))
    db.add(grid)
    db.flush()
    start(db, grid, plan_grid(D(370), D(80000), D(100000), 10, M), D(90000))
    monkeypatch.setattr(get_settings(), "dashboard_token", SecretStr("tok"))
    app.dependency_overrides[get_db] = lambda: db
    client, headers = TestClient(app), {"Authorization": "Bearer tok"}
    assert client.get("/").status_code == 200
    assert client.get("/api/overview").status_code == 401
    assert client.post("/api/stop").status_code == 401
    app.dependency_overrides[get_public] = lambda: Market()
    assert snapshot(db, Market().price, datetime.now())
    body = client.get("/api/overview", headers=headers).json()
    assert body["grids"][0]["symbol"] == "BTC/USDT" and len(body["history"]) == 1
    data = client.get(f"/api/grids/{grid.id}/chart?tf=4h", headers=headers).json()
    assert data["candles"] and data["avg_cost"] is None
    client.post("/api/stop", headers=headers)
    assert grid.status == "stopped"
    app.dependency_overrides.clear()
