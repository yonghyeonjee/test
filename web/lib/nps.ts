import { cache } from "react";
import { db, dbConfigured } from "./db";

/**
 * 공공기관의 직원 수와 추정 월급(2027-01-01). 국민연금 가입 사업장 내역(data.go.kr 15083277)으로 만든
 * nps_workplaces·nps_monthly·nps_months·nps_group_stats 를 읽기만 한다(표와 수집은 sql/030, company/ 쪽 것).
 *
 * 지키는 것:
 * - 공공기관(잡알리오 지정 기관)에만 쓴다. 부처·지자체·학교는 공무원이 국민연금 가입자가 아니라서 이 숫자가
 *   공무직·기간제 수만 세고, "직원 수"로 적으면 틀린다. 부르는 쪽이 findPublicOrg 로 가려서 부른다.
 * - 이름이 정확히 맞는 사업장만 잇는다. 같은 이름에 사업자번호가 둘 이상이면 다른 회사가 섞인 것이라 내지 않는다
 *   ("에스알" 같은 이름). 틀린 회사를 보여 주느니 카드를 내지 않는다.
 * - 가입자 5명 미만이면 월급을 감춘다(한 사람의 급여와 거의 같아진다. company/nps.py MIN_SUBS_FOR_PAY 와 같은 기준).
 * - 업종 비교는 하지 않는다. 공공기관의 업종 칸은 엉뚱한 값이 많다(발전 정비 회사가 "미장 타일 및 방수 공사업").
 *   규모가 같은 사업장의 중앙값과만 견준다.
 */

const CORP = /\((?:주|유|합|사|재|의|학|복|농|영|자)\)|주식회사|유한책임회사|유한회사|합자회사|합명회사|사단법인|재단법인|의료법인|학교법인|사회복지법인|농업회사법인|영농조합법인|어업회사법인/g;

/** nps_workplaces.name_key 와 같은 규칙(company/nps.py name_key): 법인 표기·공백·기호를 떼고 소문자로. */
export function npsNameKey(name: string): string {
  const s = name.normalize("NFKC").replace(CORP, "").toLowerCase();
  return Array.from(s).filter((ch) => /[\p{L}\p{N}]/u.test(ch)).join("");
}

/**
 * 공고의 기관 이름과 국민연금 사업장 이름이 다른 곳. 왼쪽은 npsNameKey(공고의 기관 이름), 오른쪽은 사업장의 name_key.
 * 주소와 규모로 같은 곳임을 확인한 것만 적는다.
 */
const ALIAS: Record<string, string> = {
  한전kps: "한전케이피에스",
  한국잡월드: "한국잡월드koreajobworld",
};

const MIN_SUBS_FOR_PAY = 5;
const CAP_NEAR = 0.97;

const BANDS: [string, number, number, string][] = [
  ["3-4", 3, 4, "3~4명"], ["5-9", 5, 9, "5~9명"], ["10-29", 10, 29, "10~29명"], ["30-99", 30, 99, "30~99명"],
  ["100-299", 100, 299, "100~299명"], ["300-999", 300, 999, "300~999명"], ["1000+", 1000, Infinity, "1,000명 이상"],
];

export type OrgNps = {
  /** 자료월 yyyymm. */
  ym: number;
  subs: number;
  joined: number;
  lost: number;
  /** 1인당 추정 월급(원, 세전). 가입자가 적거나 고지액이 없으면 null. */
  pay: number | null;
  /** 소득 상한에 닿아 실제는 이보다 높다. 화면은 "이상"으로 적는다. */
  capped: boolean;
  /** 그 달의 기준소득월액 상한(원). */
  cap: number;
  /** 같은 규모 사업장의 추정 월급 중앙값(원)과 그 규모의 이름. */
  peer: { label: string; median: number } | null;
  /** 가장 오래된 달(최대 열두 달 전)의 직원 수. 한 달 치뿐이면 null. */
  before: { ym: number; subs: number } | null;
};

type Wp = { wkey: number | string; bizno6: string };
type Mo = { wkey: number | string; ym: number; subs: number; amount: number | string; joined: number; lost: number };
type Month = { ym: number; rate: number | string; income_cap: number | string };

