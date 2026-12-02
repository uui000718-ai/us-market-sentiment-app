"""Small, independent brief: official releases and a futures-implied Fed path."""
from __future__ import annotations

import calendar
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import json
import math
from pathlib import Path
import re
from urllib.parse import urlsplit
from urllib.request import Request, urlopen
from xml.etree import ElementTree
from zoneinfo import ZoneInfo


TARGET = Path(__file__).resolve().parents[1] / "site/data/macro-brief.json"
NY = ZoneInfo("America/New_York")
FED_CALENDAR = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
FED_FEED = "https://www.federalreserve.gov/feeds/press_monetary.xml"
BEA_FEED = "https://apps.bea.gov/rss/rss.xml"
NYFED_RATES = "https://markets.newyorkfed.org/api/rates/unsecured/effr/last/5.json"
MONTH_CODES = "FGHJKMNQUVXZ"
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}


def fetch(url: str) -> bytes:
    request = Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "*/*"})
    with urlopen(request, timeout=10) as response:
        return response.read(2_000_000)


def meeting_dates(body: str) -> list[date]:
    years = list(re.finditer(r"\b(20\d{2}) FOMC Meetings\b", body))
    dates = set()
    for i, match in enumerate(years):
        year = int(match[1])
        block = body[match.end():years[i + 1].start() if i + 1 < len(years) else len(body)]
        for month, days in re.findall(
            r'fomc-meeting__month[^>]*>(.*?)</div>\s*<div[^>]*fomc-meeting__date[^>]*>(.*?)</div>',
            block, re.S,
        ):
            month_names = re.findall(r"[A-Za-z]+", re.sub(r"<[^>]+>", "", unescape(month)))
            nums = re.findall(r"\d+", re.sub(r"<[^>]+>", "", days))
            if not month_names or not nums or month_names[-1].lower() not in MONTHS:
                continue
            month_number = MONTHS[month_names[-1].lower()]
            try:
                dates.add(date(year, month_number, int(nums[-1])))
            except ValueError:
                continue
    if not dates:
        raise ValueError("No FOMC calendar dates")
    return sorted(dates)


def decision_at(day: date) -> datetime:
    return datetime.combine(day, time(14), tzinfo=NY)


def contract_for(day: date, meetings: list[date]) -> tuple[date, str]:
    month = day.replace(day=1)
    length = calendar.monthrange(day.year, day.month)[1]
    if length - day.day < 7:
        month = (month + timedelta(days=32)).replace(day=1)
        if any(m.replace(day=1) == month for m in meetings):
            raise ValueError("No clean post-meeting contract")
        if not any(m > month + timedelta(days=calendar.monthrange(month.year, month.month)[1] - 1) for m in meetings):
            raise ValueError("Next calendar month lacks verified coverage")
    elif any(m != day and m.replace(day=1) == month for m in meetings):
        raise ValueError("Multiple meetings in contract month")
    return month, f"ZQ{MONTH_CODES[month.month - 1]}{month.year % 100:02d}.CBT"


def policy_rate(payload: dict, today: date) -> dict:
    for row in sorted(payload.get("refRates", []), key=lambda x: x.get("effectiveDate", ""), reverse=True):
        try:
            as_of = date.fromisoformat(row["effectiveDate"])
            lower, upper, effr = (float(row[k]) for k in ("targetRateFrom", "targetRateTo", "percentRate"))
        except (ValueError, KeyError, TypeError):
            continue
        if 0 <= (today - as_of).days <= 7 and all(math.isfinite(x) for x in (lower, upper, effr)) and 0 <= lower <= upper <= 20 and 0 <= effr <= 20:
            return {"as_of": as_of.isoformat(), "lower": lower, "upper": upper, "effr": effr}
    raise ValueError("No recent verified EFFR")


