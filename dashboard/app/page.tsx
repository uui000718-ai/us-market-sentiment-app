"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { finite, freshness, indicatorDate, indicatorStatus, names, number, recentEvents, time, validReport, weights } from "./lib/market";
import type { Report } from "./lib/market";
import { loadStaticReport } from "./lib/load-static";
import MarketContextPanel from "./components/market-context";
import EtfPremiums from "./components/etf-premiums";

const CACHE_KEY = "market-pulse-report-v5-iopv";
const CODES: Record<string, string> = { aaii: "AA", ndx_forward_pe: "PE", naaim: "NA", cftc_positioning: "CF", vix: "VX", qqq_rsi: "RS" };
const DIMENSIONS = [["pe", "PE估值"], ["pb", "PB估值"], ["macd", "MACD"], ["rsi", "RSI"], ["bollinger", "布林带"], ["ma50", "MA50"], ["ma200", "MA200"], ["vix", "VIX"], ["yield10y", "美债10Y"], ["dxy", "美元指数"], ["fearGreed", "恐惧贪婪"], ["aaii", "AAII"]];
function signed(value: unknown) { return finite(value) ? `${value > 0 ? "+" : ""}${value.toFixed(1)}` : "—"; }
function cleanDetail(value: string) { return value.replace(/；?(AAII Insights官方周报|VCP Scanner[^；]*|CFTC TFF官方数据|数值越高[^；]*|仅供参考，权重0%，不参与综合评分)/g, ""); }

