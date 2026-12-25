/**
 * 관리자 분석 도구(2026-12-26)의 셈. 화면(app/admin/StatsLab.tsx)과 내려받기(app/admin/stats/extract)가 같이 쓴다.
 *
 * 집계 함수(sql/019)는 "구간 × 기준 하나"만 세어 준다. 채널 × 도착 화면 갈래, 요일 × 시간대처럼 두 기준을 겹쳐 보려면
 * 줄 단위 자료가 있어야 해서, 고른 기간의 기록을 한 번 내려받아 브라우저에서 나눠 센다. 서버와 DB 는 내려받을 때만
 * 일하고, 그 뒤 기준을 바꾸거나 거르는 일은 브라우저 안에서 끝난다.
 * 기록에는 사람을 가리키는 값이 없다(IP·브라우저 정보를 남기지 않고, 나이는 10년 단위).
 */
export type LabSrc = "visit" | "search";
export const LAB_SRC_LABEL: Record<LabSrc, string> = { visit: "방문", search: "검색(조건 조회)" };
export const LAB_UNIT: Record<LabSrc, string> = { visit: "명", search: "건" };

/** 내려받는 표와 칸. 서버는 이 순서대로 값을 담아 보낸다(맨 앞은 시각). */
export const LAB_TABLE: Record<LabSrc, string> = { visit: "visit_log", search: "search_log" };
export const LAB_COLS: Record<LabSrc, readonly string[]> = {
  visit: ["channel", "ref_host", "term", "landing", "utm_source", "utm_campaign"],
  search: ["kind", "sido", "sigungu", "age_band", "employment", "entry", "biz_target", "n_results"],
};
/** 한 줄: [UTC 초, ...LAB_COLS 순서의 값]. */
export type LabWire = (string | number | null)[];
/** 한 번에 읽는 줄 수의 위. 넘으면 기간을 줄여 달라고 한다. */
export const LAB_MAX_ROWS = 60000;

/** 나눠 보는 기준. time 이 있으면 날짜에서 나온 기준이다(빈 칸도 0 으로 보이고, 하루 평균의 날수가 달라진다). */
export type LabDim = { key: string; label: string; time?: "day" | "week" | "month" | "dow" | "hour" };
const TIME_DIMS: LabDim[] = [
  { key: "day", label: "날짜", time: "day" },
  { key: "week", label: "주(월요일부터)", time: "week" },
  { key: "month", label: "월", time: "month" },
  { key: "dow", label: "요일", time: "dow" },
  { key: "hour", label: "시간대", time: "hour" },
];
export const LAB_DIMS: Record<LabSrc, LabDim[]> = {
  visit: [
    ...TIME_DIMS,
    { key: "channel", label: "채널" }, { key: "site", label: "사이트(리퍼러)" }, { key: "category", label: "도착 화면 갈래" },
    { key: "landing", label: "도착 화면" }, { key: "term", label: "검색어" }, { key: "campaign", label: "캠페인" }, { key: "utm_source", label: "utm 출처" },
  ],
  search: [
    ...TIME_DIMS,
    { key: "kind", label: "갈래" }, { key: "entry", label: "조회 방식" }, { key: "sido", label: "지역" }, { key: "sigungu", label: "시·군·구" },
    { key: "age_band", label: "나이대" }, { key: "employment", label: "취업상태" }, { key: "zero", label: "결과 0건 여부" }, { key: "biz_target", label: "사업체 대상" },
  ],
};

/** 한 줄의 기록. t 는 UTC ms, f 는 기준별 값(이미 읽기 좋게 바꾼 것). */
export type LabRec = { t: number; f: Record<string, string> };

const DOW = ["월", "화", "수", "목", "금", "토", "일"];
const pad = (n: number) => String(n).padStart(2, "0");

/** 한국 시각으로 본 날짜 정보. 한국은 서머타임이 없어 9시간을 더해 UTC 로 읽으면 된다. */
export function kstParts(ms: number): { day: string; week: string; month: string; dow: string; hour: string } {
  const k = new Date(ms + 9 * 3600_000);
  const day = k.toISOString().slice(0, 10);
  const di = (k.getUTCDay() + 6) % 7;
  const week = new Date(Date.UTC(k.getUTCFullYear(), k.getUTCMonth(), k.getUTCDate() - di)).toISOString().slice(0, 10);
  return { day, week, month: day.slice(0, 7), dow: DOW[di], hour: `${pad(k.getUTCHours())}시` };
}

