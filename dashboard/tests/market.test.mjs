import assert from "node:assert/strict";
import test from "node:test";
import { comparePremiums, expectedSession, freshness, number, recentEvents, validReport, validPremiums, validMacro } from "../app/lib/market.ts";

test("missing values are never converted to zero", () => {
  assert.equal(number(null), "—");
  assert.equal(number(undefined), "—");
  assert.equal(number(0), "0.0");
});
test("latest completed session respects weekends, DST and US market holidays", () => {
  assert.equal(expectedSession(new Date("2026-11-05T01:00:00Z")), "2026-11-04");
  assert.equal(expectedSession(new Date("2026-11-09T01:00:00Z")), "2026-11-06");
  assert.equal(expectedSession(new Date("2026-07-04T01:00:00Z")), "2026-07-02");
  assert.equal(expectedSession(new Date("2026-04-04T01:00:00Z")), "2026-04-02");
  assert.equal(expectedSession(new Date("2026-11-27T01:00:00Z")), "2026-11-25");
  assert.equal(expectedSession(new Date("2026-07-07T01:00:00Z")), "2026-07-06");
});
test("fresh request time cannot disguise stale or intraday market data", () => {
  const report = { generated_at: "2026-11-04T15:30:00Z", indicators: [
    { name: "qqq_rsi", detail: "行情日期 2026-11-04" },
    { name: "vix", detail: "行情日期 2026-11-04" },
  ] };
  assert.equal(freshness(report, new Date("2026-11-05T01:00:00Z")).intraday, true);
  assert.equal(freshness(report, new Date("2026-11-06T01:00:00Z")).stale, true);
});

test("a newer unfinished VIX is not masked by the older QQQ date", () => {
  const report = { generated_at: "2026-12-01T11:12:55Z", indicators: [
    { name: "vix", detail: "行情日期 2026-12-01" },
    { name: "qqq_rsi", detail: "行情日期 2026-11-30" },
  ] };
  const now = new Date("2026-12-01T15:55:19Z");
  assert.deepEqual(freshness(report, now), { expected:"2026-11-30", latest:null, vix:"2026-12-01", qqq:"2026-11-30", intraday:true, stale:true, title:"含未收盘行情" });
  report.indicators[0].detail = "行情日期 2026-11-30";
  assert.equal(freshness(report, now).latest, "2026-11-30");
  assert.equal(freshness(report, now).stale, false);
});

test("compares only latest same-day close snapshots; keeps zero and discounts", () => {
  const fund = (code, premium, quote_date = "2026-12-01", status = "close", retained = false) =>
    ({ code, current: { premium, quote_date, status, retained } });
  const list = [fund("first", 17), fund("zero", 0), fund("discount", -1), fund("old", 2, "2026-11-30"),
    fund("intraday", -9, "2026-12-02", "intraday"), fund("retained", -9, "2026-12-01", "close", true),
    fund("missing", null)];
  const result = comparePremiums(list);
  assert.equal(result.date, "2026-12-01");
  assert.deepEqual(result.eligible.map(x => x.code), ["discount", "zero", "first"]);
  assert.deepEqual(result.excluded.map(x => x.code), ["old", "intraday", "retained", "missing"]);
});
test("180 natural-day window excludes old and future records", () => {
  const events = ["2026-11-06", "2026-11-05", "2026-05-10", "2026-05-09"].map(market_date => ({ market_date }));
  assert.deepEqual(recentEvents(events, new Date("2026-11-05T12:00:00Z")).map(x => x.market_date), ["2026-11-05", "2026-05-10"]);
});
test("demo and malformed cache cannot pass the live report contract", () => {
  assert.equal(validReport({ mode: "preview", indicators: [], decision: {} }), false);
  assert.equal(validReport(null), false);
  assert.equal(validReport({ mode: "live", generated_at: "broken", indicators: [{}], decision: {} }), false);
});

test("macro brief accepts unavailable rates but rejects unofficial news links", () => {
  const data = {schema_version:1, fetched_at:"2026-12-02T00:00:00Z", meeting:null, policy:null, expectation:null,
    news:[{kind:"fed",label:"会议纪要",summary:"",source:"FED",published_at:"2026-11-18T19:00:00Z",url:"https://www.federalreserve.gov/newsevents/pressreleases/monetary20261118a.htm"}]};
  assert.equal(validMacro(data), true);
  assert.equal(validMacro({...data, news:[{...data.news[0], url:"https://www.federalreserve.gov.example.com/fake"}]}), false);
  assert.equal(validMacro({...data, expectation:{direction:"cut",delta_bp:-25}}), false);
});

test("premium contract rejects legacy mixed NAV history and accepts missing IOPV without inventing zero", () => {
  const report = { schema_version: 2, basis: "iopv", fetched_at: "2026-11-06T12:00:00Z", funds: [{code: "513870", current: {basis: "iopv", premium: null}, sample_count: 0, percentile: null, distribution: []}] };
  assert.equal(validPremiums(report), true);
  assert.equal(validPremiums({...report, schema_version: 1}), false);
  assert.equal(validPremiums({...report, basis: "nav"}), false);
  assert.equal(validPremiums({...report, funds: [{...report.funds[0], sample_count: 120}]}), false);
  assert.equal(validPremiums({...report, funds: [{...report.funds[0], current: {basis: "nav", premium: 9.7}}]}), false);
  assert.equal(validPremiums({...report, funds: [{...report.funds[0], current: {basis: "iopv", premium: 0}}]}), true);
});
