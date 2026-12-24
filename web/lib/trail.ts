import { queryOf } from "./carryQuery";

/**
 * 상세 쪽이 기억하는 "어느 목록에서 왔나"(2026-12-24).
 *
 * 전에는 상세 쪽의 위쪽 링크가 늘 갈래 첫 쪽(/jobs)으로 가서, 검색어와 조건이 사라지고 처음부터 다시 찾아야 했다.
 * 다음 공고를 보려 해도 목록으로 나갔다 들어와야 했다. 목록에서 누르는 순간 그 목록의 주소와 앞뒤 항목을 적어 둔다.
 *
 * sessionStorage 에만 둔다 — 이 탭에서만 쓰고 닫으면 사라진다. 서버로 보내지 않는다. 못 읽으면 갈래 첫 쪽으로 잇는다.
 */
export type Trail = { url: string; label: string; q: string; items: { h: string; t: string }[];
  /** items 첫 항목이 목록의 몇째인지(0부터)와 목록 전체 수. 긴 목록은 앞뒤만 잘라 적는다. */
  from: number; n: number };

const KEY = "jw.trail.v1";
/** 앞뒤로 이만큼만 적는다. 자격증 목록은 한 쪽에 오백 줄이 넘는다. */
const SIDE = 40;

const DETAIL: { kind: string; re: RegExp; href: string; label: string }[] = [
  { kind: "job", re: /^\/jobs\/[a-z]?\d+$/i, href: "/jobs", label: "채용 목록" },
  { kind: "p", re: /^\/p\/[^/]+$/, href: "/policies", label: "지원사업 목록" },
  { kind: "license", re: /^\/license\/(?!(?:pro|schedule)$)[^/]+$/, href: "/license", label: "자격증 목록" },
  { kind: "org", re: /^\/orgs\/[^/]+$/, href: "/orgs", label: "공공기관 목록" },
  { kind: "agency", re: /^\/agency\/(?!(?:events|facilities)$)[^/]+$/, href: "/agency", label: "공공기관 사업" },
];

/** 상세 쪽이면 그 갈래, 아니면 null. */
export const detailOfPath = (path: string | null) => (path ? DETAIL.find((d) => d.re.test(path)) ?? null : null);

/** 주소가 한글로 적혔든 %EA… 로 적혔든 같게 본다. */
export const samePath = (p: string) => { try { return decodeURIComponent(p); } catch { return p; } };

export function readTrail(): Trail | null {
  try {
    const t = JSON.parse(sessionStorage.getItem(KEY) ?? "null") as Trail | null;
    return t && typeof t.url === "string" && t.url.startsWith("/") && !t.url.startsWith("//") && Array.isArray(t.items) ? t : null;
  } catch { return null; }
}

/** 누른 링크 a 가 든 목록을 적는다. 상세 쪽 안에서 누른 것은 적지 않는다 — 찾던 목록을 잃지 않게. */
export function recordTrail(a: HTMLAnchorElement) {
  const d = detailOfPath(a.pathname);
  const main = document.getElementById("main");
  if (!d || a.origin !== location.origin || !main?.contains(a) || detailOfPath(location.pathname)) return;
  const linksIn = (el: Element) => {
    const seen = new Map<string, string>();
    el.querySelectorAll<HTMLAnchorElement>("a[href]").forEach((x) => {
      if (x.origin !== location.origin || !d.re.test(x.pathname)) return;
      const t = ((x.querySelector("h3, b") ?? x).textContent ?? "").replace(/\s+/g, " ").trim().slice(0, 80);
      if (!seen.has(x.pathname)) seen.set(x.pathname, t);
    });
    return seen;
  };
  // 같은 갈래의 링크가 둘 이상 든 가장 가까운 상자가 목록이다. data-trail 을 적어 두면 그 상자를 쓴다.
  let box: Element = a.closest("[data-trail]") ?? a.parentElement ?? main;
  while (box !== main && linksIn(box).size < 2 && box.parentElement) box = box.parentElement;
  const all = [...linksIn(box)].map(([h, t]) => ({ h, t }));
  const at = all.findIndex((x) => x.h === a.pathname);
  const q = queryOf(location.pathname, new URLSearchParams(location.search).get("q"));
  const label = q ? `‘${q}’ 목록` : location.pathname === "/" ? (location.search ? "조회 결과" : "첫 화면") : "보던 목록";
  const from = Math.max(0, at - SIDE);
  const t: Trail = { from, n: all.length, url: location.pathname + location.search, label, q, items: all.slice(from, at + SIDE + 1) };
  try { sessionStorage.setItem(KEY, JSON.stringify(t)); } catch { /* 저장이 막힌 브라우저. 갈래 첫 쪽으로 잇는다. */ }
}

/** 목록이 다시 그려지면 방금 보던 항목을 화면 가운데로 데려가고 잠깐 표시한다. */
export async function landOnItem(url: string, itemPath: string) {
  const want = samePath(itemPath);
  let there = 0;
  for (let i = 0; i < 80; i++) {
    await new Promise((r) => setTimeout(r, 100));
    if (location.pathname + location.search !== url) { if (there) return; continue; }
    there++;
    const a = [...document.querySelectorAll<HTMLAnchorElement>("#main a[href]")]
      .find((x) => samePath(x.pathname) === want && x.getClientRects().length > 0);
    if (a) {
      const card = a.closest<HTMLElement>(".card-link, .card, li") ?? a;
      card.scrollIntoView({ block: "center" });
      card.classList.add("trail-flash");
      setTimeout(() => card.classList.remove("trail-flash"), 1800);
      return;
    }
    // 그 사이 마감되어 목록에서 빠졌거나 다음 쪽으로 밀렸다. 맨 위에서 다시 본다.
    if (there > 12) { window.scrollTo({ top: 0 }); return; }
  }
}
