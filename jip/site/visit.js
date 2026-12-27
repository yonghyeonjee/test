// 방문 세기(003_visits.sql 의 jip_visit). 날마다의 합계만 는다. 누구인지 알 수 있는 값은 보내지 않는다.
// 브라우저에는 마지막으로 온 날짜만 적어 둔다 — 오늘 처음인지 알려고.
import DB from "./db.js";

const HOME = "jip.knowhow-it.com";

/** 어디서 왔는지. [갈래, 보낸 사이트의 이름(없으면 null)] */
export function source(referrer, search, ua) {
  let host = "";
  try { host = new URL(referrer).hostname.toLowerCase().replace(/^www\./, ""); } catch { /* 보낸 곳을 알리지 않은 방문 */ }
  if (host === HOME) host = "";
  const utm = (new URLSearchParams(search).get("utm_source") || "").toLowerCase();
  const at = `${host} ${utm}`;
  const kind = /(jiwon|yakguk)\.knowhow-it/.test(at) ? "이웃 사이트"
    : /kakao/.test(at) || /KAKAOTALK/i.test(ua) ? "카카오톡"
    : /facebook|instagram|threads|twitter|youtube|tiktok|\bx\.com|\bt\.co\b/.test(at) ? "SNS"
    : /naver/.test(at) || /NAVER\(inapp/i.test(ua) ? "네이버"
    : /google/.test(at) ? "구글"
    : /daum/.test(at) ? "다음"
    : /bing\./.test(at) ? "빙"
    : host || utm ? "다른 사이트" : "직접";
  return [kind, host || null];
}

const today = () => new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);  // 한국 날짜

function count() {
  const ua = navigator.userAgent;
  // 미리 보기 주소, 관리자 화면, 자동으로 움직이는 브라우저와 로봇은 세지 않는다.
  if (location.hostname !== HOME || location.pathname.startsWith("/admin")) return;
  if (navigator.webdriver || !navigator.languages?.length || /bot|crawl|spider|headless|lighthouse/i.test(ua)) return;
  let fresh = false, entry = false;
  try {
    if (localStorage.getItem("jip-me")) return;  // 관리자로 로그인한 적이 있는 브라우저
    fresh = localStorage.getItem("jip-day") !== today();
    if (fresh) localStorage.setItem("jip-day", today());
    entry = !sessionStorage.getItem("jip-in");
    if (entry) sessionStorage.setItem("jip-in", "1");
  } catch { return; }  // 저장을 막아 둔 브라우저는 볼 때마다 새 사람으로 세게 되므로 빼 둔다
  let path = "/404";
  if (!document.querySelector(".lost")) try { path = decodeURIComponent(location.pathname); } catch { return; }
  const [src, ref] = entry ? source(document.referrer, location.search, ua) : [null, null];
  fetch(`${DB[0]}/rest/v1/rpc/jip_visit`, {
    method: "POST", keepalive: true, headers: { apikey: DB[1], "Content-Type": "application/json" },
    body: JSON.stringify({ p_path: path, p_fresh: fresh, p_entry: entry, p_src: src, p_ref: ref, p_mobile: /Mobi|Android|iPhone|iPad/i.test(ua) }),
  }).catch(() => {});
}

if (typeof document !== "undefined" && DB[0]) {
  // 브라우저가 미리 받아 둔 쪽은 정말 열렸을 때 센다.
  if (document.prerendering) document.addEventListener("prerenderingchange", count, { once: true });
  else count();
}
