/**
 * 자격증 쪽의 교재·강의 제휴 링크(2026-12-22). 관리자 화면에서 넣고 site_settings.affiliate 에 JSON 으로 둔다.
 *
 * 종목 이름에 맞는 링크만 보이고, 맞는 것이 없으면 칸 자체를 그리지 않는다. 관계없는 책을 채워 넣으면
 * 자격증 정보를 찾아온 사람에게 광고판이 된다.
 */

export type AffiliateLink = {
  title: string;
  url: string;
  /** 판매처나 짧은 설명. 비워도 된다. */
  note: string;
  /**
   * 종목 이름이 이 말로 시작하면 보인다(쉼표로 여럿, 하나만 맞아도 된다). 앞에 * 를 붙이면 중간에 있어도 된다.
   * 비우면 모든 종목. 그냥 "들어 있으면"으로 하면 건축기사 책이 실내건축기사에도 나간다.
   */
  match: string;
};
export type Affiliate = { on: boolean; links: AffiliateLink[] };

/** 한 쪽에 보이는 최대 개수와 저장하는 최대 개수. */
export const AFFILIATE_SHOW = 3;
export const AFFILIATE_MAX = 300;

const text = (v: unknown, max: number) => (typeof v === "string" ? v.trim().slice(0, max) : "");
const norm = (v: string) => v.replace(/\s+/g, "").toLowerCase();

/** https 주소만 받는다. javascript: 같은 주소가 링크로 나가지 않게. */
export function affiliateUrl(v: unknown): string | null {
  if (typeof v !== "string" || v.length > 2000) return null;
  try {
    const u = new URL(v.trim());
    return u.protocol === "https:" && !u.username && !u.password ? u.href : null;
  } catch {
    return null;
  }
}

export function parseAffiliate(v: unknown): Affiliate {
  const o = (v && typeof v === "object" ? v : {}) as Record<string, unknown>;
  const links: AffiliateLink[] = [];
  for (const raw of Array.isArray(o.links) ? o.links : []) {
    const r = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
    const title = text(r.title, 80);
    const url = affiliateUrl(r.url);
    if (!title || !url) continue;
    links.push({ title, url, note: text(r.note, 60), match: text(r.match, 300) });
    if (links.length >= AFFILIATE_MAX) break;
  }
  return { on: o.on === true, links };
}

const words = (match: string) => match.split(",").map(norm).filter((w) => w.replaceAll("*", ""));

function scoreOf(w: string, name: string): number {
  const bare = w.replaceAll("*", "");
  if (bare === name) return 10_000;
  return (w.startsWith("*") ? name.includes(bare) : name.startsWith(bare)) ? bare.length : -1;
}

/**
 * 이 종목에 보일 링크. 이름이 똑같은 것 → 일부가 맞는 것(긴 말 먼저) → 모든 종목용 순서.
 * 같은 주소는 한 번만.
 */
export function affiliateFor(a: Affiliate, licenseName: string): AffiliateLink[] {
  if (!a.on) return [];
  const name = norm(licenseName);
  const scored = a.links.map((l, i) => {
    const score = l.match ? Math.max(-1, ...words(l.match).map((w) => scoreOf(w, name))) : 0;
    return { l, i, score };
  }).filter((x) => x.score >= 0).sort((x, y) => y.score - x.score || x.i - y.i);
  const seen = new Set<string>();
  const out: AffiliateLink[] = [];
  for (const { l } of scored) {
    if (seen.has(l.url)) continue;
    seen.add(l.url);
    out.push(l);
    if (out.length >= AFFILIATE_SHOW) break;
  }
  return out;
}

/** 대가를 받는 링크라는 표시. 링크보다 먼저 보여야 한다. 쿠팡 파트너스는 정해진 문구를 쓴다. */
export function affiliateNotice(links: AffiliateLink[]): string {
  const coupang = links.some((l) => /(^|\.)coupang\.com$/.test(new URL(l.url).hostname));
  return coupang
    ? "이 포스팅은 쿠팡 파트너스 활동의 일환으로, 이에 따른 일정액의 수수료를 제공받습니다."
    : "광고 · 아래 링크로 구매하면 이 사이트가 판매처에서 일정액의 수수료를 받습니다.";
}
