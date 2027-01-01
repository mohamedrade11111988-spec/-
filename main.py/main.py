"""Backtest: Zeiierman profile S/R levels + fixed entry/exit rules, Bitget spot, buy only.
Python standard library only. Places no orders and needs no API keys.
Indicator logic (c) Zeiierman, CC BY-NC-SA 4.0 (non-commercial), ported to Python."""
import json, math, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor

COINS = ("BTC ETH SOL XRP ADA TIA WLD NEAR STX ENA ICP APT FET HYPE LINK AVAX "
         "SUI HBAR ARB QNT TAO INJ ZRO ALGO LIT").split()
DAYS, WARMUP = 365, 15
TIMEFRAMES = (5, 15)                      # minutes
FEE, SLIP = 0.001, 0.0005                 # per side
MIN_SCORE, STOP_ATR, MIN_RR, MAX_HOLD = 60, 0.5, 1.5, 24
RISK, MAX_OPEN = 0.01, 3

# indicator defaults
LOOKBACK, ROWS, SWING, SEARCH_ATR, NODE_MIN, EVID_MIN = 600, 72, 5, 1.2, 0.08, 0.22
PULL, SCORE_MIN, MAX_LEVELS, MERGE_ATR, BREAK_ATR = 0.85, 30, 20, 0.16, 0.10

NOW = int(time.time() // 300 * 300)
START = NOW - DAYS * 86400
SPLIT = START + DAYS * 86400 * 2 // 3     # 8 months / 4 months
_lock, _next = threading.Lock(), [0.0]


def get(url):
    for attempt in range(6):
        with _lock:                       # about 10 requests per second in total
            wait = _next[0] - time.time()
            if wait > 0:
                time.sleep(wait)
            _next[0] = time.time() + 0.1
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "backtest"})
            with urllib.request.urlopen(req, timeout=20) as r:
                return json.load(r)["data"]
        except Exception as e:
            err = e
            time.sleep(2 ** attempt)
    raise RuntimeError(err)


def fetch(coin):
    """5-minute candles [ts_sec, o, h, l, c, base_volume], oldest first."""
    rows, end, first = {}, NOW * 1000, (START - WARMUP * 86400) * 1000
    try:
        while end > first:
            data = get("https://api.bitget.com/api/v2/spot/market/history-candles"
                       f"?symbol={coin}USDT&granularity=5min&endTime={end}&limit=200")
            if not data:
                break
            for d in data:
                ts = int(d[0]) // 1000
                if ts + 300 <= NOW:
                    rows[ts] = [ts] + [float(x) for x in d[1:6]]
            oldest = min(int(d[0]) for d in data)
            if oldest >= end:
                break
            end = oldest
    except Exception as e:
        print(f"{coin}: download failed ({e}), skipped", flush=True)
        return coin, []
    bars = [rows[k] for k in sorted(rows)]
    if bars:
        print(f"{coin}: {(bars[-1][0] - bars[0][0]) / 86400:.0f} days downloaded", flush=True)
    else:
        print(f"{coin}: no data on Bitget spot, skipped", flush=True)
    return coin, bars


def resample(bars, minutes):
    sec, out = minutes * 60, []
    for ts, o, h, l, c, v in bars:
        key = ts - ts % sec
        if out and out[-1][0] == key:
            b = out[-1]
            b[2], b[3], b[4], b[5] = max(b[2], h), min(b[3], l), c, b[5] + v
        else:
            out.append([key, o, h, l, c, v])
    return out


def btc_filter(bars):
    """hour start -> True if that closed 1h candle is above EMA200."""
    ema, out = None, {}
    for ts, o, h, l, c, v in resample(bars, 60):
        ema = c if ema is None else ema + (c - ema) * 2 / 201
        out[ts] = c > ema
    return out


