/**
 * 관리자 통계 탐색기가 서버(route)와 화면(StatsExplorer)에서 같이 쓰는 이름표.
 * 집계는 sql/019 admin_stat_series 가 한다. 여기 값은 그 함수의 p_unit·p_dim 과 같아야 한다.
 */
export const UNITS = ["hour", "day", "week", "month", "year"] as const;
export type Unit = (typeof UNITS)[number];
export const UNIT_LABEL: Record<Unit, string> = { hour: "시간", day: "일", week: "주", month: "월", year: "년" };

export const DIMS = {
  visit: ["channel", "site", "category", "landing", "term", "campaign"],
  search: ["entry", "kind", "sido", "age_band", "employment", "zero"],
} as const;
export type Src = keyof typeof DIMS;
export type Dim = (typeof DIMS)[Src][number];
export const DIM_LABEL: Record<Dim, string> = {
  channel: "채널", site: "사이트(리퍼러)", category: "도착 화면 갈래", landing: "도착 화면", term: "검색어", campaign: "캠페인",
  entry: "조회 방식", kind: "갈래", sido: "지역", age_band: "나이대", employment: "취업상태", zero: "결과 0건 여부",
};
export const SRC_LABEL: Record<Src, string> = { visit: "유입(사람 수)", search: "검색(조건 조회)" };

export type StatRow = { b: string; k: string; n: number };

/** 기간 미리 고르기. days 가 null 이면 기록 시작(2026-09-06)부터, -1 이면 올해 1월 1일부터.
 *  back 은 끝을 며칠 당길지다 — "어제"는 오늘을 빼고 하루(2026-12-26 추가. 오늘은 아직 지나가는 중이라
 *  다 찬 하루를 보려면 어제가 있어야 한다). */
export const PRESETS: { key: string; label: string; days: number | null; back?: number }[] = [
  { key: "today", label: "오늘", days: 1 },
  { key: "yday", label: "어제", days: 1, back: 1 },
  { key: "7d", label: "7일", days: 7 },
  { key: "30d", label: "30일", days: 30 },
  { key: "90d", label: "90일", days: 90 },
  { key: "year", label: "올해", days: -1 },
  { key: "all", label: "전체", days: null },
];
export const FIRST_DAY = "2026-09-06";

/** 한국 날짜 "YYYY-MM-DD". */
export const kstDay = (t: number) => new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Seoul" }).format(new Date(t));
/** 그 한국 날짜의 0시를 UTC ms 로. */
export const kstStart = (ymd: string) => new Date(`${ymd}T00:00:00+09:00`).getTime();
/** 기간. from 이상 to 미만(UTC ms), 둘 다 한국 자정. */
export type Range = { from: number; to: number };

/** 미리 고른 기간을 날짜로. 통계 한 판·탐색기·분석 도구가 같은 셈을 쓴다(전에는 화면마다 따로 적혀 있었다). */
export function presetRange(key: string, now: number = Date.now()): Range {
  const p = PRESETS.find((x) => x.key === key) ?? PRESETS.find((x) => x.key === "30d")!;
  const to = kstStart(kstDay(now)) + 86400_000 - (p.back ?? 0) * 86400_000;
  if (p.days === null) return { from: kstStart(FIRST_DAY), to };
  if (p.days === -1) return { from: kstStart(`${kstDay(now).slice(0, 4)}-01-01`), to };
  return { from: to - p.days * 86400_000, to };
}

/** 직접 고른 날짜(시작~끝, 끝 날짜 포함)를 기간으로. 날짜 칸을 지우면 값이 비어 셈이 깨지므로(화면이 통째로 멈췄다)
 *  그때는 최근 30일로 둔다. 시작이 끝보다 뒤면 끝 날짜 하루. */
export function customRange(from: string, to: string): Range {
  const a = kstStart(from), z = kstStart(to) + 86400_000;
  if (Number.isNaN(a) || Number.isNaN(z)) return presetRange("30d");
  return a < z ? { from: a, to: z } : { from: z - 86400_000, to: z };
}

/** 그래프 색. 채널처럼 늘 나오는 값은 색을 정해 두고, 나머지는 차례로 돌려 쓴다. */
export const STAT_PALETTE = ["#4A6CF7", "#03C75A", "#EA4335", "#F59E0B", "#0C8484", "#10A37F", "#8B5CF6", "#EC4899", "#64748B", "#A16207", "#0EA5E9", "#84CC16", "#9AA3AF"];
export const STAT_FIXED: Record<string, string> = {
  "직접 유입": "#9AA3AF", "(직접)": "#9AA3AF", "네이버": "#03C75A", "다음·카카오": "#4A6CF7", "구글": "#EA4335", "빙": "#0C8484",
  "chatgpt.com": "#10A37F", "(기타)": "#CBD5E1", "(없음)": "#CBD5E1",
};

/** 기간 길이에 맞는 기본 단위. 하루면 시간, 석 달까지 일, 두 해까지 주, 그 뒤는 월. */
export function defaultUnit(fromMs: number, toMs: number): Unit {
  const days = (toMs - fromMs) / 86400_000;
  if (days <= 2) return "hour";
  if (days <= 100) return "day";
  if (days <= 740) return "week";
  return "month";
}
