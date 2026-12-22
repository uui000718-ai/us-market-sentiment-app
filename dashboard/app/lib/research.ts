export const horizons = [5, 20, 60, 120] as const;
export type Stats = {n:number; win?:number; avg?:number; median?:number; loss5?:number; loss10?:number; worst?:number; dca?:number; excess?:number};
export type Review = {status:string; entry?:string; elapsed?:number; returns:Record<number, {gain:number; low:number}>};
type Peak = {high:number; date:string; drop:number};
type Maybe = number | null;
export type Research = {
  schema_version:2; day:string; fetched_at:string;
  study_meta:{start:string;count:number;skipped:number;tested:number;recent:string[]};
  trend: {label:string; ma:number; close:number; bias:number; slope:number; hv:number; rsi14:number; rsi21:number};
  risk: {level:string|null; flags:string[]};
  vol: {vix:number; vxn:Maybe; pct:Maybe; spread:Maybe; vix3m:Maybe; ratio:Maybe};
  breadth: {total:number; seed:string|null; common:number; delta:Maybe; windows:Record<number, {pct:Maybe; above:number; valid:number}>};
  position: {since:string; latest:number; year:Peak; long:Peak|null}|null;
  details:Record<string,Review>;
  study:Record<number, Record<string, Stats>>;
  live:Record<number, Record<string, Stats>>;
};

export function validResearch(value: unknown): value is Research {
  if (!value || typeof value !== "object") return false;
  const x = value as Research;
  const num = Number.isFinite;
  const optional = (n: unknown) => n === null || num(n);
  const stats = (s: Stats) => s && Number.isInteger(s.n) && s.n >= 0 &&
    (!s.n || [s.win,s.avg,s.median,s.loss5,s.loss10,s.worst,s.dca,s.excess].every(num));
  const peak = (p: Peak) => p && typeof p.date === "string" && num(p.high) && num(p.drop);
  const t = x.trend, v = x.vol, b = x.breadth;
  return x.schema_version === 2 && /^\d{4}-\d{2}-\d{2}$/.test(x.day) && num(Date.parse(x.fetched_at))
    && !!x.study_meta && typeof x.study_meta.start === "string" && Array.isArray(x.study_meta.recent)
    && [x.study_meta.tested,x.study_meta.count,x.study_meta.skipped].every(num)
    && !!t && typeof t.label === "string" && [t.ma,t.close,t.slope,t.bias,t.hv,t.rsi14,t.rsi21].every(num)
    && !!x.risk && Array.isArray(x.risk.flags) && x.risk.flags.every(f=>typeof f === "string")
    && [null,"低","中","高","极高"].includes(x.risk.level)
    && !!v && num(v.vix) && [v.vxn,v.pct,v.spread,v.vix3m,v.ratio].every(optional)
    && !!b && num(b.total) && num(b.common) && optional(b.delta) && (!b.seed || typeof b.seed === "string")
    && [20,50,200].every(d => {
      const w = b.windows?.[d];
      return w && optional(w.pct) && num(w.valid) && num(w.above) && w.above <= w.valid && w.valid <= b.total;
    })
    && (x.position === null || (!!x.position && num(x.position.latest) && typeof x.position.since === "string"
      && peak(x.position.year) && (x.position.long === null || peak(x.position.long))))
    && !!x.details && Object.values(x.details).every(r => r && typeof r.status === "string" && (!r.entry || typeof r.entry === "string")
      && r.returns && Object.values(r.returns).every(s=>s && num(s.gain) && num(s.low)))
    && horizons.every(d => ["v2","standard","high","early","late","deep","rsi","above","below","extreme"].every(key => stats(x.study?.[d]?.[key]))
      && ["all","regular","strong","legacy"].every(key => stats(x.live?.[d]?.[key])));
}
