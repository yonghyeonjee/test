/**
 * 검색어 따라가기(2026-12-09). "이미 검색한 내용이 메뉴를 바꿔도 따라가야 한다."
 *
 * 지금 주소에 검색어가 있으면(?q=… 또는 채용의 /jobs/…/q/<말>) 주 메뉴 링크가 그 말을 싣고 간다.
 * 채용 → 자격증 → 기업으로 옮겨도 각 화면 주소에 검색어가 남으니 계속 이어진다.
 * 브라우저에 따로 적어 두지 않는다 — 주소에 없으면(검색어를 지운 화면) 따라가지 않는 것이 맞다.
 */

/** 지금 화면의 검색어. 없으면 "". */
export function queryOf(path: string | null, q: string | null): string {
  const fromParam = (q ?? "").trim();
  if (fromParam) return fromParam.slice(0, 80);
  const m = path?.match(/^\/jobs\/(?:.*\/)?q\/([^/?#]+)/);
  if (!m) return "";
  try { return decodeURIComponent(m[1]).trim().slice(0, 80); } catch { return ""; }
}

/** 주 메뉴 주소에 검색어를 싣는다. 검색어를 받는 갈래만 — 지도·도우미·금리·읽을거리는 그대로. */
export function withQuery(href: string, q: string): string {
  if (!q) return href;
  const e = encodeURIComponent(q);
  switch (href) {
    case "/": return `/?q=${e}&via=search`;
    case "/business": return `/business?via=search&q=${e}`;
    case "/jobs": return `/jobs/q/${e}`;
    case "/license": return `/license?q=${e}`;
    case "/agency": return `/agency?q=${e}`;
    default: return href;
  }
}
