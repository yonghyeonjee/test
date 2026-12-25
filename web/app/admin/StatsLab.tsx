"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { FIRST_DAY, PRESETS, STAT_FIXED, STAT_PALETTE, customRange, kstDay, kstStart, presetRange, type Range } from "@/lib/adminStats";
import {
  ALL, LAB_DIMS, LAB_MAX_ROWS, LAB_SRC_LABEL, LAB_UNIT, MEASURES, MEASURE_LABEL, OTHER,
  applyFilters, csvOf, dayCounter, dayStats, daysOf, filterDays, kstParts, maxOf, measured, pivot, toRec,
  type LabDim, type LabFilter, type LabRec, type LabSrc, type LabWire, type Measure,
} from "@/lib/adminLab";

/**
 * 관리자 분석 도구(2026-12-26). 방문·검색 기록을 행 기준 × 열 기준 × 값으로 나눠 본다 — 채널 × 도착 화면 갈래,
 * 요일 × 시간대처럼 두 기준을 겹치는 것은 위 통계 한 판(집계 함수 하나에 기준 하나)으로는 볼 수 없었다.
 *
 * 평소에는 쓰지 않는 도구라 자원을 아낀다: 설정에서 켜야 탭이 생기고, "불러오기"를 눌러야 자료를 읽는다.
 * 읽은 뒤에 기준을 바꾸고 거르는 일은 브라우저 안에서 끝나 서버·DB 를 다시 부르지 않는다(셈은 lib/adminLab).
 * 표의 값을 누르면 그 값만 남기고(한 번 더 누르면 풀림), 남긴 채로 행 기준을 바꾸면 그 안을 다시 나눠 본다.
 */

type Loaded = { range: Range; recs: LabRec[]; at: number; capped: boolean };
type Chart = "bar" | "line" | "none";
type View = { row: string; col: string; measure: Measure; chart: Chart };

const DEFAULT_VIEW: Record<LabSrc, View> = {
  visit: { row: "day", col: "channel", measure: "count", chart: "bar" },
  search: { row: "day", col: "kind", measure: "count", chart: "bar" },
};

const QUICK: ({ label: string; src: LabSrc } & View)[] = [
  { label: "날짜별 채널", src: "visit", row: "day", col: "channel", measure: "count", chart: "bar" },
  { label: "요일 × 시간대", src: "visit", row: "dow", col: "hour", measure: "perDay", chart: "none" },
  { label: "채널별 도착 갈래", src: "visit", row: "channel", col: "category", measure: "pctRow", chart: "bar" },
  { label: "도착 화면 순위", src: "visit", row: "landing", col: "", measure: "count", chart: "bar" },
  { label: "유입 사이트 × 도착 갈래", src: "visit", row: "site", col: "category", measure: "count", chart: "bar" },
  { label: "검색: 지역 × 나이대", src: "search", row: "sido", col: "age_band", measure: "count", chart: "bar" },
  { label: "검색: 결과 0건 흐름", src: "search", row: "day", col: "zero", measure: "count", chart: "line" },
];

const CHART_LABEL: Record<Chart, string> = { bar: "막대", line: "선", none: "표만" };
const DAY_DIM: LabDim = { key: "day", label: "날짜", time: "day" };
const DAY_MS = 86400_000;

function keyLabel(dim: LabDim, k: string, short = false): string {
  if (dim.time === "day") { const [, mm, dd] = k.split("-"); return short ? `${Number(mm)}.${dd}` : `${Number(mm)}.${dd} ${kstParts(kstStart(k)).dow}`; }
  if (dim.time === "week") { const [, mm, dd] = k.split("-"); return `${Number(mm)}.${dd}~`; }
  if (dim.time === "month") return `${k.slice(2, 4)}년 ${Number(k.slice(5, 7))}월`;
  return k;
}

