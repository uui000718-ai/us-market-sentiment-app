export type Indicator = { name: string; label: string; score: number | null; value: string; detail: string; weight: number };
export type Trigger = { indicator: string; direction: "buy" | "sell"; reason: string };
export type BuyEvent = { version?: string; market_date: string; recorded_at: string; recommendation: string; decision_score: number | null; buy_reasons: string[] };
export type Report = {
  research?: import("./research").Research | null;
  generated_at: string; market_date: string | null; score: number | null; label: string; mode: string;
  delivery_mode?: "live" | "cached"; read_at?: string; indicators: Indicator[];
  decision: { version?:string; score: number | null; recommendation: string; eligible?:boolean; blocked?:string[];
    parts?:{indicator:string; points:number; max:number; reason:string}[]; triggers: Trigger[]; suppressed_signals: string[]; weights: Record<string, number>; available_indicators?: number; strengths?: Record<string, number> };
  legacy_decision?: { score:number|null; recommendation:string; suppressed_signals:string[] };
  ndx_52_week?: { latest: number; high: number; drawdown_pct: number; is_new_high: boolean; date: string } | null;
  buy_signal_history?: BuyEvent[]; reminders?: string[]; errors?: string[];
  dca?: Dca | null; premiums?: Premiums | null; module_errors?: string[];
  macro_brief?: MacroBrief | null;
};
export type MacroBrief = {
  schema_version: 1; fetched_at: string; partial?: boolean;
  meeting: { date: string; decision_at: string } | null;
  policy: { as_of: string; lower: number; upper: number; effr: number; retained?: boolean } | null;
  expectation: { direction: "hike" | "hold" | "cut"; delta_bp: number; implied_rate: number; symbol: string; quote_at: string; contract_month: string; basis: "meeting-month" | "following-month" } | null;
  news: { kind: string; label: string; summary: string; published_at: string; url: string; source: "FED" | "BEA"; retained?: boolean }[];
};
const dateStamp = (value: unknown): value is string => typeof value === "string" && Number.isFinite(Date.parse(value));
export function validMacro(value: unknown): value is MacroBrief {
  if (!value || typeof value !== "object") return false;
  const d = value as MacroBrief;
  return d.schema_version === 1 && dateStamp(d.fetched_at)
    && (d.meeting === null || (!!d.meeting && dateStamp(d.meeting.date) && dateStamp(d.meeting.decision_at)))
    && (d.policy === null || (!!d.policy && dateStamp(d.policy.as_of) && [d.policy.lower, d.policy.upper, d.policy.effr].every(finite) && d.policy.lower <= d.policy.upper))
    && (d.expectation === null || (!!d.expectation && !!d.meeting && !!d.policy && dateStamp(d.expectation.quote_at)
      && ["hike", "hold", "cut"].includes(d.expectation.direction) && finite(d.expectation.delta_bp) && finite(d.expectation.implied_rate)
      && typeof d.expectation.symbol === "string" && typeof d.expectation.contract_month === "string"
      && ["meeting-month", "following-month"].includes(d.expectation.basis)))
    && Array.isArray(d.news) && d.news.length <= 3 && d.news.every(row => !!row && typeof row.kind === "string"
      && typeof row.label === "string" && typeof row.summary === "string" && dateStamp(row.published_at) && typeof row.url === "string"
      && /^(https:\/\/www\.(?:bea\.gov|federalreserve\.gov))\//.test(row.url) && ["FED", "BEA"].includes(row.source));
}
export type Dimension = { score: number | null; value: number | null; dataType?: string; note?: string };
export type Dca = {
  fetched_at: string;
  top: { totalScore: number | null; multiplier: number | null; advice?: string; eventType?: string; dataQuality?: { fresh?: boolean; staleFields?: string[] } };
  twelve: { dimensions: Record<string, Dimension>; weights?: Record<string, number> };
};
export type PremiumFund = {
  code: string; name: string; current: { premium: number | null; price?: number | null; iopv?: number | null; quote_date: string; quote_at?: string; retrieved_at?: string; basis?: string; retained?: boolean; status?: string; source?: string; error?: string };
  sample_count: number; percentile: number | null; distribution: { key: string; label: string; count: number }[]; error?: string;
  history_from?: string | null; history_to?: string | null; history_status?: string;
};
export type Premiums = { schema_version: number; basis: string; fetched_at: string; window: { trading_days: number }; funds: PremiumFund[] };
export function validPremiums(value: unknown): value is Premiums {
  if (!value || typeof value !== "object") return false;
  const data = value as Premiums;
  return data.schema_version === 2 && data.basis === "iopv" && typeof data.fetched_at === "string"
    && Array.isArray(data.funds) && data.funds.length > 0 && data.funds.every(x => x && typeof x.code === "string"
      && x.current && x.current.basis === "iopv" && (x.current.premium === null || finite(x.current.premium))
      && Number.isInteger(x.sample_count) && x.sample_count >= 0 && x.sample_count <= 120
      && (x.percentile === null || (finite(x.percentile) && x.percentile >= 0 && x.percentile <= 100))
      && Array.isArray(x.distribution) && x.distribution.every(b => typeof b.label === "string" && Number.isInteger(b.count) && b.count >= 0)
      && x.distribution.reduce((sum, b) => sum + b.count, 0) === x.sample_count);
}
export const weights: Record<string, number> = { aaii: 20, ndx_forward_pe: 10, naaim: 20, vix: 25, qqq_rsi: 25 };
export const names: Record<string, string> = { aaii: "AAII", ndx_forward_pe: "预估市盈率", naaim: "NAAIM", vix: "VIX", qqq_rsi: "QQQ RSI6" };
export function finite(value: unknown): value is number { return typeof value === "number" && Number.isFinite(value); }
export function number(value: unknown, digits = 1, suffix = "") { return finite(value) ? `${value.toFixed(digits)}${suffix}` : "—"; }
export function time(value?: string | null) {
  if (!value || !Number.isFinite(Date.parse(value))) return "未知";
  return new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false }).format(new Date(value));
}
export function dayAt(date: Date, zone = "America/New_York") {
  const parts = new Intl.DateTimeFormat("en-CA", { timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit" }).formatToParts(date);
  const p = Object.fromEntries(parts.map((x) => [x.type, x.value]));
  return `${p.year}-${p.month}-${p.day}`;
}
const shift = (day: string, n: number) => new Date(Date.parse(`${day}T12:00:00Z`) + n * 86400000).toISOString().slice(0, 10);
const weekday = (day: string) => new Date(`${day}T12:00:00Z`).getUTCDay();
function nthMonday(year: number, month: number, n: number) {
  const start = `${year}-${String(month).padStart(2, "0")}-01`;
  return shift(start, (8 - weekday(start)) % 7 + (n - 1) * 7);
}
function holidays(year: number) {
  const observed = (month: string, day: string) => {
    const date = `${year}-${month}-${day}`;
    return shift(date, weekday(date) === 6 ? -1 : weekday(date) === 0 ? 1 : 0);
  };
  const a = year % 19, b = Math.floor(year / 100), c = year % 100;
  const d = Math.floor(b / 4), e = b % 4, f = Math.floor((b + 8) / 25), g = Math.floor((b - f + 1) / 3);
  const h = (19 * a + b - d - g + 15) % 30, i = Math.floor(c / 4), k = c % 4;
  const l = (32 + 2 * e + 2 * i - h - k) % 7, m = Math.floor((a + 11 * h + 22 * l) / 451);
  const month = Math.floor((h + l - 7 * m + 114) / 31), day = (h + l - 7 * m + 114) % 31 + 1;
  const easter = `${year}-${String(month).padStart(2, "0")}-${String(day).padStart(2, "0")}`;
  const may31 = `${year}-05-31`;
  const thanksgiving = shift(`${year}-11-01`, (11 - weekday(`${year}-11-01`)) % 7 + 21);
  return new Set([
    weekday(`${year}-01-01`) === 0 ? `${year}-01-02` : `${year}-01-01`,
    nthMonday(year, 1, 3), nthMonday(year, 2, 3), shift(easter, -2),
    shift(may31, -((weekday(may31) + 6) % 7)), observed("06", "19"), observed("07", "04"),
    nthMonday(year, 9, 1), thanksgiving, observed("12", "25"),
  ]);
}
function sessionDay(day: string) { return ![0, 6].includes(weekday(day)) && !holidays(Number(day.slice(0, 4))).has(day); }
export function expectedSession(now = new Date()) {
  let day = dayAt(now);
  const hours = Number(new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", hour: "2-digit", hourCycle: "h23" }).format(now));
  const minutes = Number(new Intl.DateTimeFormat("en-US", { timeZone: "America/New_York", minute: "2-digit" }).format(now));
  // Conservative full-session close, with a 30-minute publishing allowance.
  if (hours * 60 + minutes < 16 * 60 + 30) day = shift(day, -1);
  while (!sessionDay(day)) day = shift(day, -1);
  return day;
}
export function validReport(value: unknown): value is Report {
  if (!value || typeof value !== "object") return false;
  const r = value as Report;
  return r.mode === "live" && typeof r.generated_at === "string" && Number.isFinite(Date.parse(r.generated_at))
    && Array.isArray(r.indicators) && r.indicators.length > 0 && r.indicators.every((x) => x && typeof x.name === "string" && typeof x.detail === "string" && typeof x.value === "string")
    && !!r.decision && typeof r.decision.recommendation === "string" && (r.decision.score === null || finite(r.decision.score))
    && Array.isArray(r.decision.triggers) && Array.isArray(r.decision.suppressed_signals);
}
export function freshness(report: Report, now = new Date()) {
  const expected = expectedSession(now);
  const dateOf = (name: string) => {
    const item = report.indicators.find(x => x.name === name);
    return item ? indicatorDate(item) : null;
  };
  const vix = dateOf("vix"), qqq = dateOf("qqq_rsi");
  const atGeneration = expectedSession(new Date(report.generated_at));
  const intraday = [vix, qqq].some(day => day !== null && day > atGeneration);
  const latest = vix && vix === qqq && !intraday ? vix : null;
  const stale = !latest || latest < expected;
  const title = intraday ? "含未收盘行情" : !latest ? "同日收盘数据未齐" : stale ? "收盘数据待更新" : "已覆盖最近收盘日";
  return { expected, latest, vix, qqq, intraday, stale, title };
}

export function comparePremiums(funds: PremiumFund[]) {
  const usable = (fund: PremiumFund) => fund.current.status === "close" && !fund.current.retained
    && !fund.current.error && !fund.error && finite(fund.current.premium)
    && /^\d{4}-\d{2}-\d{2}$/.test(fund.current.quote_date);
  const date = funds.filter(usable).map(x => x.current.quote_date).sort().at(-1) ?? null;
  const included = (fund: PremiumFund) => usable(fund) && fund.current.quote_date === date;
  const eligible = funds.filter(included).sort((a, b) => a.current.premium! - b.current.premium! || a.code.localeCompare(b.code));
  return { date, eligible, excluded: funds.filter(x => !included(x)) };
}
export function indicatorDate(item: Indicator) { return item.detail.match(/(?:行情日期|数据日期|发布日期) (\d{4}-\d{2}-\d{2})/)?.[1] || null; }
export function indicatorStatus(item: Indicator, now = new Date()) {
  if (item.score === null || item.value === "不可用") return { text: "未获取", tone: "danger" };
  const date = indicatorDate(item);
  const age = date ? (Date.parse(`${dayAt(now)}T12:00:00Z`) - Date.parse(`${date}T12:00:00Z`)) / 86400000 : Infinity;
  if (["vix", "qqq_rsi"].includes(item.name)) return date && date >= expectedSession(now) ? { text: "近期行情", tone: "ok" } : { text: "待更新", tone: "warning" };
  if (age > 7 || /超过|过期/.test(item.detail)) return { text: item.name === "cftc_positioning" ? "周度参考" : "数据过期", tone: "warning" };
  return { text: item.name === "cftc_positioning" ? "周度参考" : "有效期内", tone: "ok" };
}
export function recentEvents(events: BuyEvent[] = [], now = new Date()) {
  const end = dayAt(now), start = shift(end, -179);
  return events.filter((x) => x.market_date >= start && x.market_date <= end).sort((a, b) => b.market_date.localeCompare(a.market_date));
}
