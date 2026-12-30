"""Deterministic, fee-aware geometric grid planner. All money math uses Decimal."""
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal

D = Decimal


@dataclass(frozen=True)
class Market:
    price_step: Decimal
    qty_step: Decimal
    min_notional: Decimal
    fee_rate: Decimal


@dataclass(frozen=True)
class Cell:
    buy_price: Decimal
    sell_price: Decimal
    buy_qty: Decimal
    sell_qty: Decimal
    net_profit: Decimal


def floor_to(value: Decimal, step: Decimal) -> Decimal:
    return (value / step).to_integral_value(rounding=ROUND_DOWN) * step


def plan_grid(capital: D, lower: D, upper: D, cells: int, market: Market,
              reserve: D = D("0.10"), min_profit_rate: D = D("0.001")) -> list[Cell]:
    if not (capital > 0 and 0 < lower < upper and cells >= 2 and 0 <= reserve < 1):
        raise ValueError("invalid grid parameters")
    ratio = (upper / lower) ** (D(1) / D(cells))
    prices = [floor_to(lower * ratio**i, market.price_step) for i in range(cells + 1)]
    if len(set(prices)) != len(prices):
        raise ValueError("levels collapse at this price precision")
    budget = capital * (1 - reserve) / cells
    plan = []
    for buy, sell in zip(prices, prices[1:]):
        qty = floor_to(budget / buy, market.qty_step)
        # Spot buy fee is taken from the base coin, so less is available to sell.
        sell_qty = floor_to(qty * (1 - market.fee_rate), market.qty_step)
        if min(qty * buy, sell_qty * sell) < market.min_notional:
            raise ValueError("order below exchange minimum notional")
        cost = qty * buy
        # Unsold base dust is deliberately not counted as profit.
        profit = sell_qty * sell * (1 - market.fee_rate) - cost
        if profit < cost * min_profit_rate:
            raise ValueError("cycle profit does not cover fees; use fewer levels")
        plan.append(Cell(buy, sell, qty, sell_qty, profit))
    return plan
