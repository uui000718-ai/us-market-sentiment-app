"""Market Pulse v2: fixed, close-only rules shared by the daily report and event study."""
from datetime import date, timedelta
from math import isfinite

VERSION = "dip-v2"
WEIGHTS = {"drop": 25, "oversold": 25, "fear": 25, "trend": 10, "repair": 15}


def rsi6(prices):
    result = [None] * min(6, len(prices))
    up = down = 0.0
    for i, (before, after) in enumerate(zip(prices, prices[1:]), 1):
        change = after - before
        up = (up * 5 if i > 6 else up) + max(0, change)
        down = (down * 5 if i > 6 else down) + max(0, -change)
        if i >= 6:
            up, down = up / 6, down / 6
            result.append(100 * up / (up + down) if up + down else 50.0)
    return result


def closed_day(day):
    """US equities regular closures since 1999. Conservatively wait until 16:30 even on half days."""
    if day.weekday() > 4:
        return True
    y = day.year
    if date(2001, 9, 11) <= day <= date(2001, 9, 14) or day.isoformat() in {
        "2004-06-11", "2007-01-02", "2012-10-29", "2012-10-30", "2018-12-05", "2025-01-09"
    }:
        return True
    def observed(m, d):
        holiday = date(y, m, d)
        return holiday + timedelta(days={5: -1, 6: 1}.get(holiday.weekday(), 0))
    # Gregorian Easter, Meeus/Jones/Butcher.
    a, b, c = y % 19, y // 100, y % 100
    h = (19*a + b - b//4 - (b-(b+8)//25+1)//3 + 15) % 30
    k = (32 + 2*(b%4) + 2*(c//4) - h - c%4) % 7
    p = h + k - 7*((a + 11*h + 22*k)//451) + 114
    friday = date(y, p//31, p%31+1) - timedelta(days=2)
    monday = day.weekday() == 0
    return (day in (date(y, 1, 1), friday, observed(7, 4), observed(12, 25))
            or (monday and ((day.month == 1 and day.day == 2)
                            or (day.month in (1, 2) and 15 <= day.day <= 21)
                            or (day.month == 5 and day.day >= 25)
                            or (day.month == 9 and day.day <= 7)))
            or (day.weekday() == 3 and day.month == 11 and 22 <= day.day <= 28)
            or (y >= 2022 and day == observed(6, 19)))


def latest_session(day):
    while closed_day(day):
        day -= timedelta(days=1)
    return day.isoformat()


def unavailable(reason):
    return {"version": VERSION, "score": None, "recommendation": "数据不足", "eligible": False,
            "parts": [], "weights": WEIGHTS, "triggers": [], "suppressed_signals": [reason],
            "available_indicators": 0, "total_indicators": len(WEIGHTS)}


def evaluate(closes, rsis, vix, i):
    """Inputs aligned to QQQ sessions. Never inspect an observation after i."""
    if i < 251:
        return unavailable("QQQ 未满252个交易日，暂停评分")
    window = vix[i-13:i+1]
    if len(window) != 14 or not all(v and isfinite(v) and v > 0 for v in window):
        return unavailable("QQQ 对应的14个交易日 VIX 行情不完整，暂停评分")
    # Only information known as of the specified close. SMA includes that bar.
    high = max(closes[i-251:i+1])
    # Evaluate at published precision: repeated adjusted-price downloads may
    # differ at the sixth decimal (e.g., 2009-06-23 RSI6 straddles 30).
    drop = round(100 * (1 - closes[i] / high), 2)
    low = round(min(rsis[i-2:i+1]), 2)
    window = [round(x, 2) for x in window]
    peak = max(window[-3:])
    ratios = [round(100 * (10 * window[j] / sum(window[j-9:j+1]) - 1), 8) for j in range(9,14)]
    stretch = any(min(ratios[j:j+3]) >= 5 for j in range(3))
    shock = max(ratios[-3:]) >= 15
    relief = round(peak-window[-1], 6)
    up = round(closes[i] / closes[i-1] - 1, 5) > 0
    above = closes[i] >= sum(closes[i-199:i+1]) / 200
    pts = {
        "drop": 25 if drop >= 20 else 20 if drop >= 10 else 10 if drop >= 5 else 0,
        "oversold": 25 if low <= 20 else 15 if low < 30 else 0,
        "fear": 25 if peak >= 35 else 20 if peak >= 30 else 15 if stretch or shock else 0,
        "trend": 10 if above else 0,
        "repair": (5 if up else 0) + (10 if relief >= 3 else 0),
    }
    score = sum(pts.values())
    blocked = []
    if drop < 5:
        blocked.append("回撤未达 5%")
    if low >= 30:
        blocked.append("近3日未超卖")
    if not pts["fear"]:
        blocked.append("VIX 未现恐慌")
    if not above and not (up and relief >= 3):
        blocked.append("低于 MA200，等待 QQQ 收涨且 VIX 从近3日收盘峰值回落 ≥3 点")
    if score < 60:
        blocked.append("总分不足 60")
    reasons = {
        "drop": f"距 QQQ 252日收盘高点 {drop:.2f}%",
        "oversold": f"近3日 RSI6 最低 {low:.2f}",
        "fear": f"近3日 VIX 峰值 {peak:.2f}，最大偏离10日均线 {max(ratios[-3:]):+.1f}%" + ("，连续偏高" if stretch else ""),
        "trend": "QQQ 位于 MA200 上方或持平" if above else "QQQ 低于 MA200",
        "repair": ("QQQ 收涨" if up else "QQQ 未收涨") + f"，VIX 较峰值回落 {relief:.2f} 点",
    }
    parts = [{"indicator": k, "points": v, "max": WEIGHTS[k], "reason": reasons[k]} for k, v in pts.items()]
    triggers = [{"indicator": k, "direction": "buy", "reason": f"{reasons[k]}（+{v}）"}
                for k, v in pts.items() if v]
    return {"version": VERSION, "score": score, "eligible": not blocked,
            "recommendation": "观望" if blocked else "建议买入",
            "weights": WEIGHTS, "parts": parts, "triggers": triggers, "blocked": blocked,
            "suppressed_signals": [], "available_indicators": 5, "total_indicators": 5}
