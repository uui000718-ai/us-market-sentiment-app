"""Non-overlapping QQQ event studies. No synthetic reconstructions of the live score."""
from datetime import datetime, time
from statistics import mean, median

from app import EASTERN, CLOSE_DATA_READY
from dip_strategy import VERSION, evaluate, rsi6

HORIZONS = (5, 20, 60, 120)


def outcome(bars, index, days):
    """Enter at next adjusted open. Only use complete holding periods."""
    end = index + days
    if end >= len(bars):
        return None
    entry = bars[index + 1][1]
    price = bars[end][2]
    buy = price / entry - 1
    worst = min(0, min(bar[2] for bar in bars[index+1:end+1]) / entry - 1)
    weekly = mean(price / bars[j][1] - 1 for j in range(index + 1, end + 1, 5))
    return buy * 100, worst * 100, weekly * 100


def summary(rows):
    if not rows:
        return {"n": 0}
    gains, lows, weekly = zip(*rows)
    def pct(items):
        return round(100 * mean(items), 2)
    return {
        "n": len(gains), "win": pct(x > 0 for x in gains),
        "avg": round(mean(gains), 2), "median": round(median(gains), 2),
        "loss5": pct(x <= -5 + 1e-9 for x in lows),
        "loss10": pct(x <= -10 + 1e-9 for x in lows),
        "worst": round(min(lows), 2),
        "dca": round(mean(weekly), 2),
        "excess": round(mean(gains) - mean(weekly), 2),
    }


def spaced(indices, days):
    last = -days
    for i in indices:
        if i - last >= days:
            yield i
            last = i


def historical(bars, volatility):
    prices = [row[2] for row in bars]
    rsi = rsi6(prices)
    vix = [volatility.get(row[0]) for row in bars]
    signals = {}
    tested = skipped = 0
    previous = None
    for i in range(251, len(bars)):
        decision = evaluate(prices, rsi, vix, i)
        if decision["score"] is None:
            skipped += 1
            previous = None
            continue
        tested += 1
        if decision["eligible"] and previous is False:
            signals[i] = decision["score"]
        previous = decision["eligible"]
    if tested < 0.95 * (len(bars) - 251):
        raise ValueError("Incomplete VIX history")
    crossings = [i for i in range(252, len(bars)) if round(rsi[i],2) < 30 <= round(rsi[i-1],2)]
    extreme = [i for i in range(252, len(bars)) if round(rsi[i],2) <= 20 < round(rsi[i-1],2)]
    result = {}
    for days in HORIZONS:
        rows = {key: [] for key in ("v2", "standard", "high", "early", "late", "deep", "rsi", "above", "below", "extreme")}
        for i in spaced(signals, days):
            out = outcome(bars, i, days)
            if out:
                rows["v2"].append(out)
                rows["high" if signals[i] >= 80 else "standard"].append(out)
                rows["early" if bars[i][0] < "2013-01-01" else "late"].append(out)
                if prices[i] <= 0.9 * max(prices[i-251:i+1]):
                    rows["deep"].append(out)
        for i in spaced(crossings, days):
            out = outcome(bars, i, days)
            if out:
                rows["rsi"].append(out)
                above = prices[i] >= mean(prices[i-199:i+1])
                rows["above" if above else "below"].append(out)
        rows["extreme"] = [out for i in spaced(extreme, days) if (out := outcome(bars, i, days))]
        result[days] = {key: summary(group) for key, group in rows.items()}
    return result, {"start": bars[251][0], "tested": tested, "skipped": skipped,
                    "count": len(signals), "recent": [bars[i][0] for i in list(signals)[-5:]][::-1]}


def track(bars, events):
    by_day = {row[0]: i for i, row in enumerate(bars)}
    live = {d: {"all": [], "regular": [], "strong": [], "legacy": []} for d in HORIZONS}
    details = {}
    for event in events:
        day = event["market_date"]
        i = by_day.get(day)
        if i is None:
            details[day] = {"status": "非交易日或缺少行情", "returns": {}}
            continue
        status = ""
        try:
            stamp = datetime.fromisoformat(event["recorded_at"])
            if not stamp.tzinfo:
                raise ValueError
            stamp = stamp.astimezone(EASTERN)
            if (stamp.date().isoformat(), stamp.time()) < (day, CLOSE_DATA_READY):
                status = "收盘确认前已记录"
            elif i+1 < len(bars) and (stamp.date().isoformat(), stamp.time()) >= (bars[i+1][0], time(9, 30)):
                status = "记录晚于入场时点"
        except (KeyError, ValueError, TypeError):
            status = "时间缺失"
        score = event.get("decision_score")
        new = event.get("version") == VERSION
        if not isinstance(score, (float, int)) or score < (60 if new else 20):
            status = "评分缺失或无效"
        entry = bars[i+1][0] if i+1 < len(bars) else None
        info = {"status": status, "entry": entry, "returns": {}, "elapsed": len(bars)-1-i}
        for days in HORIZONS:
            row = outcome(bars, i, days)
            if row:
                info["returns"][days] = {"gain": round(row[0], 2), "low": round(row[1], 2)}
                if not status and new:
                    live[days]["all"].append(row)
                    live[days]["strong" if score >= 80 else "regular"].append(row)
                elif not status:
                    live[days]["legacy"].append(row)
        details[day] = info
    return details, {d: {k: summary(v) for k, v in grouped.items()} for d, grouped in live.items()}
