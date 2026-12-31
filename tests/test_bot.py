from contextlib import nullcontext
from datetime import datetime
from decimal import Decimal as D

import httpx
from cryptography.fernet import Fernet
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import bot
from app.db.models import Base, Credential, Grid
from app.exchange.paper import PaperExchange
from app.execution.engine import sync
from app.strategy.grid import Market
from app.telegram.daily import send_daily
from app.telegram.handlers import MENU, handle


class Public:
    def market(self, symbol):
        return Market(D("0.01"), D("0.000001"), D(1), D("0.001"))

    def price(self, symbol):
        return D(90000)


def chat():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db, state, key = Session(engine), {}, Fernet.generate_key().decode()
    return db, lambda text: handle(text, state, db, Public(), key)


def test_create_and_stop():
    db, say = chat()
    for text in (MENU[1], "btcusdt", "370", "80000", "100000", "10", "نعم"):
        say(text)
    grid = db.scalars(select(Grid)).one()
    assert (grid.symbol, grid.status) == ("BTC/USDT", "active")
    say(f"إيقاف {grid.id}")
    assert grid.status == "stopped"


def test_keys_are_stored_encrypted():
    db, say = chat()
    for text in (MENU[3], "KEY123", "SECRET456", "PASS789"):
        say(text)
    stored = [c.ciphertext for c in db.scalars(select(Credential))]
    assert len(stored) == 3 and not any("SECRET456" in s for s in stored)


def test_auto_bounds():
    db, say = chat()
    Public.candles = lambda self, s: [(91000, 89000, 90000 + (i % 7) * 100) for i in range(100)]
    for text in (MENU[1], "BTC", "370"):
        say(text)
    assert "ADX" in say("تلقائي")
    say("نعم")
    assert db.scalars(select(Grid)).one().status == "active"


def test_report_shows_floating_loss():
    db, say = chat()
    for text in (MENU[1], "BTC", "370", "80000", "100000", "10", "نعم"):
        say(text)
    ex = PaperExchange(D(370), D("0.001"))
    grid = db.scalars(select(Grid)).one()
    sync(db, grid, ex)
    ex.tick(D(85000))
    sync(db, grid, ex)
    Public.price = lambda self, s: D(85000)
    text = say(MENU[6])
    assert "عائم (عملات لم تُبع): -" in text and "محقق: +0.000" in text


def test_daily_report_sent_once():
    db, say = chat()
    for text in (MENU[1], "BTC", "370", "80000", "100000", "10", "نعم"):
        say(text)
    sent, now = [], datetime(2027, 1, 1, 7)
    assert not send_daily(db, Public(), now.replace(hour=3), sent.append)
    assert send_daily(db, Public(), now, sent.append)
    assert not send_daily(db, Public(), now, sent.append)
    assert len(sent) == 1


def test_failed_command_still_gets_a_reply(monkeypatch):
    def boom(*args):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(bot, "handle", boom)
    monkeypatch.setattr(bot, "session", lambda: nullcontext())
    state = {"plan": [1]}

    assert bot.answer({"text": "نعم"}, state, None, None, "1") == bot.FAILED
    assert state == {}


def test_send_retries_a_failed_connection(monkeypatch):
    attempts = []

    def flaky(method, **params):
        attempts.append(method)
        if len(attempts) == 1:
            raise httpx.ConnectError("down")

    monkeypatch.setattr(bot, "call", flaky)
    monkeypatch.setattr(bot.time, "sleep", lambda _: None)
    bot.send(chat_id="1", text="x")

    assert attempts == ["sendMessage", "sendMessage"]
