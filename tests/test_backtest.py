from decimal import Decimal as D
from math import sin

import pytest
from test_bot import Public

from app.strategy.backtest import backtest
from app.telegram.handlers import handle


def candles(fn, n=600):
    return [(fn(i) * 1.005, fn(i) * 0.995, fn(i)) for i in range(n)]


def test_ranging_market_completes_cycles():
    r = backtest(candles(lambda i: 100 + 3 * sin(i / 3)), D(370), Public().market(""))
    assert r["cycles"] > 0 and r["profit"] > 0 and not r["stopped"]


def test_crash_after_warmup_shows_loss():
    fall = candles(lambda i: 100 + 3 * sin(i / 3) if i < 200 else max(100 - (i - 200) * 0.3, 50))
    r = backtest(fall, D(370), Public().market(""))
    assert r["profit"] < 0 and r["stopped"]


def test_short_history_and_bot_command():
    with pytest.raises(ValueError):
        backtest(candles(lambda i: 100, 100), D(370), Public().market(""))
    public = Public()
    public.candles = lambda s, tf, limit: candles(lambda i: 100 + 3 * sin(i / 3))
    assert "النتيجة" in handle("اختبار BTC 370", {}, None, public, None)


def test_downtrend_start_is_simulated_and_flagged():
    public = Public()
    public.candles = lambda s, tf, limit: candles(lambda i: 400 - i * 0.4)
    text = handle("اختبار BTC 370", {}, None, public, None)
    assert "النتيجة" in text and "هبوط قوي" in text
