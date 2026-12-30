"""In-memory simulator. Fills a limit order fully when the price crosses it."""
from decimal import Decimal

from app.exchange.base import OrderState


class PaperExchange:
    def __init__(self, quote: Decimal, fee: Decimal):
        self.quote, self.base, self.fee = quote, Decimal(0), fee
        self.orders: dict[str, dict] = {}

    def find(self, symbol, cid):
        o = self.orders.get(cid)
        return o and OrderState(o["status"], o["filled"])

    def create_limit(self, symbol, side, qty, price, cid):
        if cid in self.orders:
            raise ValueError("duplicate client order id")
        need, have = (qty * price, self.quote) if side == "buy" else (qty, self.base)
        if need > have:
            raise ValueError("insufficient balance")
        if side == "buy":
            self.quote -= need
        else:
            self.base -= need
        self.orders[cid] = dict(side=side, qty=qty, price=price, status="open", filled=Decimal(0))

    def tick(self, price: Decimal):
        for o in self.orders.values():
            buy = o["side"] == "buy"
            if o["status"] == "open" and (price <= o["price"] if buy else price >= o["price"]):
                o["status"], o["filled"] = "filled", o["qty"]
                if buy:
                    self.base += o["qty"] * (1 - self.fee)
                else:
                    self.quote += o["qty"] * o["price"] * (1 - self.fee)

    def equity(self, price: Decimal) -> Decimal:
        """Cash plus coins at market, including amounts reserved by open orders."""
        total = self.quote + self.base * price
        for o in self.orders.values():
            if o["status"] == "open":
                total += o["qty"] * (o["price"] if o["side"] == "buy" else price)
        return total

    def cancel(self, symbol, cid):
        o = self.orders[cid]
        if o["status"] == "open":
            o["status"] = "canceled"
            if o["side"] == "buy":
                self.quote += o["qty"] * o["price"]
            else:
                self.base += o["qty"]

    def restore(self, rows):
        """Rebuild balances and open orders from persisted rows after a restart."""
        for r in rows:
            if r.status == "pending":
                continue
            buy = r.side == "buy"
            done = r.filled if r.status != "open" else Decimal(0)
            if buy:
                self.quote -= (r.qty if r.status == "open" else done) * r.price
                self.base += done * (1 - self.fee)
            else:
                self.base -= r.qty if r.status == "open" else done
                self.quote += done * r.price * (1 - self.fee)
            self.orders[r.client_order_id] = dict(
                side=r.side, qty=r.qty, price=r.price, status=r.status, filled=r.filled)
