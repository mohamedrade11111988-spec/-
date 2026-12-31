"""Bitget Spot adapter over CCXT. Live orders are blocked unless explicitly allowed."""
from decimal import Decimal

import ccxt

from app.exchange.base import OrderState
from app.strategy.grid import Market


class BitgetSpot:
    def __init__(self, key="", secret="", passphrase="", allow_live=False, client=None):
        self.allow_live = allow_live
        self.client = client or ccxt.bitget({
            "apiKey": key, "secret": secret, "password": passphrase,
            "enableRateLimit": True, "options": {"defaultType": "spot"},
        })

    def market(self, symbol: str) -> Market:
        m = self.client.load_markets()[symbol]
        if not m.get("spot") or m.get("active") is False:
            raise ValueError("not an active spot market")

        def step(v):  # CCXT Bitget uses tick-size precision
            return Decimal(str(v))

        return Market(step(m["precision"]["price"]), step(m["precision"]["amount"]),
                      Decimal(str(m["limits"]["cost"]["min"] or 1)), Decimal(str(m["taker"])))

    def price(self, symbol) -> Decimal:
        return Decimal(str(self.client.fetch_ticker(symbol)["last"]))

    def find(self, symbol, cid):
        try:
            o = self.client.fetch_order(None, symbol, {"clientOrderId": cid})
        except ccxt.OrderNotFound:
            return None
        status = {"closed": "filled", "canceled": "canceled"}.get(o["status"], "open")
        return OrderState(status, Decimal(str(o.get("filled") or 0)))

    def create_limit(self, symbol, side, qty, price, cid):
        if not self.allow_live:
            raise PermissionError("live trading is not enabled")
        self.client.create_order(symbol, "limit", side, float(qty), float(price),
                                 {"clientOrderId": cid, "timeInForce": "GTC"})

    def cancel(self, symbol, cid):
        self.client.cancel_order(None, symbol, {"clientOrderId": cid})

    def candles(self, symbol, timeframe="1h", limit=200):
        rows = self.client.fetch_ohlcv(symbol, timeframe, limit=limit)
        return [(r[2], r[3], r[4]) for r in rows[:-1]]  # drop the unfinished candle

    def ohlcv(self, symbol, timeframe="15m", limit=240):
        """Return timestamped OHLCV bars for the dashboard chart."""
        rows = self.client.fetch_ohlcv(symbol, timeframe, limit=limit)
        return [{
            "time": int(row[0] // 1000),
            "open": float(row[1]),
            "high": float(row[2]),
            "low": float(row[3]),
            "close": float(row[4]),
            "volume": float(row[5] or 0),
        } for row in rows]
