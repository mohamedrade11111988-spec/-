from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from test_engine import M, D

from app.core.config import get_settings
from app.dashboard.api import get_db
from app.db.models import Base, Grid
from app.execution.engine import start
from app.main import app
from app.strategy.grid import plan_grid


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
    assert client.get("/api/grids").status_code == 401
    assert client.post("/api/stop").status_code == 401
    assert client.get("/api/grids", headers=headers).json()[0]["symbol"] == "BTC/USDT"
    class Public:
        def ohlcv(self, symbol, timeframe="15m", limit=240):
            return [{"time": 1735600000, "open": 90000, "high": 91000,
                     "low": 89000, "close": 90500, "volume": 12}]
        def price(self, symbol):
            return D(90550)
    from app.dashboard.api import get_public
    app.dependency_overrides[get_public] = Public
    chart = client.get("/api/grids/1/chart?timeframe=15m", headers=headers)
    assert chart.status_code == 200
    assert chart.json()["symbol"] == "BTC/USDT"
    assert chart.json()["candles"][0]["close"] == 90500
    assert chart.json()["current_price"] == "90550"
    assert client.get("/api/grids/1/chart?timeframe=2h", headers=headers).status_code == 422
    app.dependency_overrides.pop(get_public, None)
    client.post("/api/stop", headers=headers)
    assert grid.status == "stopped"
    resumed = client.post(f"/api/grids/{grid.id}/resume", headers=headers)
    assert resumed.status_code == 200 and grid.status == "active"
    retired = client.post(f"/api/grids/{grid.id}/retire", headers=headers)
    assert retired.status_code == 200 and grid.status == "retiring"
    saved = client.post("/api/risk", headers=headers,
                        json={"loss": 8, "daily": 4, "exposure": 750})
    assert saved.status_code == 200
    assert client.get("/api/risk", headers=headers).json() == {
        "loss": "8", "daily": "4", "exposure": "750"}
    assert client.get("/api/paper-wallet", headers=headers).json()["balance"] == "0"
    added = client.post("/api/paper-wallet/deposit", headers=headers,
                        json={"amount": "2500", "note": "رصيد بداية تجريبي"})
    assert added.status_code == 200 and added.json()["balance"] == "2500"
    withdrawn = client.post("/api/paper-wallet/withdraw", headers=headers,
                            json={"amount": "500", "note": "تعديل رصيد"})
    assert withdrawn.status_code == 200 and withdrawn.json()["balance"] == "2000"
    rejected = client.post("/api/paper-wallet/withdraw", headers=headers,
                           json={"amount": "2501"})
    assert rejected.status_code == 409
    wallet = client.get("/api/paper-wallet", headers=headers).json()
    assert wallet["balance"] == "2000" and len(wallet["transactions"]) == 2
    prefs = client.post("/api/preferences", headers=headers,
                        json={"fee_percent": "0.15", "refresh_seconds": 30})
    assert prefs.status_code == 200
    assert client.get("/api/preferences", headers=headers).json()["fee_percent"] == "0.15"
    app.dependency_overrides.clear()


def test_dashboard_backtest_and_multitimeframe_reposition(monkeypatch):
    from math import sin
    from decimal import Decimal as D
    from pydantic import SecretStr
    from sqlalchemy.pool import StaticPool
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from test_engine import M
    from app.core.config import get_settings
    from app.dashboard.api import get_db, get_public
    from app.db.models import Base, Grid, Setting
    from app.execution.engine import start
    from app.main import app
    from app.strategy.grid import plan_grid

    engine = create_engine("sqlite://", poolclass=StaticPool,
                           connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    db = Session(engine)
    grid = Grid(symbol="BTC/USDT", capital=D(370), lower=D(80), upper=D(120))
    db.add(grid)
    db.flush()
    start(db, grid, plan_grid(D(370), D(80), D(120), 8, M), D(100))

    class Public:
        def market(self, symbol):
            return M
        def price(self, symbol):
            return D(100)
        def candles(self, symbol, timeframe="1h", limit=700):
            return [(100 + 3*sin(i/3) + .5, 100 + 3*sin(i/3) - .5,
                     100 + 3*sin(i/3)) for i in range(limit)]

    monkeypatch.setattr(get_settings(), "dashboard_token", SecretStr("tok"))
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_public] = Public
    client, headers = TestClient(app), {"Authorization": "Bearer tok"}

    bt = client.post("/api/backtest", headers=headers,
                     json={"symbol": "BTCUSDT", "capital": 370,
                           "timeframe": "1h", "candles": 700})
    assert bt.status_code == 200
    assert bt.json()["result"]["tested_candles"] == 500

    preview = client.get(f"/api/grids/{grid.id}/ai-rebalance-preview?timeframe=1h",
                         headers=headers)
    assert preview.status_code == 200
    assert preview.json()["recommendation"]["trend_alignment"] in (0, 1, 2, 3)
    queued = client.post(f"/api/grids/{grid.id}/ai-rebalance", headers=headers,
                         json={"timeframe": "4h"})
    assert queued.status_code == 200
    assert db.get(Setting, f"rebalance_tf:{grid.id}").value == "4h"
    assert db.get(Setting, f"force:{grid.id}").value == "1"
    assert client.post("/api/backtest", headers=headers,
                       json={"symbol": "BTC", "capital": 370, "timeframe": "2h"}).status_code == 422
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()
