// 관심 아파트와 최근 본 아파트. 이 브라우저에만 적어 두고 서버로 보내지 않는다. app.js, find.js, compare.js 가 함께 쓴다.
const SAVED = "jip.saved";    // [일련번호]
const RECENT = "jip.recent";  // [[일련번호, 이름, 지역]]
export const MAX = 4;         // 나란히 놓고 견줄 수 있는 수

function read(key) {
  try { const v = JSON.parse(localStorage.getItem(key)); return Array.isArray(v) ? v : []; } catch { return []; }
}
function write(key, v) {
  try { localStorage.setItem(key, JSON.stringify(v)); return true; } catch { return false; }
}

export const saved = () => read(SAVED).filter((x) => typeof x === "string");
export const recent = () => read(RECENT).filter((x) => Array.isArray(x) && x.length === 3);
export function visited(row) { write(RECENT, [row, ...recent().filter((x) => x[0] !== row[0])].slice(0, 6)); }

/** 잠깐 떴다 사라지는 알림. link 는 [주소, 글]. */
export function toast(text, link) {
  document.querySelector(".toast")?.remove();
  const n = document.createElement("div");
  n.className = "toast";
  n.setAttribute("role", "status");
  n.textContent = text;
  if (link) {
    const a = document.createElement("a");
    [a.href, a.textContent] = link;
    n.append(a);
  }
  document.body.append(n);
  setTimeout(() => n.remove(), 3500);
}

/** 담거나 뺀다. 자리가 없으면 담지 않고 알린다. 담겨 있으면 true. */
export function toggle(seq) {
  const now = saved();
  if (now.includes(seq)) { write(SAVED, now.filter((x) => x !== seq)); paint(); return false; }
  if (now.length >= MAX) { toast(`${MAX}곳까지 담을 수 있어요.`, [encodeURI("/아파트-비교/"), "담은 곳 보기"]); return false; }
  if (!write(SAVED, [...now, seq])) { toast("이 브라우저에서는 저장할 수 없어요."); return false; }
  paint();
  return true;
}

/** 메뉴의 '비교' 옆 숫자와 하트 단추를 지금 담긴 것에 맞춘다. */
export function paint() {
  const now = saved();
  for (const a of document.querySelectorAll("[data-count]")) {
    a.querySelector(".count")?.remove();
    if (!now.length) continue;
    const n = document.createElement("span");
    n.className = "count";
    n.textContent = now.length;
    n.setAttribute("aria-label", `담은 아파트 ${now.length}곳`);
    a.append(n);
  }
  for (const b of document.querySelectorAll("[data-heart]")) b.setAttribute("aria-pressed", String(now.includes(b.dataset.heart)));
}

/** 휴대전화는 공유 창을 열고, 없으면 주소를 복사한다. */
export async function share(title, url) {
  if (navigator.share && matchMedia("(pointer: coarse)").matches) {
    try { await navigator.share({ title, url }); return; } catch (e) { if (e.name === "AbortError") return; }
  }
  try { await navigator.clipboard.writeText(url); toast("주소를 복사했어요. 붙여 넣어 보내세요."); } catch { toast("주소 창의 주소를 복사해 주세요."); }
}

window.addEventListener("storage", (e) => { if (e.key === SAVED) paint(); });
window.addEventListener("pageshow", (e) => { if (e.persisted) paint(); });
