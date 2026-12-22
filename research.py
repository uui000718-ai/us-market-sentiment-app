"""Independent, date-aligned risk diagnostics and signal studies for GitHub Pages."""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import mean, stdev
from urllib.parse import quote
from urllib.request import Request, urlopen

from app import EASTERN, USER_AGENT, _TableParser, wilder_rsi
from signal_study import historical, track

UNIVERSE = "https://www.slickcharts.com/nasdaq100"
# Verified after the Dec 21 rebalance. Only for a short outage, never backtest
# breadth with today's membership.
SEED_DATE = "2026-12-21"
SEED = """AAPL ABNB ADBE ADI ADP ADSK AEP ALAB AMAT AMD AMGN AMZN ANT APP ARM ASML AVGO AXON BKNG BKR CCEP CDNS CEG CMCSA COST CPRT CRWD CSCO CSX CTAS DASH DDOG EXC FANG FAST FER FTNT GEHC GILD GM GOOG GOOGL HLT HON HONA IDXX INTC INTU ISRG KDP KLAC KMB LIN LITE LRCX MAR MDLN MDLZ MELI META MNST MPWR MRNA MRVL MSFT MSTR MU NBIS NFLX NVDA NXPI ORLY PANW PAYX PCAR PDD PEP PLTR PYPL QCOM REGN RKLB ROP ROST SBUX SHOP SNDK SNPS SPCX STX TER TMUS TRI TSLA TTWO TXN VRTX WDAY WDC WMT XEL""".split()


def fetch(url):
    with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=10) as response:
        return response.read().decode("utf-8-sig")


def maybe(fn, *args):
    try:
        return fn(*args)
    except Exception as exc:
        print(f"{fn.__name__}: {type(exc).__name__}")
        return None


def universe(day):
    html = maybe(fetch, UNIVERSE)
    if html:
        parser = _TableParser()
        parser.feed(html)
        tickers = [r[2] for r in parser.rows if len(r) == 7 and r[0].isdigit()]
        if (98 <= len(tickers) <= 105 and len(set(tickers)) == len(tickers)
                and all(re.fullmatch("[A-Z]{1,6}", s) for s in tickers)):
            return sorted(tickers), None
    if SEED_DATE <= day <= "2027-01-04":
        return SEED, SEED_DATE
    return [], None


def prices(symbol, day, start):
    end = datetime.fromisoformat(day).replace(tzinfo=EASTERN) + timedelta(days=1)
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(symbol, safe='')}"
           f"?period1={start}&period2={int(end.timestamp())}&interval=1d&events=history")
    raw = json.loads(fetch(url))["chart"]["result"][0]
    if raw["meta"]["symbol"].upper() != symbol:
        raise ValueError("Wrong ticker")
    ind = raw["indicators"]
    q = ind["quote"][0]
    adjusted = q["close"] if symbol.startswith("^") else ind["adjclose"][0]["adjclose"]
    rows = {}
    for i, ts in enumerate(raw["timestamp"]):
        session = datetime.fromtimestamp(ts, EASTERN).date()
        if session.weekday() >= 5 or session.isoformat() > day:
            continue
        close = adjusted[i]
        if not close or not math.isfinite(close) or close <= 0:
            if symbol == "QQQ":
                raise ValueError("Incomplete QQQ close")
            continue
        opening = None
        if symbol == "QQQ":
            opening = q["open"][i] * close / q["close"][i]
            if not math.isfinite(opening) or opening <= 0:
                raise ValueError("Invalid QQQ open")
        rows[session.isoformat()] = (opening, close)
    return [(d, *rows[d]) for d in sorted(rows)]


def cboe(symbol, day):
    data = fetch(f"https://cdn.cboe.com/api/global/us_indices/daily_prices/{symbol}_History.csv")
    values = {}
    for row in csv.DictReader(data.splitlines()):
        d = datetime.strptime(row["DATE"], "%m/%d/%Y").date().isoformat()
        value = float(row["CLOSE"])
        if d <= day and value > 0 and math.isfinite(value):
            values[d] = value
    return values


def volatility(symbol, day):
    values = maybe(cboe, symbol, day) or {}
    if day not in values:
        fallback = maybe(prices, "^" + symbol, day, 915148800 if symbol == "VIX" else 1577836800) or []
        if fallback and fallback[-1][0] == day:
            values = {d: v for d, _, v in fallback}
    return values


def above(rows, sessions, period, offset=0):
    pair = rows[-period-offset:len(rows)-offset] if rows else []
    target = sessions[-period-offset:len(sessions)-offset]
    if len(pair) != period or [d for d, _, _ in pair] != target:
        return None
    return pair[-1][2] > mean(v for _, _, v in pair)


def breadth_data(series, sessions, seed=None):
    counts = {}
    for n in (20, 50, 200):
        flags = [above(rows, sessions, n) for rows in series]
        valid = [x for x in flags if x is not None]
        score = 100 * mean(valid) if len(valid) >= 0.9 * len(series) and valid else None
        counts[n] = {"valid": len(valid), "above": sum(valid),
                     "pct": round(score, 1) if score is not None else None}
    pairs = [(above(rows, sessions, 50), above(rows, sessions, 50, 5)) for rows in series]
    common = [a - b for a, b in pairs if a is not None and b is not None]
    delta = round(100 * mean(common), 1) if common and len(common) >= 0.9 * len(series) else None
    return {"total": len(series), "windows": counts, "delta": delta, "common": len(common), "seed": seed}


