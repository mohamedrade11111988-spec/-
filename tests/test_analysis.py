from decimal import Decimal as D
from math import sin

import pytest

from app.strategy.analysis import indicators, suggest
from app.strategy.grid import Market

M = Market(D("0.01"), D("0.000001"), D(1), D("0.001"))


def candles(fn):
    return [(fn(i) * 1.005, fn(i) * 0.995, fn(i)) for i in range(200)]


def test_range_market_gets_a_grid():
    s = suggest(candles(lambda i: 100 + 3 * sin(i / 3)), D(370), M)
    assert s.lower < 100 < s.upper and 2 <= s.levels <= 20


def test_downtrend_is_refused():
    with pytest.raises(ValueError, match="downtrend"):
        suggest(candles(lambda i: 300 - i), D(370), M)


def test_indicator_bounds():
    i = indicators(candles(lambda i: 100 + i))
    assert i["rsi"] == 100 and i["adx"] > 25 and i["atr"] > 0
