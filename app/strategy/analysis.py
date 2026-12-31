"""Rule-based market analysis on CLOSED candles (high, low, close). Not machine learning."""
from dataclasses import dataclass
from decimal import Decimal
from math import log
from statistics import fmean, pstdev

from app.strategy.grid import Market, floor_to, plan_grid


def wilder(values, n=14):
    avg = fmean(values[:n])
    out = [avg]
    for v in values[n:]:
        avg = (avg * (n - 1) + v) / n
        out.append(avg)
    return out


def ema(values, n):
    avg, k = values[0], 2 / (n + 1)
    for v in values[1:]:
        avg += k * (v - avg)
    return avg


def indicators(candles):
    if len(candles) < 60:
        raise ValueError("not enough candles")
    highs, lows, closes = zip(*[tuple(map(float, c)) for c in candles])
    tr, plus, minus, gains, losses = [], [], [], [], []
    for i in range(1, len(closes)):
        prev = closes[i - 1]
        tr.append(max(highs[i] - lows[i], abs(highs[i] - prev), abs(lows[i] - prev)))
        up, down = highs[i] - highs[i - 1], lows[i - 1] - lows[i]
        plus.append(up if up > down and up > 0 else 0)
        minus.append(down if down > up and down > 0 else 0)
        gains.append(max(closes[i] - prev, 0))
        losses.append(max(prev - closes[i], 0))
    atr, p, m = wilder(tr), wilder(plus), wilder(minus)
    dx = [abs(a - b) / (a + b) * 100 if a + b else 0 for a, b in zip(p, m)]
    g, lo = wilder(gains)[-1], wilder(losses)[-1]
    mid, dev = fmean(closes[-20:]), pstdev(closes[-20:])
    return {
        "price": closes[-1], "atr": atr[-1], "adx": wilder(dx)[-1],
        "rsi": 100 * g / (g + lo) if g + lo else 50.0,
        "bb_low": mid - 2 * dev, "bb_up": mid + 2 * dev,
        "ema_fast": ema(closes, 20), "ema_slow": ema(closes, 50),
    }


@dataclass(frozen=True)
class Suggestion:
    lower: Decimal
    upper: Decimal
    levels: int
    regime: str
    adx: float
    rsi: float


def suggest(candles, capital: Decimal, market: Market,
            allow_downtrend=False) -> Suggestion:
    i = indicators(candles)
    if i["adx"] <= 25:
        regime = "ranging"
    else:
        regime = "uptrend" if i["ema_fast"] > i["ema_slow"] else "downtrend"
    if regime == "downtrend" and not allow_downtrend:
        raise ValueError("strong downtrend: a new spot grid is not advised now")
    price, atr = i["price"], i["atr"]
    low = min(i["bb_low"], price - 6 * atr)
    high = max(i["bb_up"], price + 6 * atr)
    if low <= 0:
        raise ValueError("volatility too high")
    lower = floor_to(Decimal(str(low)), market.price_step)
    upper = floor_to(Decimal(str(high)), market.price_step)
    step = max(atr / price, float(market.fee_rate) * 4)
    for n in range(min(int(log(high / low) / log(1 + step)), 20), 1, -1):
        try:
            plan_grid(capital, lower, upper, n, market)
        except ValueError:
            continue
        return Suggestion(lower, upper, n, regime, i["adx"], i["rsi"])
    raise ValueError("capital too small for a profitable grid")