def breadth(sessions):
    day = sessions[-1]
    tickers, seed = universe(day)
    start = int((datetime.fromisoformat(day).replace(tzinfo=EASTERN) - timedelta(days=370)).timestamp())
    with ThreadPoolExecutor(max_workers=4) as pool:
        series = list(pool.map(lambda s: maybe(prices, s, day, start), tickers))
    return breadth_data(series, sessions, seed)


def trend(closes):
    average = mean(closes[-200:])
    previous = mean(closes[-220:-20])
    up, rising = closes[-1] >= average, average >= previous
    label = {(True, True): "上行趋势", (False, True): "回调观察",
             (True, False): "弱势反弹", (False, False): "下跌趋势"}[up, rising]
    logs = [math.log(b / a) for a, b in zip(closes[-21:-1], closes[-20:])]
    return {"label": label, "ma": round(average, 2), "close": round(closes[-1], 2),
            "bias": round((closes[-1] / average - 1) * 100, 2),
            "slope": round((average / previous - 1) * 100, 2),
            "hv": round(stdev(logs) * math.sqrt(252) * 100, 2),
            "rsi14": round(wilder_rsi(closes, 14), 2), "rsi21": round(wilder_rsi(closes, 21), 2)}


def risk(t, breadth):
    flags = []
    if t["bias"] < 0:
        flags.append("低于 MA200")
    if t["slope"] < 0:
        flags.append("均线下行")
    if t["hv"] >= 30:
        flags.append("波动率 ≥ 30%")
    if max(t["rsi14"], t["rsi21"]) < 40:
        flags.append("中期 RSI 均低于 40")
    if breadth["delta"] is None:
        return {"level": None, "flags": flags}
    if breadth["delta"] < 0:
        flags.append("广度收缩")
    return {"level": ["低", "低", "中", "高", "极高", "极高"][len(flags)], "flags": flags}


def implied(day, vix, vxn, vix3m):
    current = vxn.get(day)
    quarter = vix3m.get(day)
    observations = [vxn[d] for d in sorted(vxn) if d <= day][-756:]
    percentile = (round(100 * mean(x <= current for x in observations), 1)
                  if current and len(observations) == 756 else None)
    return {"vxn": current, "pct": percentile, "vix": vix, "vix3m": quarter,
            "spread": round(current - vix, 2) if current and vix else None,
            "ratio": round(vix / quarter, 4) if vix and quarter else None}


def drawdown(ndx, day):
    if not ndx or ndx[-1][0] != day or len(ndx) < 252:
        return None
    latest = ndx[-1][2]
    def position(rows):
        stamp, _, high = max(rows, key=lambda row: row[2])
        return {"date": stamp, "high": round(high, 2), "drop": round((1 - latest/high)*100, 2)}
    return {"latest": round(latest, 2), "since": ndx[0][0], "year": position(ndx[-252:]),
            "long": position(ndx) if ndx[0][0] <= "1986-01-01" else None}


def generate(report, previous):
    day = report.get("market_date")
    if not day or report["mode"] != "live":
        raise ValueError("No matching VIX / QQQ session")
    vix = float(next(row["value"] for row in report["indicators"] if row["name"] == "vix"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        ndx = pool.submit(maybe, prices, "^NDX", day, 0)
        fear = pool.submit(volatility, "VIX", day)
        vxn = pool.submit(volatility, "VXN", day)
        vix3m = pool.submit(volatility, "VIX3M", day)
        bars = prices("QQQ", day, 915148800)
        if not bars or bars[-1][0] != day or bars[0][0] > "1999-04-01":
            raise ValueError("Incomplete QQQ session history")
        sessions = [row[0] for row in bars]
        trend_data = trend([row[2] for row in bars])
        cached = previous.get("breadth") if previous.get("day") == day else None
        if cached and cached["delta"] is not None and all(w["pct"] is not None for w in cached["windows"].values()):
            market = cached
        else:
            market = breadth(sessions)
        details, live = track(bars, report["buy_signal_history"])
        study, meta = historical(bars, fear.result())
        return {"schema_version": 2, "day": day, "fetched_at": datetime.now(timezone.utc).isoformat(),
                "study_meta": meta,
                "trend": trend_data, "breadth": market, "risk": risk(trend_data, market),
                "vol": implied(day, vix, vxn.result(), vix3m.result()),
                "position": drawdown(ndx.result(), day), "details": details, "live": live,
                "study": study}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", type=Path, default=Path("site/data"))
    args = parser.parse_args()
    target = args.folder / "research.json"
    previous = json.loads(target.read_text("utf-8")) if target.exists() else {}
    report = json.loads((args.folder / "latest.json").read_text("utf-8"))
    if not report.get("market_date"):
        print("Awaiting aligned closes; retaining the previous dated study")
        return
    data = generate(report, previous)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding="utf-8")
    tmp.replace(target)
    print(data["day"], data["breadth"], data["risk"], data["vol"], data["position"])


if __name__ == "__main__":
    main()
