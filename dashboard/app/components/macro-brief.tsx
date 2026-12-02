import { dayAt, number, time, validMacro } from "../lib/market";
import type { MacroBrief } from "../lib/market";

const FED_CALENDAR = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm";
const FEDWATCH = "https://www.cmegroup.com/markets/interest-rates/cme-fedwatch-tool.html";
const NYFED = "https://www.newyorkfed.org/markets/reference-rates/effr";
const LABELS = { hike: "偏加息", hold: "接近维持", cut: "偏降息" };

export default function MacroBriefPanel({ data, now }: { data?: MacroBrief | null; now: Date }) {
  const brief = validMacro(data) ? data : null;
  const meeting = brief?.meeting && Date.parse(brief.meeting.decision_at) > now.getTime() ? brief.meeting : null;
  const raw = brief?.expectation;
  const age = raw ? now.getTime() - Date.parse(raw.quote_at) : Infinity;
  const expectation = meeting && raw && age >= -300_000 && age <= 5 * 86400_000 ? raw : null;
  const policy = brief?.policy;
  const news = (brief?.news ?? []).filter(row => {
    const days = (now.getTime() - Date.parse(row.published_at)) / 86400_000;
    return days >= 0 && days <= 21;
  });
  return <section className="section-block macro-panel" id="macro" aria-labelledby="macro-heading">
    <div className="section-heading"><div><p className="section-kicker">MACRO BRIEF</p><h2 id="macro-heading">消息面与利率预期</h2></div></div>
    <div className="macro-rates">
      <div><p>当前联邦基金目标区间</p><strong>{policy ? `${number(policy.lower, 2)}%–${number(policy.upper, 2)}%` : "暂不可用"}</strong>
        {policy && <small><a href={NYFED} target="_blank" rel="noreferrer">纽约联储</a> · 美东 {policy.as_of}{policy.retained ? " · 沿用旧值" : ""}</small>}</div>
      <div><p>下次议息的市场定价</p><strong>{expectation ? `${LABELS[expectation.direction]} · ${expectation.delta_bp > 0 ? "+" : ""}${number(expectation.delta_bp, 1)} bp` : "暂不可用"}</strong>
        {meeting ? <small><a href={FED_CALENDAR} target="_blank" rel="noreferrer">议息日历</a> · 美东 {meeting.date}</small> : <small>下一次会议日期待核实</small>}</div>
    </div>
    {expectation && <p className="macro-note">期货报价：北京 {time(expectation.quote_at)} · <a href={`https://finance.yahoo.com/quote/${encodeURIComponent(expectation.symbol)}/`} target="_blank" rel="noreferrer">{expectation.contract_month} 合约</a></p>}
    <ul className="macro-news" aria-label="近期主要宏观消息">
      {news.map(row => <li key={row.kind}><time dateTime={row.published_at}>{dayAt(new Date(row.published_at)).slice(5)}</time>
        <div><a href={row.url} target="_blank" rel="noreferrer">{row.label}</a>{row.summary && <p>{row.summary}</p>}</div>
        <span>{row.source === "FED" ? "美联储" : "BEA"}{row.retained ? " · 沿用" : ""}</span></li>)}
      {!news.length && <li className="macro-empty">暂未获取近期主要宏观发布。</li>}
    </ul>
    <details className="macro-source"><summary>口径与来源</summary>
      <p>消息日期为美东发布日期，最多展示最近 21 天的三项官方宏观发布。当前区间是已生效政策，预期是 30 天联邦基金期货隐含的会后有效利率变化，5 bp 以内视为接近维持；不是概率或政策承诺。</p>
      <p>估算假设会前有效利率维持最新观测值，对会议月按天数拆分；若会议接近月末，使用下一个无会议月合约。资料：<a href="https://www.cmegroup.com/education/articles-and-reports/using-fed-fund-futures-to-trade-the-fomc-decisions" target="_blank" rel="noreferrer">CME 合约口径</a> · <a href={FEDWATCH} target="_blank" rel="noreferrer">查看 CME FedWatch</a>。</p>
    </details>
  </section>;
}
