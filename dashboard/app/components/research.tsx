"use client";
import { useState } from "react";
import { number, finite } from "../lib/market";
import type { Report } from "../lib/market";
import { horizons } from "../lib/research";
import type { Research, Review, Stats } from "../lib/research";

type Props = {data?:Research|null};
const pc = (v:unknown, digits=1) => number(v, digits, "%");
const sign = (v:unknown, suffix="%", digits=2) => (finite(v) && v > 0 ? "+" : "") + number(v, digits, suffix);
const tint = (v:unknown) => !finite(v) || v === 0 ? "" : v > 0 ? "profit" : "loss";
function heading(label:string, title:string, stamp?:string) {
  return <div className="section-heading"><div><p className="section-kicker">{label}</p><h2>{title}</h2></div>{stamp && <span className="count-chip">美东 {stamp}</span>}</div>;
}

export function RiskPanel({data:x, current}: Props & {current:boolean}) {
  if (!x) return <section className="section-block study" id="risk">{heading("RISK CHECK","下跌风险")}<p>风险数据暂不可用，原评分独立更新。</p></section>;
  const {trend:t, risk:r, breadth:b, vol:v} = x;
  const ratio = v.ratio;
  const term = !finite(ratio) ? "数据待补" : ratio > 1.2 ? "极端倒挂" : ratio > 1.1 ? "明显倒挂" : ratio > 1 ? "期限倒挂" : ratio >= 0.9 ? "接近平坦" : "近端较低";
  const percent = b.windows[50].pct;
  const width = !finite(percent) ? "样本不足" : percent < 10 ? "极端超卖" : percent < 20 ? "广泛超卖" : percent < 40 ? "普遍走弱" : percent <= 60 ? "中性" : percent <= 80 ? "偏强" : "普遍强势";
  return <section className="section-block study" id="risk">
    {heading("RISK CHECK","下跌风险",x.day)}
    {!current && <p className="study-warn">历史快照 · 请核对收盘日期，不能作为当前风险判断。</p>}
    <div className="risk-line">
      <div><strong>{r.level ? r.level + "风险" : "覆盖不足"}</strong><p>{r.flags.join(" · ") || (r.level ? "未触发风险条件" : "等待广度数据")}</p></div>
      <div className="risk-meter" aria-label="风险等级">{["低","中","高","极高"].map((level,i)=><i key={level} className={i <= ["低","中","高","极高"].indexOf(r.level || "") ? "lit" : ""}/>)}</div>
    </div>
    <div className="study-grid">
      <div><small>QQQ · 200日趋势</small><b>{t.label}</b><span>偏离 {sign(t.bias)} · 20日斜率 {sign(t.slope)}</span></div>
      <div><small>20日年化波动率</small><b>{pc(t.hv)}</b><span>{t.hv >= 30 ? "达到高波动观察线" : "低于 30% 观察线"}</span></div>
      <div><small>纳指恐慌指数 VXN</small><b>{number(v.vxn,2)}</b><span>3年分位 {pc(v.pct)} · 与 VIX 差 {sign(v.spread,"")}</span></div>
      <div><small>VIX / VIX3M</small><b>{number(ratio,3)}</b><span>{term} · 3个月 {number(v.vix3m,2)}</span></div>
    </div>
    <div className="breadth-title"><b>纳指100市场广度</b><span>50日 · {width}</span></div>
    {[20,50,200].map(d => {
      const w = b.windows[d];
      return <div key={d} className="breadth-bar"><span>{d}日线上</span><div><i style={{width:(w.pct ?? 0)+"%"}}/></div><b>{pc(w.pct)}</b><small>{w.above}/{w.valid}</small></div>;
    })}
    <p>50日广度较5个交易日前 {sign(b.delta," 个百分点",1)} · 同样本 {b.common} 只</p>
    <details><summary>查看计算口径与数据覆盖</summary>
      <p>QQQ 复权收盘 {number(t.close,2)}，MA200 为 {number(t.ma,2)}。均线斜率按20个交易日变化率计算。HV20 为20日对数收益率样本标准差 × √252。RSI14 / 21 分别为 {number(t.rsi14)} / {number(t.rsi21)}。</p>
      <p>价格低于 MA200、均线下行、HV20 ≥ 30%、RSI14 和 21 均低于40、50日广度收缩各记一项。0–1 项低，2 项中，3 项高，4–5 项极高。这是观察规则，不是下跌概率，不改变上方五项评分。</p>
      <p>广度为站上均线的证券数 / 有效数。<a href="https://www.slickcharts.com/nasdaq100" target="_blank" rel="noreferrer">名单</a>共 {b.total} 只{b.seed ? "（备用名单 "+b.seed+"）" : ""}。缺行情或上市不足不纳入，覆盖低于90%不计算；变化按当前成分的共同样本比较。</p>
      <p>VIX {number(v.vix,2)}。比值大于1为倒挂；VXN 分位按最近756个交易日计算。行情来自 Yahoo Finance 与 Cboe，缺同日数据留空。</p>
    </details>
  </section>;
}