def quote_for(symbol: str, now: datetime) -> tuple[float, datetime]:
    for host in ("query1.finance.yahoo.com", "query2.finance.yahoo.com"):
        try:
            payload = json.loads(fetch(f"https://{host}/v8/finance/chart/{symbol}?range=5d&interval=1d"))
            meta = payload["chart"]["result"][0]["meta"]
            price = float(meta["regularMarketPrice"])
            stamp = datetime.fromtimestamp(meta["regularMarketTime"], timezone.utc)
            if meta["symbol"] == symbol and meta["instrumentType"] == "FUTURE" and 80 <= price <= 100 and -300 <= (now - stamp).total_seconds() <= 5 * 86400:
                return price, stamp
        except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError):
            continue
    raise ValueError("No recent Fed funds futures quote")


def estimate(day: date, month: date, price: float, effr: float) -> dict:
    monthly_rate = 100 - price
    if day.month == month.month and day.year == month.year:
        length = calendar.monthrange(day.year, day.month)[1]
        if length - day.day < 7:
            raise ValueError("Too few post-meeting days for stable estimate")
        implied = (monthly_rate * length - effr * day.day) / (length - day.day)
        basis = "meeting-month"
    else:
        implied = monthly_rate
        basis = "following-month"
    bp = round((implied - effr) * 100, 1)
    if not math.isfinite(bp) or abs(bp) > 250 or not 0 <= implied <= 20:
        raise ValueError("Implausible futures estimate")
    return {"implied_rate": round(implied, 3), "delta_bp": bp,
            "direction": "hike" if bp >= 5 else "cut" if bp <= -5 else "hold", "basis": basis}


def news_items(xml: bytes, source: str, now: datetime) -> list[dict]:
    rows = []
    for row in ElementTree.fromstring(xml).findall("./channel/item"):
        title = row.findtext("title") or ""
        href = (row.findtext("link") or "").strip()
        address = urlsplit(href)
        try:
            stamp = parsedate_to_datetime(row.findtext("pubDate") or "")
            if stamp.tzinfo is None:
                stamp = stamp.replace(tzinfo=NY)
            stamp = stamp.astimezone(timezone.utc)
        except (ValueError, TypeError):
            continue
        if not now - timedelta(days=21) <= stamp <= now or address.scheme != "https":
            continue
        value = ""
        if source == "BEA" and address.hostname == "www.bea.gov":
            category = row.get("name")
            period = row.findtext("data/main/current/infoDate") or ""
            if category == "GDP":
                kind, label = "gdp", "美国 GDP"
                raw = row.findtext("data/main/current/percentChange") or ""
                if re.fullmatch(r"(?:Q[1-4] 20\d{2})", period) and re.fullmatch(r"[+-]?\d+(?:\.\d+)?", raw):
                    value = f"{period[3:]} 年第 {period[1]} 季度，实际 GDP 环比折年率 {raw}%"
            elif category == "Personal Income and Outlays":
                kind, label = "pce", "美国 PCE 与居民收支"
                desc = re.sub(r"<[^>]+>", " ", unescape(row.findtext("description") or ""))
                headline = re.search(r"PCE price index (?:increased|decreased|rose|fell)\s+(\d+(?:\.\d+)?) percent from (?:the )?same month (?:one year|a year) ago", desc, re.I)
                if headline:
                    sign = "-" if re.search(r"decreased|fell", headline[0], re.I) else ""
                    value = f"PCE 物价同比 {sign}{headline[1]}%"
                else:
                    month_period = re.fullmatch(r"([A-Za-z]+) (20\d{2})", period)
                    if month_period and month_period[1].lower() in MONTHS:
                        value = f"{month_period[2]} 年 {MONTHS[month_period[1].lower()]} 月，查看 PCE 物价与收支明细"
            else:
                continue
        elif source == "FED" and address.hostname == "www.federalreserve.gov":
            if title.startswith("Minutes of the Federal Open Market Committee"):
                kind, label = "fed", "美联储议息会议纪要"
            elif title.startswith("Federal Reserve issues FOMC statement"):
                kind, label = "fed", "美联储议息决定"
            else:
                continue
        else:
            continue
        rows.append({"kind": kind, "label": label, "summary": value,
                     "published_at": stamp.isoformat(), "url": href, "source": source})
    return rows