const clock = (t: number) => new Intl.DateTimeFormat("ko-KR", { timeZone: "Asia/Seoul", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(new Date(t));

function download(name: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url; a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function Seg<T extends string>({ value, items, onPick }: { value: T; items: { v: T; t: string }[]; onPick: (v: T) => void }) {
  return (
    <div className="flex flex-wrap gap-1">
      {items.map((it) => (
        <button key={it.v} type="button" onClick={() => onPick(it.v)} aria-pressed={it.v === value}
          className={`rounded-pill px-2.5 py-1 text-[12.5px] font-semibold transition-colors ${it.v === value ? "bg-ink text-white" : "bg-ground text-ink2 hover:bg-brandSoft hover:text-brand"}`}>
          {it.t}
        </button>
      ))}
    </div>
  );
}

function Pick({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: React.ReactNode }) {
  return (
    <label className="inline-flex items-center gap-1.5 text-xs">
      <span className="font-bold text-muted">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} className="field w-auto px-2 py-1 text-xs">{children}</select>
    </label>
  );
}

export default function StatsLab() {
  const [src, setSrc] = useState<LabSrc>("visit");
  const [preset, setPreset] = useState("30d");
  const [custom, setCustom] = useState<{ from: string; to: string }>({ from: kstDay(Date.now() - 29 * DAY_MS), to: kstDay(Date.now()) });
  const [skipToday, setSkipToday] = useState(true);
  const [data, setData] = useState<Partial<Record<LabSrc, Loaded>>>({});
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<View>(DEFAULT_VIEW.visit);
  const [topRows, setTopRows] = useState(20);
  const [filters, setFilters] = useState<LabFilter[]>([]);
  const ctl = useRef<AbortController | null>(null);
  useEffect(() => () => ctl.current?.abort(), []);

  // 읽어 올 기간. 오늘은 아직 지나가는 중이라 하루 평균·중앙값을 끌어내린다 — 이틀 이상을 볼 때는 빼는 것이 기본.
  const want: Range = useMemo(() => {
    const now = Date.now();
    const today = kstStart(kstDay(now));
    const cut = (r: Range): Range => (skipToday && r.to > today && today - r.from >= DAY_MS ? { from: r.from, to: today } : r);
    if (preset === "custom") return cut(customRange(custom.from, custom.to));
    // 며칠짜리 기간은 오늘을 빼도 날수가 그대로이게 하루 앞당겨 잡는다(30일 = 어제까지의 30일).
    const p = PRESETS.find((x) => x.key === preset);
    if (skipToday && p && typeof p.days === "number" && p.days > 1) return presetRange(preset, now - DAY_MS);
    return cut(presetRange(preset, now));
  }, [preset, custom, skipToday]);

  const load = async () => {
    ctl.current?.abort();
    const c = new AbortController();
    ctl.current = c;
    const s = src, range = want;
    setBusy(true); setError(null); setProgress(0);
    try {
      const recs: LabRec[] = [];
      let after = 0, capped = false;
      for (;;) {
        const qs = new URLSearchParams({ src: s, from: new Date(range.from).toISOString(), to: new Date(range.to).toISOString(), after: String(after) });
        const r = await fetch(`/admin/stats/extract?${qs}`, { signal: c.signal, cache: "no-store" });
        const j = (await r.json()) as { rows?: LabWire[]; next?: number | null; error?: string };
        if (!r.ok) throw new Error(j.error ?? r.statusText);
        for (const w of j.rows ?? []) recs.push(toRec(s, w));
        setProgress(recs.length);
        if (j.next === null || j.next === undefined) break;
        if (recs.length >= LAB_MAX_ROWS) { capped = true; break; }
        after = j.next;
      }
      setData((d) => ({ ...d, [s]: { range, recs, at: Date.now(), capped } }));
    } catch (e: unknown) {
      if ((e as Error).name !== "AbortError") setError((e as Error).message);
    } finally {
      if (ctl.current === c) setBusy(false);
    }
  };

  const dims = LAB_DIMS[src];
  const cur = data[src];
  const anyLoaded = !!(data.visit || data.search);
  const rowDim = dims.find((d) => d.key === view.row) ?? dims[0];
  const colDim = view.col && view.col !== rowDim.key ? dims.find((d) => d.key === view.col) ?? null : null;
  const live = useMemo(() => filters.filter((f) => dims.some((d) => d.key === f.dim)), [filters, dims]);
  const days = useMemo(() => (cur ? filterDays(daysOf(cur.range.from, cur.range.to), live) : []), [cur, live]);
  const recs = useMemo(() => (cur ? applyFilters(cur.recs, live) : []), [cur, live]);
  const pv = useMemo(() => pivot(recs, rowDim, colDim, days, topRows, 8), [recs, rowDim, colDim, days, topRows]);
  const counter = useMemo(() => dayCounter(days, rowDim, colDim), [days, rowDim, colDim]);
  const { series, stat } = useMemo(() => dayStats(recs, days), [recs, days]);

  const m = view.measure;
  const unit = LAB_UNIT[src];
  // 열마다 따로 100% 인 값은 쌓아 올릴 수 없다. 그때는 선으로 그린다.
  const chart: Chart = view.chart === "bar" && m === "pctCol" && colDim ? "line" : view.chart;
  const val = (r: string | null, c: string | null) => measured(pv, counter, m, r, c);
  const fmt = (v: number) => (m === "count" ? Math.round(v).toLocaleString("ko-KR") : m === "perDay" ? v.toLocaleString("ko-KR", { minimumFractionDigits: 1, maximumFractionDigits: 1 }) : `${v.toFixed(1)}%`);
  const one = (v: number | null, digits = 1) => (v === null ? "–" : v.toLocaleString("ko-KR", { minimumFractionDigits: digits, maximumFractionDigits: digits }));
  const color = (c: string, i: number) => STAT_FIXED[c] ?? STAT_PALETTE[i % STAT_PALETTE.length];

  const pickSrc = (s: LabSrc) => { setSrc(s); setView(DEFAULT_VIEW[s]); };
  const setRow = (k: string) => setView((v) => ({ ...v, row: k, col: v.col === k ? "" : v.col }));
  const setCol = (k: string) => setView((v) => ({ ...v, col: k === v.row ? "" : k }));
  const swap = () => setView((v) => (v.col ? { ...v, row: v.col, col: v.row } : v));
  // 값을 누르면 그 값만 남긴다. 같은 기준의 다른 값을 누르면 더하고, 이미 남긴 값을 누르면 뺀다.
  const toggleFilter = (dim: LabDim, value: string) => {
    if (value === OTHER || value === ALL) return;
    setFilters((fs) => {
      const at = fs.findIndex((f) => f.dim === dim.key);
      if (at < 0) return [...fs, { dim: dim.key, mode: "only", values: [value] }];
      const f = fs[at];
      const values = f.values.includes(value) ? f.values.filter((x) => x !== value) : [...f.values, value];
      return values.length ? fs.map((x, i) => (i === at ? { ...x, values } : x)) : fs.filter((_, i) => i !== at);
    });
  };

  const stale = !!cur && (cur.range.from !== want.from || cur.range.to !== want.to);
  const timeRow = !!rowDim.time;
  const stackMax = maxOf(pv.rows.map((r) => pv.cols.reduce((a, c) => a + val(r, c), 0)), 1e-9);
  const cellMax = maxOf(pv.rows.flatMap((r) => pv.cols.map((c) => val(r, c))), 1e-9);
  const rowCountMax = maxOf(pv.rows.map((r) => pv.rowTotal.get(r) ?? 0), 1);
  const dense = pv.rows.length > 60;
  const labelEvery = Math.max(1, Math.ceil(pv.rows.length / 12));
  const W = Math.max(640, pv.rows.length * 14), H = 190, PX = 8, PT = 10, PB = 6;
  const xAt = (i: number) => (pv.rows.length > 1 ? PX + (i / (pv.rows.length - 1)) * (W - 2 * PX) : W / 2);
  const yAt = (v: number) => PT + (1 - v / cellMax) * (H - PT - PB);

  // 내려받는 표에는 날짜를 2026-12-26 꼴 그대로 둔다 — 엑셀·Tableau 가 날짜로 읽는다.
  const pivotCsv = () => {
    const num = (v: number) => (m === "count" ? Math.round(v) : Math.round(v * 100) / 100);
    const head: (string | number)[] = [rowDim.label, ...(colDim ? pv.cols : [MEASURE_LABEL[m]]), ...(colDim ? ["합계"] : [])];
    const body = pv.rows.map((r): (string | number)[] => [r, ...pv.cols.map((c) => num(val(r, c))), ...(colDim ? [num(val(r, null))] : [])]);
    const foot: (string | number)[] = ["합계", ...pv.cols.map((c) => num(val(null, c))), ...(colDim ? [num(val(null, null))] : [])];
    download(`분석_${src}_${rowDim.key}${colDim ? "_" + colDim.key : ""}_${kstDay(cur?.range.from ?? Date.now())}.csv`, csvOf([head, ...body, foot]));
  };
  const rawCsv = () => {
    const cols = dims.filter((d) => !d.time);
    const stamp = (t: number) => new Date(t + 9 * 3600_000).toISOString().slice(0, 19).replace("T", " ");
    download(`기록_${src}_${kstDay(cur?.range.from ?? Date.now())}.csv`,
      csvOf([["시각(한국)", "요일", ...cols.map((d) => d.label)], ...recs.map((r): (string | number)[] => [stamp(r.t), r.f.dow, ...cols.map((d) => r.f[d.key])])]));
  };

  return (
    <section className="mt-4" aria-labelledby="lab-h">
      <div className="card p-5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <h2 id="lab-h" className="text-sm font-bold">분석</h2>
          <span className="text-xs text-faint">불러오기를 누를 때만 자료를 읽습니다 · 그 뒤 나누기·거르기는 이 브라우저 안에서</span>
        </div>

        <div className="mt-3 grid gap-3 text-xs sm:grid-cols-[auto_1fr] sm:items-center">
          <span className="font-bold text-muted">자료</span>
          <Seg value={src} items={(Object.keys(LAB_SRC_LABEL) as LabSrc[]).map((s) => ({ v: s, t: LAB_SRC_LABEL[s] }))} onPick={pickSrc} />
          <span className="font-bold text-muted">기간</span>
          <div className="flex flex-wrap items-center gap-2">
            <Seg value={preset} items={[...PRESETS.map((p) => ({ v: p.key, t: p.label })), { v: "custom", t: "직접" }]} onPick={setPreset} />
            {preset === "custom" && (
              <span className="inline-flex items-center gap-1">
                <input type="date" min={FIRST_DAY} value={custom.from} onChange={(e) => setCustom({ ...custom, from: e.target.value })} className="field w-auto px-2 py-1 text-xs" aria-label="시작일" />
                <span className="text-faint">~</span>
                <input type="date" min={FIRST_DAY} value={custom.to} onChange={(e) => setCustom({ ...custom, to: e.target.value })} className="field w-auto px-2 py-1 text-xs" aria-label="끝일" />
              </span>
            )}
            <label className="inline-flex items-center gap-1 text-muted">
              <input type="checkbox" checked={skipToday} onChange={(e) => setSkipToday(e.target.checked)} />
              오늘 빼기(아직 지나가는 날)
            </label>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap items-center gap-3">
          <button type="button" onClick={load} disabled={busy}
            className={`rounded-ctl px-4 py-2 text-[13px] font-semibold text-white disabled:opacity-60 ${stale || !cur ? "bg-brand" : "bg-ink"}`}>
            {busy ? `읽는 중… ${progress.toLocaleString("ko-KR")}줄` : cur ? (stale ? "이 기간으로 다시 불러오기" : "다시 불러오기") : "불러오기"}
          </button>
          <span className="num text-xs text-muted">
            {kstDay(want.from)} ~ {kstDay(want.to - 1)} · {Math.round((want.to - want.from) / DAY_MS)}일
            {cur && ` · 지금 보는 자료: ${kstDay(cur.range.from)} ~ ${kstDay(cur.range.to - 1)}, ${cur.recs.length.toLocaleString("ko-KR")}줄(${clock(cur.at)}에 읽음)`}
          </span>
        </div>
        {error && <p className="mt-3 rounded-ctl bg-red-50 px-3 py-2 text-[13px] text-red-700">{error}</p>}
        {cur?.capped && <p className="mt-3 rounded-ctl bg-amber-50 px-3 py-2 text-[13px] text-amber-800">{LAB_MAX_ROWS.toLocaleString("ko-KR")}줄에서 멈췄습니다. 기간을 줄이면 전부 읽습니다.</p>}
        {!cur && !busy && !error && (
          <p className="mt-4 text-[13px] leading-relaxed text-muted">
            {anyLoaded
              ? `${LAB_SRC_LABEL[src]} 기록은 아직 읽지 않았습니다. 불러오기를 누르면 위 기간의 기록을 읽습니다.`
              : "자료와 기간을 고르고 불러오기를 누르면 시작합니다. 읽어 온 뒤에는 행·열 기준과 값을 바꿔 가며 보고, 표의 값을 눌러 그 값만 남길 수 있습니다."}
          </p>
        )}
      </div>

      {anyLoaded && (
        <div className="card mt-4 p-5">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-xs font-bold text-muted">바로 보기</span>
            {QUICK.map((q) => (
              <button key={q.label} type="button"
                onClick={() => { setSrc(q.src); setView({ row: q.row, col: q.col, measure: q.measure, chart: q.chart }); }}
                className="rounded-pill bg-ground px-2.5 py-1 text-[12.5px] font-semibold text-ink2 transition-colors hover:bg-brandSoft hover:text-brand">
                {q.label}
              </button>
            ))}
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2">
            <Pick label="행" value={rowDim.key} onChange={setRow}>
              {dims.map((d) => <option key={d.key} value={d.key}>{d.label}</option>)}
            </Pick>
            <button type="button" onClick={swap} disabled={!colDim} title="행과 열 바꾸기" aria-label="행과 열 바꾸기"
              className="rounded-pill bg-ground px-2 py-1 text-xs font-semibold text-ink2 transition-colors hover:bg-brandSoft hover:text-brand disabled:opacity-40">⇄</button>
            <Pick label="열" value={colDim ? colDim.key : ""} onChange={setCol}>
              <option value="">(나누지 않음)</option>
              {dims.filter((d) => d.key !== rowDim.key).map((d) => <option key={d.key} value={d.key}>{d.label}</option>)}
            </Pick>
            <Pick label="값" value={m} onChange={(v) => setView((x) => ({ ...x, measure: v as Measure }))}>
              {MEASURES.map((k) => <option key={k} value={k}>{MEASURE_LABEL[k]}</option>)}
            </Pick>
            <Pick label="그래프" value={view.chart} onChange={(v) => setView((x) => ({ ...x, chart: v as Chart }))}>
              {(Object.keys(CHART_LABEL) as Chart[]).map((k) => <option key={k} value={k}>{CHART_LABEL[k]}</option>)}
            </Pick>
            {!timeRow && (
              <Pick label="행 개수" value={String(topRows)} onChange={(v) => setTopRows(Number(v))}>
                {[10, 20, 50, 100].map((n) => <option key={n} value={n}>{n}개</option>)}
              </Pick>
            )}
          </div>
          {live.length > 0 && (
            <div className="mt-3 flex flex-wrap items-center gap-1.5">
              <span className="mr-1 text-xs font-bold text-muted">거르기</span>
              {live.map((f) => {
                const d = dims.find((x) => x.key === f.dim);
                return (
                  <span key={f.dim} className="inline-flex items-center gap-1 rounded-pill bg-brandSoft py-1 pl-2.5 pr-1 text-[12.5px] text-brand">
                    <span className="max-w-[16rem] truncate">{d?.label} {f.mode === "only" ? "=" : "≠"} {f.values.map((v) => (d ? keyLabel(d, v) : v)).join(", ")}</span>
                    <button type="button" title="이 값만 ↔ 이 값 빼고" onClick={() => setFilters((fs) => fs.map((x) => (x.dim === f.dim ? { ...x, mode: x.mode === "only" ? "except" : "only" } : x)))}
                      className="rounded-pill bg-surface px-1.5 text-[11px] font-semibold text-ink2 hover:text-brand">{f.mode === "only" ? "만" : "빼고"}</button>
                    <button type="button" aria-label="거르기 풀기" onClick={() => setFilters((fs) => fs.filter((x) => x.dim !== f.dim))}
                      className="rounded-pill px-1.5 text-[13px] leading-none text-brand hover:text-ink">×</button>
                  </span>
                );
              })}
              <button type="button" onClick={() => setFilters([])} className="text-xs text-muted underline-offset-2 hover:text-brand hover:underline">모두 풀기</button>
            </div>
          )}
        </div>
      )}

      {cur && (
        <>
          {/* 흩어짐: 하루 단위로 본 합계·평균·중앙값·표준편차와 평일·주말, 최근 7일. */}
          {stat && (
            <div className="card mt-4 p-5">
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
                <h3 className="text-[13px] font-bold">하루 단위로 본 숫자</h3>
                <span className="text-[11px] text-faint">거른 뒤의 자료 · {stat.days}일 · 기록이 없는 날은 0 으로 셈</span>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
                {[
                  { k: "합계", v: `${stat.sum.toLocaleString("ko-KR")}${unit}` },
                  { k: "하루 평균", v: one(stat.mean) },
                  { k: "중앙값", v: one(stat.median), s: "날을 줄 세웠을 때 가운데" },
                  { k: "표준편차", v: one(stat.sd), s: stat.mean > 0 ? `평균의 ${((stat.sd / stat.mean) * 100).toFixed(0)}% — 클수록 날마다 들쭉날쭉` : undefined },
                  { k: "가장 많은 날", v: stat.max.toLocaleString("ko-KR"), s: keyLabel(DAY_DIM, stat.maxDay) },
                  { k: "가장 적은 날", v: stat.min.toLocaleString("ko-KR"), s: keyLabel(DAY_DIM, stat.minDay) },
                  { k: "평일 / 주말 하루 평균", v: `${one(stat.weekday)} / ${one(stat.weekend)}` },
                  {
                    k: "최근 7일 하루 평균", v: one(stat.last7),
                    s: stat.last7 === null ? "14일 이상일 때 나옵니다"
                      : stat.prev7 ? `그 앞 7일 ${one(stat.prev7)} (${stat.last7 >= stat.prev7 ? "+" : ""}${(((stat.last7 - stat.prev7) / stat.prev7) * 100).toFixed(0)}%)` : undefined,
                  },
                ].map((t) => (
                  <div key={t.k} className="rounded-card border border-line p-3">
                    <dt className="text-[11px] text-muted">{t.k}</dt>
                    <dd className="num mt-0.5 text-base font-extrabold">{t.v}</dd>
                    {t.s && <dd className="num mt-0.5 text-[11px] text-faint">{t.s}</dd>}
                  </div>
                ))}
              </dl>
              {series.length > 2 && rowDim.key !== "day" && (
                <svg viewBox={`0 0 ${Math.max(series.length - 1, 1)} 40`} preserveAspectRatio="none" className="mt-3 h-10 w-full" role="img" aria-label="날짜별 흐름과 평균선">
                  <polyline fill="none" stroke="#4A6CF7" strokeWidth={1.5} vectorEffect="non-scaling-stroke"
                    points={series.map((x, i) => `${i},${38 - (x.n / Math.max(stat.max, 1)) * 36}`).join(" ")} />
                  <line x1={0} x2={Math.max(series.length - 1, 1)} y1={38 - (stat.mean / Math.max(stat.max, 1)) * 36} y2={38 - (stat.mean / Math.max(stat.max, 1)) * 36}
                    stroke="#9AA3AF" strokeWidth={1} strokeDasharray="3 3" vectorEffect="non-scaling-stroke" />
                </svg>
              )}
            </div>
          )}

          <div className="card mt-4 p-5">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
              <h3 className="text-[13px] font-bold">
                {rowDim.label}{colDim ? ` × ${colDim.label}` : ""} <span className="font-normal text-muted">— {MEASURE_LABEL[m]}</span>
              </h3>
              <span className="flex flex-wrap items-center gap-3 text-xs">
                <button type="button" onClick={pivotCsv} className="text-muted underline-offset-2 hover:text-brand hover:underline">이 표 내려받기(CSV)</button>
                <button type="button" onClick={rawCsv} className="text-muted underline-offset-2 hover:text-brand hover:underline">거른 기록 내려받기(CSV)</button>
              </span>
            </div>

            {pv.total === 0 ? (
              <p className="mt-3 text-sm text-muted">이 조건에는 기록이 없습니다.</p>
            ) : (
              <>
                {colDim && (
                  <ul className="mt-3 flex flex-wrap gap-x-3 gap-y-1 text-[12px] text-ink2">
                    {pv.cols.map((c, i) => (
                      <li key={c} className="inline-flex items-center gap-1">
                        <i className="inline-block h-2.5 w-2.5 rounded-sm" style={{ background: color(c, i) }} />{keyLabel(colDim, c)}
                      </li>
                    ))}
                  </ul>
                )}

                {timeRow && chart === "bar" && (
                  <div className="mt-3 overflow-x-auto pt-8">
                    <div style={{ minWidth: pv.rows.length * (dense ? 5 : 9) }}>
                      <div className={`flex h-44 items-end ${dense ? "gap-px" : "gap-[2px]"}`}>
                        {pv.rows.map((r) => {
                          const sum = pv.cols.reduce((a, c) => a + val(r, c), 0);
                          return (
                            <div key={r} className="group relative flex h-full min-w-0 flex-1 flex-col justify-end">
                              {pv.cols.map((c, i) => { const v = val(r, c); return v > 0 ? <div key={c} style={{ height: `${(v / stackMax) * 100}%`, background: color(c, i) }} className="w-full" /> : null; })}
                              {sum === 0 && <div className="h-[2px] w-full bg-line" />}
                              <span className="pointer-events-none absolute -top-7 left-1/2 z-10 hidden -translate-x-1/2 whitespace-nowrap rounded bg-ink px-1.5 py-0.5 text-[10px] text-white group-hover:block">
                                {keyLabel(rowDim, r)} · {fmt(val(r, null))}
                              </span>
                            </div>
                          );
                        })}
                      </div>
                      <div className={`mt-1 flex text-[10px] text-faint ${dense ? "gap-px" : "gap-[2px]"}`}>
                        {pv.rows.map((r, i) => (
                          <span key={r} className="min-w-0 flex-1 overflow-visible whitespace-nowrap text-center">{i % labelEvery === 0 || i === pv.rows.length - 1 ? keyLabel(rowDim, r, true) : ""}</span>
                        ))}
                      </div>
                    </div>
                  </div>
                )}

                {timeRow && chart === "line" && (
                  <div className="mt-3 overflow-x-auto">
                    <svg viewBox={`0 0 ${W} ${H + 16}`} style={{ minWidth: Math.min(W, 1600), width: "100%" }} role="img" aria-label={`${rowDim.label}별 ${MEASURE_LABEL[m]}`}>
                      <line x1={PX} x2={W - PX} y1={yAt(0)} y2={yAt(0)} stroke="#E5E7EB" />
                      <line x1={PX} x2={W - PX} y1={yAt(cellMax)} y2={yAt(cellMax)} stroke="#E5E7EB" strokeDasharray="3 3" />
                      <text x={PX} y={yAt(cellMax) - 2} fontSize={10} fill="#9AA3AF">{fmt(cellMax)}</text>
                      {pv.cols.map((c, ci) => (
                        <g key={c}>
                          <polyline fill="none" stroke={color(c, ci)} strokeWidth={2} strokeLinejoin="round" points={pv.rows.map((r, i) => `${xAt(i)},${yAt(val(r, c))}`).join(" ")} />
                          {pv.rows.length <= 120 && pv.rows.map((r, i) => (
                            <circle key={r} cx={xAt(i)} cy={yAt(val(r, c))} r={2.5} fill={color(c, ci)}>
                              <title>{`${keyLabel(rowDim, r)} · ${colDim ? keyLabel(colDim, c) + " " : ""}${fmt(val(r, c))}`}</title>
                            </circle>
                          ))}
                        </g>
                      ))}
                      {pv.rows.map((r, i) => (i % labelEvery === 0 || i === pv.rows.length - 1 ? <text key={r} x={xAt(i)} y={H + 12} fontSize={10} fill="#9AA3AF" textAnchor="middle">{keyLabel(rowDim, r, true)}</text> : null))}
                    </svg>
                  </div>
                )}

                <div className="mt-4 max-h-[34rem] overflow-auto">
                  <table className="num w-full border-separate border-spacing-0 text-[12.5px]">
                    <thead>
                      <tr className="text-right text-[11px] text-muted">
                        <th className="sticky left-0 top-0 z-20 bg-surface py-1.5 pr-3 text-left font-semibold">{rowDim.label}</th>
                        {!timeRow && chart !== "none" && <th className="sticky top-0 z-10 bg-surface px-2 text-left font-normal text-faint">건수 막대</th>}
                        {pv.cols.map((c) => (
                          <th key={c} className="sticky top-0 z-10 whitespace-nowrap bg-surface px-2 font-semibold">
                            {colDim
                              ? <button type="button" onClick={() => toggleFilter(colDim, c)} title="이 값만 남기기" className="hover:text-brand">{keyLabel(colDim, c, true)}</button>
                              : MEASURE_LABEL[m]}
                          </th>
                        ))}
                        {colDim && <th className="sticky top-0 z-10 bg-surface px-2 font-semibold">합계</th>}
                      </tr>
                    </thead>
                    <tbody>
                      {pv.rows.map((r) => {
                        const n = pv.rowTotal.get(r) ?? 0;
                        return (
                          <tr key={r} className="text-right">
                            <th className="sticky left-0 z-10 max-w-[14rem] border-t border-line bg-surface py-1.5 pr-3 text-left font-normal sm:max-w-[22rem]">
                              <button type="button" onClick={() => toggleFilter(rowDim, r)} title={`${keyLabel(rowDim, r)} — 이 값만 남기기`} className="block max-w-full truncate text-left hover:text-brand">{keyLabel(rowDim, r)}</button>
                            </th>
                            {!timeRow && chart !== "none" && (
                              <td className="border-t border-line px-2">
                                <span className="flex h-2.5 w-28 overflow-hidden rounded-pill bg-line sm:w-40" aria-hidden>
                                  {pv.cols.map((c, i) => { const v = measured(pv, counter, "count", r, c); return v > 0 ? <span key={c} style={{ width: `${(v / rowCountMax) * 100}%`, background: color(c, i) }} /> : null; })}
                                </span>
                              </td>
                            )}
                            {pv.cols.map((c) => {
                              const v = val(r, c);
                              return <td key={c} className="whitespace-nowrap border-t border-line px-2 py-1.5" style={colDim && v > 0 ? { background: `rgba(74,108,247,${(0.05 + 0.3 * (v / cellMax)).toFixed(3)})` } : undefined}>{n === 0 && v === 0 ? "·" : fmt(v)}</td>;
                            })}
                            {colDim && <td className="whitespace-nowrap border-t border-line px-2 font-semibold">{fmt(val(r, null))}</td>}
                          </tr>
                        );
                      })}
                      <tr className="text-right font-semibold">
                        <th className="sticky left-0 z-10 border-t-2 border-line bg-surface py-1.5 pr-3 text-left">합계</th>
                        {!timeRow && chart !== "none" && <td className="border-t-2 border-line" />}
                        {pv.cols.map((c) => <td key={c} className="whitespace-nowrap border-t-2 border-line px-2 py-1.5">{fmt(val(null, c))}</td>)}
                        {colDim && <td className="whitespace-nowrap border-t-2 border-line px-2">{fmt(val(null, null))}</td>}
                      </tr>
                    </tbody>
                  </table>
                </div>
                <p className="mt-3 text-xs leading-relaxed text-faint">
                  {pv.hiddenRows > 0 && `행은 많은 순으로 ${topRows}개만 두고 나머지 ${pv.hiddenRows.toLocaleString("ko-KR")}개는 (기타)로 묶었습니다. `}
                  {pv.hiddenCols > 0 && `열은 많은 순으로 8개만 두고 나머지 ${pv.hiddenCols.toLocaleString("ko-KR")}개는 (기타)로 묶었습니다. `}
                  {m === "perDay" && "하루 평균은 그 칸에 해당하는 날수로 나눈 값입니다(요일이면 기간 안의 그 요일 수, 시간대·채널이면 기간의 모든 날). "}
                  {chart !== view.chart && "열 안에서 %는 쌓아 올릴 수 없어 선으로 그렸습니다. "}
                  행·열의 값을 누르면 그 값만 남깁니다. 시각은 한국 기준입니다.
                </p>
              </>
            )}
          </div>
        </>
      )}
    </section>
  );
}
