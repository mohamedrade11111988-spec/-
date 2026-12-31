from math import sin

from sqlalchemy import select
from test_bot import D, Public, chat

from app.db.models import Grid, Order
from app.db.settings import get
from app.telegram.handlers import MENU
from app.telegram.panel import grid_list, press
from app.worker import run_grid


def test_panel_stop_run_and_end():
    db, say = chat()
    for text in (MENU[1], "BTC", "370", "80000", "100000", "10", "نعم"):
        say(text)
    grid, public = db.scalars(select(Grid)).one(), Public()
    public.price = lambda s: D(90000)
    assert grid_list(db)[1][0][0][1] == f"g:{grid.id}"
    run_grid(db, grid, public)
    press(f"stop:{grid.id}", db, public)
    assert grid.status == "stopped"
    press(f"run:{grid.id}", db, public)
    assert grid.status == "active"
    assert "متأكد" in press(f"end:{grid.id}", db, public)[0] and grid.status == "active"
    press(f"end!:{grid.id}", db, public)
    run_grid(db, grid, public)
    assert grid.status == "retiring"
    assert not db.scalars(select(Order).where(
        Order.side == "buy", Order.status.in_(["open", "pending"]))).all()


def test_risk_settings_summary_and_forced_rebalance():
    db, say = chat()
    for text in (MENU[1], "BTC", "370", "80000", "100000", "10", "نعم"):
        say(text)
    grid, public = db.scalars(select(Grid)).one(), Public()
    public.price = lambda s: D(90000)
    public.candles = lambda s: [(p * 1.005, p * 0.995, p) for p in
                                (90000 + 1800 * sin(i / 2) for i in range(200))]
    press("loss:5", db, public)
    press("loss:99", db, public)
    assert get(db, "loss") == "5"
    assert "شبكات نشطة: 1" in say("🏠 الملخص")
    run_grid(db, grid, public)
    press(f"move:{grid.id}", db, public)
    run_grid(db, grid, public)
    assert grid.status == "retiring"
    assert len(db.scalars(select(Grid)).all()) == 2


def test_edit_bounds_creates_successor():
    db, say = chat()
    for text in (MENU[1], "BTC", "370", "80000", "100000", "10", "نعم"):
        say(text)
    grid, public = db.scalars(select(Grid)).one(), Public()
    public.price, public.candles = lambda s: D(90000), lambda s: []
    run_grid(db, grid, public)
    assert "الصيغة" in say(f"تعديل {grid.id} x 1 2")
    assert "لا يمكن" in say(f"تعديل {grid.id} 80000 100000 90")
    assert "سيُطبق" in say(f"تعديل {grid.id} 85000 95000 6")
    run_grid(db, grid, public)
    new = db.scalars(select(Grid).where(Grid.id != grid.id)).one()
    assert (new.lower, new.upper, grid.status) == (D(85000), D(95000), "retiring")