export default function Home({ staticMode = false }: { staticMode?: boolean }) {
  const [report, setReport] = useState<Report | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [message, setMessage] = useState("");
  const [now, setNow] = useState(() => new Date());
  const [nav, setNav] = useState("top");
  const inFlight = useRef(false);
  const lastAttempt = useRef(0);

  const loadReport = useCallback(async (manual = false) => {
    if (inFlight.current || (!manual && Date.now() - lastAttempt.current < 60000)) return;
    inFlight.current = true;
    lastAttempt.current = Date.now();
    setRefreshing(true);
    try {
      const readServer = async () => {
        const response = await fetch(`/api/report?t=${Date.now()}`, { cache: "no-store", signal: AbortSignal.timeout(15000) });
        if (!response.ok) throw new Error("实时数据读取失败");
        return response.json();
      };
      const next: unknown = staticMode ? await loadStaticReport() : await readServer();
      if (!validReport(next)) throw new Error("数据格式异常");
      setReport(next);
      try { localStorage.setItem(CACHE_KEY, JSON.stringify(next)); } catch { /* Storage is optional. */ }
      setMessage(manual ? "已读取已发布的数据。此操作不会触发行情抓取，实际日期见下方。" : "");
    } catch {
      let cached: Report | null = null;
      try {
        const value: unknown = JSON.parse(localStorage.getItem(CACHE_KEY) || "null");
        if (validReport(value)) cached = value;
      } catch { /* A damaged cache must not prevent retry. */ }
      if (cached) setReport({ ...cached, delivery_mode: "cached" });
      else setReport((previous) => previous ? { ...previous, delivery_mode: "cached" } : null);
      setMessage("本次读取失败。已有数据会标记为本机缓存，请稍后重试。");
    } finally {
      inFlight.current = false;
      setAttempted(true);
      setRefreshing(false);
      setNow(new Date());
    }
  }, [staticMode]);

  useEffect(() => {
    void loadReport();
    const visible = () => { if (document.visibilityState === "visible") void loadReport(); };
    const timer = window.setInterval(() => { setNow(new Date()); visible(); }, 5 * 60000);
    document.addEventListener("visibilitychange", visible);
    window.addEventListener("focus", visible);
    window.addEventListener("online", visible);
    if ("serviceWorker" in navigator) void navigator.serviceWorker.register(staticMode ? "./sw.js" : "/sw.js").catch(() => undefined);
    return () => { window.clearInterval(timer); document.removeEventListener("visibilitychange", visible); window.removeEventListener("focus", visible); window.removeEventListener("online", visible); };
  }, [loadReport, staticMode]);

  const fresh = report ? freshness(report, now) : null;
  const events = recentEvents(report?.buy_signal_history, now);
  const decision = report?.decision;
  const cached = report?.delivery_mode === "cached";
  const caution = cached || fresh?.stale || fresh?.intraday;
  const dca = report?.dca;
  const unavailable = report?.indicators.filter((x) => x.score === null || x.value === "不可用").length || 0;

  return <main className="app-shell" aria-busy={refreshing}>
    <header className="topbar">
      <a className="brand-lockup" href="#top" aria-label="Market Pulse 首页"><span className="brand-mark"><svg viewBox="0 0 40 40" aria-hidden="true"><path d="M6 31H34M7 31V8" className="chart-grid"/><path d="M8 27L14 21L19 24L25 14L32 9M26 9H32V15"/></svg></span><div><p className="eyebrow">YOUR DAILY MARKET BRIEF</p><h1>MARKET PULSE</h1></div></a>
      <button className={`refresh-button ${refreshing ? "spinning" : ""}`} onClick={() => void loadReport(true)} disabled={refreshing} aria-label="重新读取数据">↻</button>
    </header>

    <section className={`sync-panel ${caution ? "warning" : report ? "ok" : "neutral"}`} aria-label="数据更新状态" aria-live="polite">
      <div className="sync-title"><span className="status-light"/><strong>{cached ? "读取失败 · 显示本机缓存" : fresh?.title || (attempted ? "暂时无法读取数据" : "正在读取最新数据")}</strong><span>{refreshing ? "同步中" : report ? "自动同步" : ""}</span></div>
      <p>{fresh ? `应覆盖美东 ${fresh.expected} 收盘` : "打开页面、回到前台时会检查；停留期间每5分钟重新读取。"}</p>
      {fresh && <div className="sync-observations"><span>VIX 行情 <b>{fresh.vix || "未获取"}</b></span><span>QQQ RSI 行情 <b>{fresh.qqq || "未获取"}</b></span></div>}
      {report && <div className="sync-times"><span>报告生成（北京）<b>{time(report.generated_at)}</b></span><span>上次读取（北京）<b>{time(report.read_at)}</b></span></div>}
      {fresh?.intraday && <p className="sync-explain">本批含尚未收盘的行情，不能作为同日收盘判断。</p>}
      {fresh?.stale && !fresh.intraday && <p className="sync-explain">{fresh.latest ? "收盘数据尚未覆盖预期交易日，请查看实际行情日期。" : "两项日线未齐或日期不一致，本批仅供参考。"}</p>}
    </section>
    {message && <p className="inline-message" role="status">{message}</p>}

    {!report ? <section className="empty-card"><span className={refreshing ? "loader" : "empty-symbol"}>{refreshing ? "" : "↻"}</span><h2>{attempted ? "数据暂时不可用" : "正在同步市场快照"}</h2><p>{attempted ? "请检查网络后重试。未读取成功时不会展示模拟分数。" : "正在核对自有指标、第三方评分与ETF溢价。"}</p>{attempted && <button className="primary-button" onClick={() => void loadReport(true)}>重新读取</button>}</section> : <>
      <section className="active-module" aria-label="纳指主动加仓指标">
        <div className="module-head"><div><p className="section-kicker">NASDAQ-100 ACTIVE ALLOCATION</p><h2>纳指主动加仓指标</h2></div><span className="source-chip">自有指标</span></div>
        <div className="hero-card">
          <div><p className="hero-date">{fresh?.latest ? `${caution ? "较早收盘判断" : "最近收盘判断"} · 美东 ${fresh.latest}` : "参考快照 · 缺少同日收盘数据"}</p><h3>{decision?.recommendation || "数据不足"}</h3><p className="hero-description">五项指标加权 · {decision?.available_indicators ?? "—"}/5 项可用</p></div>
          <div className={`decision-score ${finite(decision?.score) && decision.score >= 20 ? "positive" : finite(decision?.score) && decision.score <= -20 ? "negative" : "neutral"}`}><strong>{signed(decision?.score)}</strong><span>买入决策分</span></div>
          <div className="score-scale"><i style={{ left: `${finite(decision?.score) ? (Math.max(-100, Math.min(100, decision.score)) + 100) / 2 : 50}%` }}/></div><div className="score-labels"><span>偏向卖出 −100</span><span>观望</span><span>+100 偏向买入</span></div>
          <details className="score-help"><summary>如何读懂这个分数</summary><p>买入决策分为 −100 至 +100，越高越偏向买入。≥50 强烈买入，≥20 建议买入，−20 至20之间观望。它是现有阈值规则的加权结果，不是上涨概率。</p><p>市场情绪温度 {number(report.score, 1)} / 100 · {report.label}。情绪温度与买入决策分是两种不同口径。</p></details>
        </div>
      </section>

      <section className="section-block insight-card" id="decision"><div className="section-heading"><div><p className="section-kicker">WHY THIS CALL</p><h2>本次判断依据</h2></div><span className="count-chip">{decision?.triggers.length || 0} 项触发</span></div>
        <div className="trigger-list">{decision?.triggers.length ? decision.triggers.map((x, i) => <div className={`trigger-item ${x.direction}`} key={i}><span>{x.direction === "buy" ? "买" : "卖"}</span><p>{x.reason}</p></div>) : <p className="empty-state">没有指标达到预设触发阈值。</p>}{decision?.suppressed_signals.map((x, i) => <div className="trigger-item stale" key={`s${i}`}><span>旧</span><p>{x}</p></div>)}</div>
        <details className="weights-detail"><summary>评分权重与数据覆盖</summary><div className="weight-grid">{Object.entries(weights).map(([key, value]) => { const item = report.indicators.find((x) => x.name === key); const excluded = !item || item.score === null || (key === "naaim" && indicatorStatus(item, now).tone === "warning"); return <div key={key}><span>{names[key]}</span><b>{value}%</b><small>{excluded ? "本批不计" : "原始设定"}</small></div>; })}</div><p>缺失项及过期NAAIM不参与本批综合判断，按其余可用项归一化；AAII与市盈率超过7天停止买入提示。</p></details>
      </section>

      <section className="section-block" id="indicators"><div className="section-heading"><div><p className="section-kicker">DATA HEALTH</p><h2>指标与数据状态</h2></div><span className="count-chip">{report.indicators.length - unavailable}/{report.indicators.length} 已获取</span></div><div className="indicator-list">{report.indicators.map((item) => { const state = indicatorStatus(item, now); return <article className="indicator-card" key={item.name}><div className="indicator-code">{CODES[item.name] || "IN"}</div><div className="indicator-main"><div className="indicator-title-row"><h3>{item.label}</h3><span className={`status-dot ${state.tone}`}>{state.text}</span></div><p className="indicator-value">{item.value}</p><p className="indicator-detail">{cleanDetail(item.detail)}</p><span className="data-date">{indicatorDate(item) || "日期未知"} · {item.name === "cftc_positioning" ? "独立参考" : ["aaii", "naaim", "cftc_positioning"].includes(item.name) ? "周度更新" : item.name === "ndx_forward_pe" ? "以来源发布为准" : "日线行情"}</span></div></article>; })}</div></section>

      <MarketContextPanel data={report.market_context} now={now} cached={cached}/>

      <section className="section-block dca-module" id="dca"><div className="module-head"><div><p className="section-kicker">NASDAQ-100 DCA</p><h2>纳指定投评分</h2></div><span className="source-chip">第三方参考</span></div>{dca ? <><div className="dca-summary"><div><span>综合评分</span><strong>{number(dca.top.totalScore, 0)}<small>/100</small></strong></div><div><span>建议定投倍数</span><strong className="amber">{number(dca.top.multiplier, 2, "×")}</strong></div></div><p className="dca-advice">{dca.top.advice || "来源暂未给出建议"}</p><p className="dca-meta">北京 {time(dca.fetched_at)} · 数据源自 <a href="https://www.btcdca.me/nasdaq/" target="_blank" rel="noreferrer">btcdca.me ↗</a></p>{dca.top.dataQuality?.fresh === false && <p className="dca-quality">来源提示部分数据存在估算或滞后：{dca.top.dataQuality.staleFields?.join("、") || "请核对来源"}</p>}<details className="dimension-details"><summary>查看12维度数据</summary><div className="dimension-grid">{DIMENSIONS.map(([key, label]) => { const x = dca.twelve.dimensions[key]; const w = dca.twelve.weights?.[key]; return <div className="dimension" key={key}><header><span>{label}</span><small>{finite(w) ? `${w}%` : "未分配"}</small></header><strong>{number(x?.score, 0)}<small> 分</small></strong><p>数值 {number(x?.value, 2)}</p><div className="dimension-bar"><i style={{width:`${finite(x?.score) ? Math.max(0, Math.min(100, x.score)) : 0}%`}}/></div><small>{x?.dataType === "pending" ? "来源尚未接入" : x?.dataType === "estimated" ? "估算值" : "来源数据"}</small></div>; })}</div></details></> : <p className="module-empty">第三方评分暂时无法读取，下次刷新会重试。</p>}</section>

      <EtfPremiums data={report.premiums}/>

      <section className="section-block trend-card" id="position"><div className="section-heading"><div><p className="section-kicker">52-WEEK POSITION</p><h2>距离52周高点</h2></div></div>{report.ndx_52_week ? <div className="high-position-card"><span>纳斯达克100 · {report.ndx_52_week.date}</span><strong>{report.ndx_52_week.is_new_high ? `新高 ${number(report.ndx_52_week.latest, 2)}` : `−${number(report.ndx_52_week.drawdown_pct, 2, "%")}`}</strong><p>当前 {number(report.ndx_52_week.latest, 2)} · 52周高点 {number(report.ndx_52_week.high, 2)}</p></div> : <p className="empty-state">行情暂未获取。</p>}</section>

      <section className="section-block history-card" id="history"><div className="section-heading"><div><p className="section-kicker">BUY SIGNAL HISTORY</p><h2>主动加仓信号记录</h2></div><span className="count-chip">近180天 · {events.length}次</span></div><p className="section-note">自有指标进入买入区间的首次记录日，连续买入不重复。按美东日期，最新记录在前。</p><div className="history-list">{events.length ? events.map((x) => <article className="history-item" key={`${x.market_date}-${x.recorded_at}`}><div className="history-date"><small>美东</small><strong>{x.market_date}</strong><span>{x.recommendation}</span></div><div className="history-content"><header><b>买入决策分</b><strong>{signed(x.decision_score)}</strong></header><ul>{x.buy_reasons?.map((reason, i) => <li key={i}>{reason}</li>)}</ul><small>首次记录 · 北京 {time(x.recorded_at)}</small></div></article>) : <p className="empty-state">近180天尚无已记录的买入信号。没有历史数据的日期不会补算。</p>}</div></section>
    </>}

    {report && ((report.reminders?.length || 0) + (report.errors?.length || 0) + (report.module_errors?.length || 0) > 0) && <details className="source-notices"><summary>数据源提醒（{(report.reminders?.length || 0) + (report.errors?.length || 0) + (report.module_errors?.length || 0)}）</summary>{[...(report.reminders || []), ...(report.errors || []), ...(report.module_errors || [])].map((x, i) => <p key={i}>{x}</p>)}</details>}
    <footer><p>数据按来源发布节奏更新 · 刷新页面不会触发上游重新抓取</p><p>规则信号仅供信息参考。</p><a href="https://uui000718-ai.github.io/us-market-sentiment-app/" target="_blank" rel="noreferrer">GitHub Pages 备用入口 ↗</a></footer>
    <nav className="bottom-nav" aria-label="应用导航">{[["top", "◉", "今日"], ["indicators", "▦", "指标"], ["premium", "◔", "溢价"], ["history", "↗", "记录"]].map(([id, icon, label]) => <a href={`#${id}`} className={nav === id ? "active" : ""} onClick={() => setNav(id)} key={id}><span>{icon}</span>{label}</a>)}</nav>
  </main>;
}