export function PositionPanel({data:x, fallback}:Props & {fallback:Report["ndx_52_week"]}) {
  const p = x?.position;
  const match = p && (!fallback || x!.day >= fallback.date);
  const y = match ? p.year.drop : fallback?.drawdown_pct;
  const latest = match ? p.latest : fallback?.latest;
  const label = !finite(y) ? "暂无数据" : y === 0 ? "位于高点" : y < 5 ? "正常波动" : y < 10 ? "小幅回调" : y < 15 ? "明显调整" : y < 20 ? "深度调整" : y < 30 ? "熊市级回撤" : "极端回撤";
  return <section className="section-block study" id="position">
    {heading("INDEX DRAWDOWN","纳指100回撤",match ? x!.day : fallback?.date)}
    <p>收盘 {number(latest,2)} · {label}</p>
    <div className="study-grid">
      <div><small>距离52周高点</small><b>{y === 0 ? "高点 "+number(latest,2) : finite(y) ? pc(-y,2) : "—"}</b><span>{match ? p.year.date : "近252日"} · {number(match ? p.year.high : fallback?.high,2)}</span></div>
      <div><small>距离历史收盘高点</small><b>{match && p.long ? pc(-p.long.drop,2) : "—"}</b><span>{match && p.long ? p.long.date+" · "+number(p.long.high,2) : "等待完整历史"}</span></div>
    </div>
    {match && <p>历史行情始于 {p.since}，两项均按收盘价计算。</p>}
  </section>;
}

export function FollowUp({info}: {info?:Review}) {
  if (!info) return <div className="follow"><p>等待行情核对</p></div>;
  return <div className="follow">
    {info.status && <p className="study-warn">{info.status} · 不计入统计{info.entry && "，以下仅回看"}</p>}
    {info.entry ? <><p>次日开盘 {info.entry} · 已过 {info.elapsed} 个交易日</p>
      <div className="follow-grid">{horizons.map(d => {
        const result = info.returns[d];
        return <div key={d}><small>{d}日</small><b className={tint(result?.gain)}>{result ? sign(result.gain) : "待满期"}</b>
          {result && <small>最低 {pc(result.low)}</small>}</div>;
      })}</div></> : !info.status && <p>等待下个交易日</p>}
  </div>;
}

function Metrics({s,days}:{s:Stats;days:number}) {
  if (!s.n) return <p className="study-empty">暂无完成 {days} 个交易日且通过时间校验的样本。</p>;
  const fields = [
    ["上涨比例",pc(s.win)],["平均收益",sign(s.avg)],["中位收益",sign(s.median)],
    ["曾亏损 ≥5%",pc(s.loss5)],["曾亏损 ≥10%",pc(s.loss10)],["最差浮亏",pc(s.worst,2)],
    ...(days > 5 ? [["同期定投",sign(s.dca)],["平均超额",sign(s.excess," 个百分点")]] : []),
  ];
  return <div className="metric-grid">{fields.map(([k,v])=><div key={k}><small>{k}</small><b>{v}</b></div>)}</div>;
}

const labels:Record<string,string> = {
  v2:"V2 · 全部信号",standard:"60–79 分",high:"80 分及以上",early:"2000–2012",late:"2013 至今",deep:"回撤至少 10%",
  all:"V2 · 全部记录",regular:"V2 · 60–79 分",strong:"V2 · 80 分及以上",legacy:"旧版五项 · 单独统计",
  rsi:"RSI6 跌破 30",above:"跌破 30 · MA200 及以上",below:"跌破 30 · MA200 下方",extreme:"RSI6 降至 20 及以下"
};
export function Studies({data:x}:Props) {
  const [days,setDays] = useState(20);
  const [live,setLive] = useState(false);
  const [selected,setSelected] = useState("v2");
  if (!x) return <section className="section-block study">{heading("SIGNAL REVIEW","信号表现")}<p>等待回测更新</p></section>;
  const groups = (live ? x.live : x.study)[days];
  const selectedStats = groups[selected];
  const excluded = Object.values(x.details).filter(i=>!!i.status).length;
  return <section className="section-block study" id="backtest">
    {heading("SIGNAL REVIEW","信号表现",x.day)}
    <div className="study-choices">{[false,true].map(b=><button key={String(b)} aria-pressed={live===b} onClick={()=>{setLive(b);setSelected(b ? "all":"v2");}}>{b ? "实际信号 · 180天":"策略回测 · V2"}</button>)}</div>
    <div className="study-choices periods">{horizons.map(d=><button key={d} aria-pressed={days===d} onClick={()=>setDays(d)}>{d}日</button>)}</div>
    <label className="study-select"><select aria-label="查看分组" value={selected} onChange={e=>setSelected(e.target.value)}>{Object.keys(groups).map(k=><option key={k} value={k}>{labels[k]}</option>)}</select><b>{selectedStats.n} 次</b></label>
    <Metrics s={selectedStats} days={days}/>
    <p>{live ? "连续买入只统计首次，未满期不计。"+excluded+" 条记录未通过校验，仍可在下方查看。" : "V2 按 QQQ 和 VIX 收盘信号模拟。高分不代表风险更低；不同持有期分别去重。"}</p>
    <details><summary>分组比较与计算方法</summary>
      {!live && <p>V2 从 {x.study_meta.start} 起，覆盖 {x.study_meta.tested} 个收盘日，跳过 {x.study_meta.skipped} 日。首次触发 {x.study_meta.count} 次，最近五次：{x.study_meta.recent.join("、")}。模拟记录不等同于实际提醒。</p>}
      <div className="study-compare"><div><span>分组</span><span>样本</span><span>上涨</span><span>均值</span></div>
        {Object.entries(groups).map(([k,s])=><div key={k}><span>{labels[k]}</span><span>{s.n}</span><span>{pc(s.win)}</span><span>{sign(s.avg)}</span></div>)}</div>
      <p>按信号次日 QQQ 复权开盘进入，第 {days} 个交易日收盘结束。最低收益取期间每日收盘相对入场价的最差浮亏，非盘中跌幅。同期定投将等额本金每5个交易日投入一份，到期一并计价。均不计费用、税费和闲置利息。</p>
      <p>实际记录要求美东16:30至下一开盘之前落库，不同信号持有期可能重叠。旧版记录与 V2 分开。模拟按首次满足全部条件触发，同一规则持有期内不重复；只用当时的行情。不代表账户年化或长期定投收益。历史表现不代表未来。</p>
    </details>
  </section>;
}
