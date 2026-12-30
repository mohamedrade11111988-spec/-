"""Capital allocation: calmer, ranging and less correlated coins get more."""
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal
from statistics import StatisticsError, correlation

from app.strategy.analysis import indicators, suggest
from app.strategy.grid import plan_grid

DEFAULT_COINS = "BTC ETH SOL XRP BNB ADA DOGE LINK AVAX DOT".split()
RESERVE, MAX_PER_COIN = Decimal("0.10"), Decimal("0.25")


@dataclass
class Allocation:
    symbol: str
    capital: Decimal
    lower: Decimal
    upper: Decimal
    plan: list


def _returns(candles):
    closes = [float(c[2]) for c in candles]
    return [b / a - 1 for a, b in zip(closes, closes[1:])]


def _scores(data):
    scores = {}
    for symbol, (candles, _) in data.items():
        i = indicators(candles)
        corr = []
        for other, (theirs, _) in data.items():
            if other != symbol:
                a, b = _returns(candles), _returns(theirs)
                n = min(len(a), len(b))
                try:
                    corr.append(max(correlation(a[-n:], b[-n:]), 0))
                except StatisticsError:
                    corr.append(0)
        avg = sum(corr) / len(corr) if corr else 0
        trend = 1 if i["adx"] <= 25 else 0.7
        scores[symbol] = i["price"] / max(i["atr"], 1e-12) * trend * (1 - 0.5 * avg)
    return scores


def allocate(total: Decimal, data: dict):
    """data: symbol -> (candles, market). Returns (allocations, skipped reasons)."""
    if not 0 < len(data) <= 10:
        raise ValueError("choose 1 to 10 coins")
    data, skipped = dict(data), {}
    while data:
        scores = _scores(data)
        weight_sum = sum(scores.values())
        result, failed = [], {}
        for symbol, (candles, market) in data.items():
            share = min(Decimal(str(scores[symbol] / weight_sum)), MAX_PER_COIN)
            capital = (total * (1 - RESERVE) * share).quantize(Decimal("0.01"), ROUND_DOWN)
            try:
                s = suggest(candles, capital, market)
                plan = plan_grid(capital, s.lower, s.upper, s.levels, market)
                result.append(Allocation(symbol, capital, s.lower, s.upper, plan))
            except ValueError as exc:
                failed[symbol] = str(exc)
        if not failed:
            return result, skipped
        worst = min(failed, key=scores.get)  # drop one, then redistribute
        skipped[worst] = failed[worst]
        del data[worst]
    return [], skipped