/** 도착 화면의 갈래. sql/019 admin_stat_series 의 category 와 같은 셈이어야 두 화면의 숫자가 맞는다. */
export function landingCategory(p: string | null | undefined): string {
  if (!p || p === "/") return "첫 화면";
  if (/^\/jobs\/org/.test(p)) return "채용·기관";
  if (/^\/jobs\/region/.test(p)) return "채용·지역";
  if (/^\/jobs\/a?[0-9]/.test(p)) return "채용·공고";
  if (/^\/jobs/.test(p)) return "채용·목록";
  if (/^\/p\//.test(p)) return "지원사업·상세";
  if (/^\/(area|topic|policies|find|business)/.test(p)) return "지원사업·목록";
  if (/^\/license/.test(p)) return "자격증";
  if (/^\/housing/.test(p)) return "주거";
  if (/^\/(blog|story)/.test(p)) return "글";
  if (/^\/(agency|orgs|map)/.test(p)) return "공공기관·지도";
  return "기타";
}

/** 기록에 남은 주소는 %EC%84%9C 꼴이라 읽을 수 없다. 한글로 풀고, 못 풀면 그대로. */
export function prettyPath(v: string): string {
  try { return /%[0-9A-Fa-f]{2}/.test(v) ? decodeURIComponent(v) : v; } catch { return v; }
}

const str = (v: string | number | null | undefined, none = "(없음)") => (v === null || v === undefined || v === "" ? none : String(v));

/** 서버가 보낸 한 줄을 기준별 값으로 푼다. */
export function toRec(src: LabSrc, w: LabWire): LabRec {
  const t = Number(w[0]) * 1000;
  const f: Record<string, string> = { ...kstParts(t) };
  if (src === "visit") {
    const channel = w[1], refHost = w[2], term = w[3], landing = w[4], utmSource = w[5], utmCampaign = w[6];
    f.channel = str(channel);
    f.site = refHost ? String(refHost) : channel === "직접 유입" ? "(직접)" : str(channel);
    f.category = landingCategory(typeof landing === "string" ? landing : null);
    f.landing = prettyPath(typeof landing === "string" && landing ? landing : "/");
    f.term = str(term);
    f.campaign = str(utmCampaign);
    f.utm_source = str(utmSource);
  } else {
    const kind = w[1], sido = w[2], sigungu = w[3], age = w[4], emp = w[5], entry = w[6], biz = w[7], n = w[8];
    f.kind = kind === "welfare" ? "복지" : kind === "business" ? "기업" : str(kind);
    f.sido = str(sido, "(전국)");
    f.sigungu = sigungu ? `${str(sido, "")} ${sigungu}`.trim() : "(안 고름)";
    f.age_band = str(age);
    f.employment = str(emp);
    f.entry = str(entry);
    f.biz_target = str(biz);
    f.zero = n === 0 ? "결과 0건" : "결과 있음";
  }
  return { t, f };
}

/** 기간 안의 날. 날짜에서 나온 기준의 빈 칸을 채우고 하루 평균의 날수를 세는 데 쓴다. */
export type DayInfo = { day: string; week: string; month: string; dow: string };
export function daysOf(from: number, to: number): DayInfo[] {
  const out: DayInfo[] = [];
  for (let t = from; t < to && out.length < 800; t += 86400_000) {
    const p = kstParts(t);
    out.push({ day: p.day, week: p.week, month: p.month, dow: p.dow });
  }
  return out;
}

/** 날짜에서 나온 기준의 값을 차례대로(기록이 없는 칸도 빠짐없이). */
export function timeKeys(dim: LabDim, days: DayInfo[]): string[] {
  if (dim.time === "hour") return Array.from({ length: 24 }, (_, h) => `${pad(h)}시`);
  if (dim.time === "dow") return DOW.filter((d) => days.some((x) => x.dow === d));
  const k: "day" | "week" | "month" = dim.time === "week" ? "week" : dim.time === "month" ? "month" : "day";
  const seen = new Set<string>();
  const out: string[] = [];
  for (const d of days) { const v = d[k]; if (!seen.has(v)) { seen.add(v); out.push(v); } }
  return out;
}

/** 거르기. only 는 그 값들만, except 는 그 값들을 빼고. */
export type LabFilter = { dim: string; mode: "only" | "except"; values: string[] };
export function applyFilters(recs: LabRec[], filters: LabFilter[]): LabRec[] {
  if (!filters.length) return recs;
  return recs.filter((r) => filters.every((f) => {
    const hit = f.values.includes(r.f[f.dim]);
    return f.mode === "only" ? hit : !hit;
  }));
}

/** 날짜·주·월·요일로 거르면 날도 그만큼 줄어야 하루 평균이 맞다(월요일만 남겼으면 월요일 수로 나눈다). */
export function filterDays(days: DayInfo[], filters: LabFilter[]): DayInfo[] {
  const fs = filters.filter((f) => f.dim === "day" || f.dim === "week" || f.dim === "month" || f.dim === "dow");
  if (!fs.length) return days;
  return days.filter((d) => fs.every((f) => {
    const hit = f.values.includes(d[f.dim as keyof DayInfo]);
    return f.mode === "only" ? hit : !hit;
  }));
}

export const OTHER = "(기타)";
export const ALL = "전체";
const SEP = "\u0001";

/** 행 × 열로 센 표. 열 기준이 없으면 열은 "전체" 하나. */
export type Pivot = {
  rows: string[]; cols: string[];
  cell: Map<string, number>; rowTotal: Map<string, number>; colTotal: Map<string, number>;
  total: number;
  /** (기타)로 묶인 값의 개수. */
  hiddenRows: number; hiddenCols: number;
};

function keep(dim: LabDim, totals: Map<string, number>, top: number, days: DayInfo[]): { keys: string[]; hidden: number } {
  if (dim.time) return { keys: timeKeys(dim, days), hidden: 0 };
  const sorted = [...totals.entries()].sort((a, b) => b[1] - a[1] || (a[0] < b[0] ? -1 : 1)).map(([k]) => k);
  if (sorted.length <= top) return { keys: sorted, hidden: 0 };
  return { keys: [...sorted.slice(0, top), OTHER], hidden: sorted.length - top };
}

export function pivot(recs: LabRec[], rowDim: LabDim, colDim: LabDim | null, days: DayInfo[], topRows: number, topCols: number): Pivot {
  const rt = new Map<string, number>();
  const ct = new Map<string, number>();
  for (const r of recs) {
    const rk = r.f[rowDim.key];
    rt.set(rk, (rt.get(rk) ?? 0) + 1);
    if (colDim) { const ck = r.f[colDim.key]; ct.set(ck, (ct.get(ck) ?? 0) + 1); }
  }
  const R = keep(rowDim, rt, topRows, days);
  const C = colDim ? keep(colDim, ct, topCols, days) : { keys: [ALL], hidden: 0 };
  const rset = new Set(R.keys);
  const cset = new Set(C.keys);
  const cell = new Map<string, number>();
  const rowTotal = new Map<string, number>();
  const colTotal = new Map<string, number>();
  let total = 0;
  for (const r of recs) {
    let rk = r.f[rowDim.key];
    if (!rset.has(rk)) { if (rowDim.time) continue; rk = OTHER; }
    let ck = colDim ? r.f[colDim.key] : ALL;
    if (!cset.has(ck)) { if (colDim && colDim.time) continue; ck = OTHER; }
    const key = rk + SEP + ck;
    cell.set(key, (cell.get(key) ?? 0) + 1);
    rowTotal.set(rk, (rowTotal.get(rk) ?? 0) + 1);
    colTotal.set(ck, (colTotal.get(ck) ?? 0) + 1);
    total++;
  }
  return { rows: R.keys, cols: C.keys, cell, rowTotal, colTotal, total, hiddenRows: R.hidden, hiddenCols: C.hidden };
}

export const cellOf = (p: Pivot, r: string, c: string) => p.cell.get(r + SEP + c) ?? 0;

/**
 * 하루 평균의 분모: 그 칸에 해당하는 날이 기간 안에 며칠인가.
 * 날짜·주·월·요일이 기준이면 그 값에 드는 날만 센다(예: 요일이 "월"이면 기간 안의 월요일 수).
 * 시간대나 채널 같은 기준은 날을 가리지 않으니 기간의 모든 날이다. r·c 가 null 이면 그쪽은 합계 줄이다.
 */
export function dayCounter(days: DayInfo[], rowDim: LabDim, colDim: LabDim | null): (r: string | null, c: string | null) => number {
  const rt = rowDim.time && rowDim.time !== "hour" ? rowDim.time : null;
  const ctm = colDim && colDim.time && colDim.time !== "hour" ? colDim.time : null;
  const memo = new Map<string, number>();
  return (r, c) => {
    const key = `${rt && r !== null ? r : ""}${SEP}${ctm && c !== null ? c : ""}`;
    const hit = memo.get(key);
    if (hit !== undefined) return hit;
    let n = 0;
    for (const d of days) if ((!rt || r === null || d[rt] === r) && (!ctm || c === null || d[ctm] === c)) n++;
    memo.set(key, n);
    return n;
  };
}

export type Measure = "count" | "perDay" | "pctTotal" | "pctRow" | "pctCol";
export const MEASURES: Measure[] = ["count", "perDay", "pctTotal", "pctRow", "pctCol"];
export const MEASURE_LABEL: Record<Measure, string> = { count: "건수", perDay: "하루 평균", pctTotal: "전체에서 %", pctRow: "행 안에서 %", pctCol: "열 안에서 %" };

/** 표 한 칸의 값. r 이나 c 가 null 이면 합계 줄·합계 칸이다. */
export function measured(p: Pivot, days: (r: string | null, c: string | null) => number, m: Measure, r: string | null, c: string | null): number {
  const n = r === null ? (c === null ? p.total : p.colTotal.get(c) ?? 0) : c === null ? p.rowTotal.get(r) ?? 0 : cellOf(p, r, c);
  if (m === "count") return n;
  if (m === "perDay") { const d = days(r, c); return d ? n / d : 0; }
  const base = m === "pctTotal" ? p.total : m === "pctRow" ? (r === null ? p.total : p.rowTotal.get(r) ?? 0) : c === null ? p.total : p.colTotal.get(c) ?? 0;
  return base ? (n / base) * 100 : 0;
}

/** 날짜별 건수와 그 흩어짐. 기록이 없는 날은 0 으로 센다. */
export type DayStat = {
  days: number; sum: number; mean: number; median: number; sd: number;
  min: number; minDay: string; max: number; maxDay: string;
  /** 평일·주말 하루 평균. 그런 날이 없으면 null. */
  weekday: number | null; weekend: number | null;
  /** 끝 7일과 그 앞 7일의 하루 평균. 14일이 안 되면 null. */
  last7: number | null; prev7: number | null;
};
export function dayStats(recs: LabRec[], days: DayInfo[]): { series: { day: string; n: number }[]; stat: DayStat | null } {
  const m = new Map<string, number>(days.map((d): [string, number] => [d.day, 0]));
  for (const r of recs) { const n = m.get(r.f.day); if (n !== undefined) m.set(r.f.day, n + 1); }
  const series = days.map((d) => ({ day: d.day, n: m.get(d.day) ?? 0 }));
  if (!series.length) return { series, stat: null };
  const v = series.map((x) => x.n);
  const avg = (a: number[]) => (a.length ? a.reduce((x, y) => x + y, 0) / a.length : null);
  const sum = v.reduce((a, b) => a + b, 0);
  const mean = sum / v.length;
  const sorted = [...v].sort((a, b) => a - b);
  const median = sorted.length % 2 ? sorted[(sorted.length - 1) / 2] : (sorted[sorted.length / 2 - 1] + sorted[sorted.length / 2]) / 2;
  const sd = Math.sqrt(v.reduce((a, b) => a + (b - mean) ** 2, 0) / v.length);
  let lo = 0, hi = 0;
  v.forEach((x, i) => { if (x < v[lo]) lo = i; if (x > v[hi]) hi = i; });
  const ofWeek = (weekend: boolean) => avg(v.filter((_, i) => (days[i].dow === "토" || days[i].dow === "일") === weekend));
  return {
    series,
    stat: {
      days: v.length, sum, mean, median, sd,
      min: v[lo], minDay: series[lo].day, max: v[hi], maxDay: series[hi].day,
      weekday: ofWeek(false), weekend: ofWeek(true),
      last7: v.length >= 14 ? avg(v.slice(-7)) : null, prev7: v.length >= 14 ? avg(v.slice(-14, -7)) : null,
    },
  };
}

/** 여러 값 가운데 가장 큰 값. 칸이 많을 때 Math.max(...값들) 은 인자 수 한도에 걸릴 수 있어 돌면서 센다. */
export function maxOf(values: number[], floor = 0): number {
  let m = floor;
  for (const v of values) if (v > m) m = v;
  return m;
}

/**
 * 표를 CSV 글로. 엑셀이 한글을 바로 읽게 BOM 을 붙인다.
 * 검색어·리퍼러는 바깥에서 들어온 글이다. =, +, -, @ 로 시작하면 엑셀이 수식으로 읽으므로 앞에 ' 를 붙여 글자로 둔다.
 */
export function csvOf(table: (string | number)[][]): string {
  const esc = (v: string | number) => {
    let s = String(v);
    if (typeof v === "string" && /^[=+\-@\t\r]/.test(s)) s = `'${s}`;
    return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  return "\uFEFF" + table.map((row) => row.map(esc).join(",")).join("\r\n");
}