async function load(names: string[]): Promise<OrgNps | null> {
  if (!dbConfigured) return null;
  const keys = Array.from(new Set(names.map(npsNameKey).filter(Boolean).map((k) => ALIAS[k] ?? k)));
  let wps: Wp[] = [];
  for (const key of keys) {
    // wkey 는 63비트라 숫자로 받으면 끝자리가 깨진다. 글자로 받는다.
    const { data, error } = await db.from("nps_workplaces").select("wkey:wkey::text,bizno6").eq("name_key", key).limit(30);
    if (error) return null;
    if (data?.length) { wps = data as unknown as Wp[]; break; }
  }
  if (!wps.length || new Set(wps.map((w) => w.bizno6)).size > 1) return null;

  const ids = wps.map((w) => String(w.wkey));
  const [mo, done] = await Promise.all([
    db.from("nps_monthly").select("wkey:wkey::text,ym,subs,amount,joined,lost").in("wkey", ids)
      .order("ym", { ascending: false }).limit(ids.length * 14),
    db.from("nps_months").select("ym,rate,income_cap"),
  ]);
  if (mo.error || done.error) return null;
  // 끝까지 넣은 달만 쓴다. nps_months 는 한 달을 다 넣은 뒤 맨 끝에 적힌다 — 넣는 동안에는 nps_monthly 에 새 달이 먼저 보인다
  // (2027-01-02: 11월을 넣다 멈춘 사이 보험료율을 못 찾아 카드가 모두 빠졌다).
  const months = new Map<number, Month>();
  for (const m of (done.data ?? []) as unknown as Month[]) months.set(m.ym, m);
  const rows = ((mo.data ?? []) as unknown as Mo[]).filter((r) => months.has(r.ym));
  if (!rows.length) return null;
  const ym = Math.max(...rows.map((r) => r.ym));
  const sum = (at: number) => rows.filter((r) => r.ym === at)
    .reduce((a, r) => ({ subs: a.subs + r.subs, amount: a.amount + Number(r.amount), joined: a.joined + r.joined, lost: a.lost + r.lost }),
      { subs: 0, amount: 0, joined: 0, lost: 0 });
  const now = sum(ym);
  if (now.subs <= 0) return null;

  const rate = Number(months.get(ym)?.rate ?? 0);
  const cap = Number(months.get(ym)?.income_cap ?? 0);
  if (!rate || !cap) return null;

  const pay = now.subs >= MIN_SUBS_FOR_PAY && now.amount > 0 ? Math.round(now.amount / now.subs / rate) : null;
  const band = BANDS.find(([, lo, hi]) => now.subs >= lo && now.subs <= hi);
  let peer: OrgNps["peer"] = null;
  if (pay && band) {
    const g = await db.from("nps_group_stats").select("median").eq("ym", ym).eq("kind", "size").eq("code", band[0]).eq("sido", "").maybeSingle();
    const median = Number((g.data as { median?: number } | null)?.median ?? 0);
    if (median > 0) peer = { label: band[3], median };
  }
  // 열두 달 안에서 가장 오래된 달. 그 달에 없던 사업장이 섞이면 늘어난 것처럼 보이므로, 그 달에 줄이 모두 있을 때만.
  const oldYm = Math.min(...rows.filter((r) => r.ym >= ym - 100).map((r) => r.ym));
  const old = rows.filter((r) => r.ym === oldYm);
  const before = oldYm < ym && old.length === rows.filter((r) => r.ym === ym).length
    ? { ym: oldYm, subs: old.reduce((a, r) => a + r.subs, 0) } : null;

  return { ym, subs: now.subs, joined: now.joined, lost: now.lost, pay, capped: pay != null && pay >= cap * CAP_NEAR, cap, peer, before };
}

/** 기관 이름(공고에 적힌 이름과 공공기관 목록의 이름)으로 찾는다. 못 찾거나 못 읽으면 null — 카드만 빠진다. */
export const getOrgNps = cache(async (a: string, b?: string | null): Promise<OrgNps | null> => {
  try {
    return await load([a, ...(b ? [b] : [])]);
  } catch {
    return null;
  }
});

/** 5,717,325 → "572만 원". */
export const manwon = (won: number) => `${Math.round(won / 10000).toLocaleString("ko-KR")}만 원`;
/** 202606 → "2026년 6월". */
export const ymLabel = (ym: number) => `${Math.floor(ym / 100)}년 ${ym % 100}월`;