def select_news(rows: list[dict], now: datetime) -> list[dict]:
    found = {}
    for row in sorted(rows, key=lambda x: x["published_at"], reverse=True):
        try:
            stamp = datetime.fromisoformat(row["published_at"])
        except (TypeError, ValueError):
            continue
        if stamp.tzinfo and now - timedelta(days=21) <= stamp <= now:
            found.setdefault(row["kind"], row)
    return list(found.values())[:3]


def pce_year_over_year(body: str) -> str | None:
    plain = re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", body)))
    report = re.search(
        r"From the same month (?:one year|a year) ago,? the PCE price index(?: for [A-Za-z]+)? "
        r"(increased|decreased|rose|fell) (\d+(?:\.\d+)?) percent",
        plain, re.I,
    )
    if not report:
        return None
    sign = "-" if report[1].lower() in {"decreased", "fell"} else "+"
    return f"PCE 物价同比 {sign}{report[2]}%"


def collect(now: datetime, prior: dict) -> dict:
    errors = []
    payloads = {}
    urls = {"calendar": FED_CALENDAR, "rate": NYFED_RATES, "FED": FED_FEED, "BEA": BEA_FEED}
    with ThreadPoolExecutor(max_workers=len(urls)) as pool:
        tasks = {name: pool.submit(fetch, url) for name, url in urls.items()}
        for name, task in tasks.items():
            try:
                payloads[name] = task.result()
            except Exception:
                errors.append(name)

    ny_now = now.astimezone(NY)
    meeting = None
    policy = None
    expectation = None
    try:
        meetings = meeting_dates(payloads["calendar"].decode())
        day = next(day for day in meetings if decision_at(day) > now)
        meeting = {"date": day.isoformat(), "decision_at": decision_at(day).isoformat()}
    except (KeyError, ValueError, StopIteration):
        errors.append("meeting")
    try:
        policy = policy_rate(json.loads(payloads["rate"]), ny_now.date())
    except (KeyError, ValueError, TypeError):
        errors.append("policy")
        old = prior.get("policy")
        if isinstance(old, dict):
            policy = {**old, "retained": True}
    if meeting and policy and not policy.get("retained"):
        try:
            last = max((m for m in meetings if decision_at(m) <= now), default=None)
            if last and date.fromisoformat(policy["as_of"]) <= last:
                raise ValueError("Awaiting EFFR after the previous meeting")
            month, symbol = contract_for(day, meetings)
            price, stamp = quote_for(symbol, now)
            if last and stamp <= decision_at(last):
                raise ValueError("Futures quote precedes the previous decision")
            expectation = {**estimate(day, month, price, policy["effr"]),
                           "symbol": symbol, "quote_at": stamp.isoformat(), "reference_as_of": policy["as_of"],
                           "contract_month": month.strftime("%Y-%m")}
        except (KeyError, ValueError):
            errors.append("futures")

    rows = []
    for source in ("BEA", "FED"):
        try:
            rows.extend(news_items(payloads[source], source, now))
        except (KeyError, ElementTree.ParseError, ValueError):
            errors.append(source)
            rows.extend({**row, "retained": True} for row in prior.get("news", []) if row.get("source") == source)
    news = select_news(rows, now)
    for row in news:
        if row["kind"] == "pce" and not row.get("retained") and "同比" not in row["summary"]:
            try:
                figure = pce_year_over_year(fetch(row["url"]).decode("utf-8", errors="replace"))
                if figure:
                    row["summary"] = figure
            except OSError:
                pass
    return {"schema_version": 1, "fetched_at": now.isoformat(timespec="seconds"),
            "meeting": meeting, "policy": policy, "expectation": expectation,
            "news": news, "partial": bool(errors)}


def main() -> None:
    try:
        prior = json.loads(TARGET.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        prior = {}
    payload = collect(datetime.now(timezone.utc), prior if isinstance(prior, dict) else {})
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    temporary = TARGET.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(TARGET)
    print(f"Macro brief: {len(payload['news'])} releases; next meeting and estimate = {bool(payload['meeting'])}/{bool(payload['expectation'])}")


if __name__ == "__main__":
    main()