def clip(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def evaluate(B, avg_vol, atr, i, supp):
    """Level from the pivot at bar i-SWING, using nothing after bar i."""
    p = i - SWING
    window = B[max(0, p - LOOKBACK + 1):p + 1]
    lo = min(b[3] for b in window)
    hi = max(b[2] for b in window)
    step = max(hi - lo, 1e-12) / ROWS
    tot, buy = [0.0] * ROWS, [0.0] * ROWS
    for _, o, h, l, c, v in window:
        r = h - l
        bf = clip((c - l) / r) if r > 0 else 0.5
        r0 = max(0, min(ROWS - 1, int((l - lo) / step)))
        r1 = max(0, min(ROWS - 1, int((h - lo) / step)))
        for j in range(r0, r1 + 1):
            if r > 0:
                rl = lo + j * step
                av = v * max(0.0, min(h, rl + step) - max(l, rl)) / r
            else:
                av = v
            tot[j] += av
            buy[j] += av * bf

    raw = B[p][3] if supp else B[p][2]
    atr_p = max(atr[p], 1e-12)
    mx = max(max(tot), 1e-7)
    rad = max(atr_p * SEARCH_ATR, step * 2)
    node, evid, strength = raw, -1.0, 0.0
    for r in range(ROWS):
        price = lo + (r + 0.5) * step
        d = abs(price - raw)
        if d > rad:
            continue
        rv = tot[r]
        left = tot[r - 1] if r > 0 else rv
        right = tot[r + 1] if r < ROWS - 1 else rv
        peak = clip((rv / max((left + right) * 0.5, mx * 0.01) - 0.85) / 0.65)
        share = clip(buy[r] / rv) if rv > 0 else 0.5
        e = (0.5 * rv / mx + 0.2 * peak + 0.2 * (share if supp else 1 - share)
             + 0.1 * (1 - d / rad))
        if e > evid:
            node, evid, strength = price, e, rv / mx
    evid = max(evid, 0.0)
    if strength < NODE_MIN or evid < EVID_MIN:
        return None

    _, o, h, l, c, v = B[p]
    base = avg_vol[p] or v
    vol_sc = clip(((v / base if base > 0 else 1.0) - 0.8) / 1.4)
    wick = min(o, c) - l if supp else h - max(o, c)
    wick_sc = clip(wick / max(h - l, 1e-12) / 0.5)
    absorb = 0.0
    for k in range(p - 3, p + 4):
        _, ko, kh, kl, kc, kv = B[k]
        kbase = avg_vol[k] or kv
        small = clip((0.4 - abs(kc - ko) / max(kh - kl, 1e-12)) / 0.4)
        big = clip(((kv / kbase if kbase > 0 else 1.0) - 1.0) / 0.5)
        absorb = max(absorb, math.sqrt(small * big))
    score = 100 * (0.5 * evid + 0.2 * absorb + 0.15 * vol_sc + 0.15 * wick_sc)
    if score < SCORE_MIN:
        return None
    price = raw + (node - raw) * PULL * clip(evid / 0.65)
    return [price, score, supp, i]        # i = the bar at which the level became known


def signals(coin, B, tf, btc):
    n = len(B)
    atr, avg_vol, trs, vsum = [0.0] * n, [0.0] * n, 0.0, 0.0
    for i, (_, o, h, l, c, v) in enumerate(B):
        tr = h - l if i == 0 else max(h - l, abs(h - B[i-1][4]), abs(l - B[i-1][4]))
        if i < 14:
            trs += tr
            atr[i] = trs / (i + 1)
        else:
            atr[i] = (atr[i-1] * 13 + tr) / 14
        vsum += v - (B[i-40][5] if i >= 40 else 0)
        avg_vol[i] = vsum / min(i + 1, 40)

    levels, out = [], []
    for i in range(40 + SWING * 2 + 6, n):
        ts, o, h, l, c, v = B[i]
        p = i - SWING
        for supp, col in ((True, 3), (False, 2)):
            x = B[p][col]
            left = [B[k][col] for k in range(p - SWING, p)]
            right = [B[k][col] for k in range(p + 1, i + 1)]
            pivot = (x <= min(left) and x < min(right)) if supp else (x >= max(left) and x > max(right))
            if not pivot:
                continue
            new = evaluate(B, avg_vol, atr, i, supp)
            if not new:
                continue
            tol = atr[p] * MERGE_ATR
            near = [lv for lv in levels if lv[2] == supp and abs(lv[0] - new[0]) <= tol]
            if not near:
                levels.append(new)
            else:
                old = min(near, key=lambda lv: abs(lv[0] - new[0]))
                if new[1] > old[1]:
                    old[:] = new
        buf = atr[i] * BREAK_ATR
        levels = [lv for lv in levels
                  if not (c < lv[0] - buf if lv[2] else c > lv[0] + buf)]
        while len(levels) > MAX_LEVELS:
            levels.remove(min(levels, key=lambda lv: lv[1]))

        close_time = ts + tf * 60
        if close_time < START or c <= o:
            continue
        if not btc.get(close_time - close_time % 3600 - 3600, False):
            continue
        touched = [lv for lv in levels if lv[2] and lv[3] < i and lv[1] >= MIN_SCORE
                   and l <= lv[0] + 0.1 * atr[i] and c > lv[0]]
        above = [lv[0] for lv in levels if not lv[2] and lv[0] > c]
        if not touched or not above:
            continue
        sup = max(touched, key=lambda lv: lv[1])
        stop, target = sup[0] - STOP_ATR * atr[i], min(above)
        if c <= stop or (target - c) / (c - stop) < MIN_RR:
            continue

        exit_price = None
        for j in range(i + 1, min(i + 1 + MAX_HOLD, n)):
            if B[j][3] <= stop:           # stop is checked first (conservative)
                exit_price = min(B[j][1], stop)
            elif B[j][2] >= target:
                exit_price = target
            elif j == i + MAX_HOLD:
                exit_price = B[j][4]
            if exit_price is not None:
                break
        if exit_price is None:            # still open at the end of the data
            continue
        buy_at, sell_at = c * (1 + SLIP), exit_price * (1 - SLIP)
        out.append({"coin": coin, "in": close_time, "out": B[j][0] + tf * 60,
                    "score": sup[1], "gross": exit_price / c - 1,
                    "net": sell_at / buy_at * (1 - FEE) ** 2 - 1,
                    "risk": (c - stop) / c + 2 * (FEE + SLIP)})
    return out


def portfolio(cands):
    taken, open_trades = [], []
    for t in sorted(cands, key=lambda t: (t["in"], -t["score"])):
        open_trades = [x for x in open_trades if x["out"] > t["in"]]
        if len(open_trades) >= MAX_OPEN or any(x["coin"] == t["coin"] for x in open_trades):
            continue
        t["size"] = min(RISK / t["risk"], 1 / MAX_OPEN)   # spot: no leverage
        open_trades.append(t)
        taken.append(t)
    return taken


def report(name, trades):
    if not trades:
        print(f"{name}: no trades")
        return
    wins = sum(t["net"] for t in trades if t["net"] > 0)
    losses = -sum(t["net"] for t in trades if t["net"] <= 0)
    equity = peak = 1.0
    drawdown = 0.0
    for t in sorted(trades, key=lambda t: t["out"]):
        equity *= 1 + t["size"] * t["net"]
        peak = max(peak, equity)
        drawdown = max(drawdown, 1 - equity / peak)
    k = len(trades)
    print(f"{name}: trades={k} win={100 * sum(t['net'] > 0 for t in trades) / k:.1f}% "
          f"avg_before_costs={100 * sum(t['gross'] for t in trades) / k:+.3f}% "
          f"avg_after_costs={100 * sum(t['net'] for t in trades) / k:+.3f}% "
          f"profit_factor={wins / losses if losses else float('inf'):.2f} "
          f"account={100 * (equity - 1):+.1f}% max_drawdown={100 * drawdown:.1f}%")


def main():
    print(f"Downloading {len(COINS)} coins, please wait...", flush=True)
    with ThreadPoolExecutor(6) as pool:
        data = dict(pool.map(fetch, COINS))
    if not data["BTC"]:
        raise SystemExit("No BTC data, cannot run.")
    btc = btc_filter(data["BTC"])
    summary = {}
    for tf in TIMEFRAMES:
        cands = []
        for coin, bars in data.items():
            if bars:
                cands += signals(coin, bars if tf == 5 else resample(bars, tf), tf, btc)
                print(f"tested {coin} {tf}m", flush=True)
        summary[tf] = portfolio(cands)
    print("\n========== RESULTS (copy from here) ==========")
    for tf, trades in summary.items():
        print(f"\n--- {tf} minutes ---")
        report("ALL  (12m)", trades)
        report("TRAIN (8m)", [t for t in trades if t["in"] < SPLIT])
        report("TEST  (4m)", [t for t in trades if t["in"] >= SPLIT])
        per = {}
        for t in trades:
            if t["in"] >= SPLIT:
                per[t["coin"]] = per.get(t["coin"], 0) + t["size"] * t["net"]
        print("TEST by coin: " + " ".join(
            f"{c}={100 * v:+.1f}" for c, v in sorted(per.items(), key=lambda x: -x[1])))
    print("========== END ==========", flush=True)


if __name__ == "__main__":
    main()
