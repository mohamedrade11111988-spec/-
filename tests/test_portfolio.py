from decimal import Decimal as D
from math import sin

from sqlalchemy import select
from test_bot import Public, chat

from app.db.models import Grid
from app.strategy.portfolio import DEFAULT_COINS, allocate
from app.telegram.group import BUTTON


def candles(k):
    closes = [100 + 3 * sin(i / 2 + k) for i in range(200)]
    return [(p * 1.005, p * 0.995, p) for p in closes]


def test_ten_coins_within_capital_and_cap():
    market = Public().market("")
    data = {f"{c}/USDT": (candles(k), market) for k, c in enumerate(DEFAULT_COINS)}
    result, _ = allocate(D(1000), data)
    assert len(result) == 10
    assert sum(a.capital for a in result) <= D(900)
    assert max(a.capital for a in result) <= D(225)


def test_tiny_capital_skips_coins():
    data = {f"{c}/USDT": (candles(k), Public().market("")) for k, c in enumerate(DEFAULT_COINS)}
    result, skipped = allocate(D(15), data)
    assert skipped and len(result) < 10


def test_bot_creates_and_stops_group():
    db, say = chat()
    Public.candles = lambda self, s: candles(len(s))
    Public.price = lambda self, s: D(100)
    for text in (BUTTON, "1000", "BTC ETH SOL XRP", "نعم"):
        say(text)
    grids = db.scalars(select(Grid)).all()
    assert len(grids) == 4
    say("إيقاف المجموعة 1")
    assert {g.status for g in grids} == {"stopped"}
