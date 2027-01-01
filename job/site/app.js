// 연봉셈 화면. 하는 일은 넷이다: 회사 이름 찾기, 미리 만들지 않은 회사 그리기(/c/<번호>/), 공유 버튼, 표 줄이기.
// 글과 숫자는 HTML 에 이미 있다 — 이 파일이 없어도 쪽은 읽힌다.
import db from "/db.js";

const [BASE, KEY] = db;
const api = (path) => fetch(`${BASE}/rest/v1/${path}`, { headers: { apikey: KEY, Authorization: `Bearer ${KEY}` } })
  .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))));
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (n) => Number(n).toLocaleString("ko-KR");
const man = (v) => (v == null ? "-" : `${Math.round(v / 10000).toLocaleString("ko-KR")}만 원`);
const ymText = (ym) => `${Math.floor(ym / 100)}년 ${ym % 100}월`;
const ymShort = (ym) => `${String(Math.floor(ym / 100) % 100).padStart(2, "0")}.${String(ym % 100).padStart(2, "0")}`;
// 회사 번호는 64비트라 숫자로 다루면 끝자리가 틀어진다. 글자와 BigInt 로만 다룬다.
export const toPath = (wkey) => `/c/${BigInt(wkey).toString(36)}/`;
export const fromPath = (s) => [...s].reduce((a, c) => a * 36n + BigInt(parseInt(c, 36)), 0n).toString();
const CORP = /\((?:주|유|합|사|재|의|학|복|농|영|자)\)|주식회사|유한책임회사|유한회사|합자회사|합명회사|사단법인|재단법인|의료법인|학교법인|사회복지법인|농업회사법인|영농조합법인|어업회사법인/g;
// 수집 쪽(nps.name_key)과 같은 규칙: 법인 표기·공백·기호를 떼고 소문자로.
export const nameKey = (s) => s.normalize("NFKC").replace(CORP, "").toLowerCase().replace(/[^\p{L}\p{N}]/gu, "");
const payText = (c, min) => (c.pay == null || c.subs < min ? "" : `${man(c.pay)}${c.pay_capped ? " 이상" : ""}`);
const MIN = Number(document.querySelector("#view")?.dataset.min || 5);

// ── 찾기 ──
for (const form of document.querySelectorAll("form.find")) {
  const input = form.querySelector("input");
  const list = form.querySelector(".found");
  let timer = 0;
  let asked = "";
  const show = (html) => { list.innerHTML = html; list.hidden = !html; };
  const find = async () => {
    const key = nameKey(input.value);
    if (key.length < 2) { asked = ""; show(""); return; }
    if (key === asked) { list.hidden = !list.innerHTML; return; }
    asked = key;
    try {
      const rows = await api(`nps_workplaces?select=wkey::text,name,subs,ind_name,pay,pay_capped&name_key=like.*${encodeURIComponent(key)}*&order=subs.desc&limit=12`);
      if (key !== asked) return;
      show(rows.length
        ? rows.map((c) => `<li><a href="${toPath(c.wkey)}"><span>${esc(c.name)}</span><small>${num(c.subs)}명${payText(c, 5) ? ` · ${payText(c, 5)}` : ""}</small></a></li>`).join("")
        : '<li class="none">찾는 회사가 없어요. 이름을 조금 짧게 적어 보세요.</li>');
    } catch {
      if (key === asked) show('<li class="none">지금은 찾을 수 없어요. 잠시 뒤에 다시 해 보세요.</li>');
      asked = "";
    }
  };
  input.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(find, 250); });
  input.addEventListener("focus", () => { if (list.innerHTML) list.hidden = false; });
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    const first = list.querySelector("a");
    if (first && !list.hidden && nameKey(input.value) === asked) location.href = first.href; else { clearTimeout(timer); find(); }
  });
  document.addEventListener("click", (ev) => { if (!form.contains(ev.target)) list.hidden = true; });
}

// ── 공유 ──
const toast = (text) => {
  const t = Object.assign(document.createElement("div"), { className: "toast", textContent: text });
  document.body.append(t);
  setTimeout(() => t.remove(), 2200);
};
for (const b of document.querySelectorAll(".share")) {
  b.hidden = false;
  b.addEventListener("click", async () => {
    const data = { title: document.title, url: location.href };
    try {
      if (navigator.share && matchMedia("(pointer: coarse)").matches) await navigator.share(data);
      else { await navigator.clipboard.writeText(location.href); toast("주소를 복사했어요"); }
    } catch { /* 손님이 닫았다 */ }
  });
}

// ── 표 줄이기 ──
for (const box of document.querySelectorAll("input[data-filter]")) {
  const rows = [...document.querySelectorAll(`${box.dataset.filter} tbody tr`)];
  box.addEventListener("input", () => {
    const q = box.value.replace(/\s/g, "").toLowerCase();
    for (const tr of rows) tr.hidden = !!q && !tr.cells[0].textContent.replace(/\s/g, "").toLowerCase().includes(q);
  });
}

// ── 미리 만들지 않은 회사 ──
const tiles = (items) => `<div class="tiles">${items.map(([k, v, s]) => `<div class="tile"><span class="k">${esc(k)}</span><b class="v">${v}</b>${s ? `<span class="s">${s}</span>` : ""}</div>`).join("")}</div>`;
const hbars = (rows) => {
  const top = Math.max(1, ...rows.map((r) => r[1] || 0));
  return `<ul class="hbars">${rows.map(([n, v, t, on]) => `<li${on ? ' class="on"' : ""}><span class="n">${esc(n)}</span><span class="b">${v ? `<i style="width:${Math.max(1.5, (v / top) * 100).toFixed(1)}%"></i>` : ""}</span><span class="v">${esc(t)}</span></li>`).join("")}</ul>`;
};
const card = (icon, title, inner) => `<section class="card"><h2><span class="emo" aria-hidden="true">${icon}</span>${esc(title)}</h2>${inner}</section>`;

async function view(box) {
  const m = location.pathname.match(/^\/c\/([0-9a-z]{1,13})\/?$/);
  const fail = (title, text) => { box.innerHTML = `<section class="hero"><h1>${title}</h1><p class="lead">${text}</p></section>`; };
  if (!m) return fail("회사를 찾아보세요", "아래 칸에 회사 이름을 적어 보세요.");
  try {
    const wkey = fromPath(m[1]);
    const [found, hist, months] = await Promise.all([
      api(`nps_workplaces?select=wkey::text,ym,name,kind,addr_road,addr_jibun,ind_name,applied,subs,joined,lost,pay,pay_capped,ind_top_pct&wkey=eq.${wkey}`),
      api(`nps_monthly?select=ym,subs,amount,joined,lost&wkey=eq.${wkey}&order=ym`),
      api("nps_months?select=ym,rate&order=ym"),
    ]);
    const c = found[0];
    if (!c) return fail("지금은 자료에 없는 회사예요", "문을 닫았거나 국민연금 가입자가 줄어 공개 대상에서 빠졌을 수 있어요. 이름으로 다시 찾아보세요.");
    const stats = await api(`nps_group_stats?select=kind,code,n,median&ym=eq.${c.ym}&or=(kind.eq.all,and(kind.eq.industry,code.eq.${encodeURIComponent(`"${(c.ind_name || "").replace(/"/g, "")}"`)}))`).catch(() => []);
    const all = stats.find((s) => s.kind === "all");
    const ind = stats.find((s) => s.kind === "industry" && s.median);
    const show = c.subs >= MIN && c.pay != null;
    const pay = payText(c, MIN);
    const items = [["직원 수", `${num(c.subs)}명`, ""], ["이번 달 입사 · 퇴사", `+${num(c.joined)} · −${num(c.lost)}`, "국민연금 자격을 얻은 사람과 잃은 사람"]];
    if (show) {
      items.push(["추정 평균 월급", pay, `세전 · 연 ${Math.round((c.pay * 12) / 10000).toLocaleString("ko-KR")}만 원${c.pay_capped ? " 이상" : ""}`]);
      if (c.ind_top_pct && ind) items.push(["같은 업종에서", `상위 ${c.ind_top_pct}%`, `${esc(c.ind_name)} ${num(ind.n)}곳 가운데`]);
    } else items.push(["추정 평균 월급", "비공개", `직원이 ${MIN}명보다 적으면 한 사람의 급여가 드러날 수 있어서 보여 드리지 않아요`]);
    const chips = [c.ind_name, c.kind === 1 ? "법인" : "개인 사업장", c.applied ? `국민연금 가입 ${c.applied.slice(0, 4)}년` : ""].filter(Boolean);
    let html = `<section class="hero"><h1>${esc(c.name)}</h1><p class="chips">${chips.map((t) => `<span>${esc(t)}</span>`).join("")}</p>`
      + `<p class="lead">${ymText(c.ym)} 기준 직원은 <b>${num(c.subs)}명</b>${show ? `, 추정 평균 월급은 <b>${pay}</b>(세전)이에요.` : "이에요."}</p>${tiles(items)}</section>`;
    if (show) {
      const rows = [[c.name, c.pay, pay, true]];
      if (ind) rows.push([`${c.ind_name} 중앙값`, ind.median, man(ind.median), false]);
      if (all) rows.push(["전체 회사 중앙값", all.median, man(all.median), false]);
      html += card("💰", "추정 월급은 어느 정도인가요", `${hbars(rows)}<p class="note">급여는 국민연금 보험료로 거꾸로 셈한 <b>추정값</b>이에요. 세전이고, 국민연금에 가입한 직원만 들어가요. <a href="/%EA%B3%84%EC%82%B0-%EB%B0%A9%EB%B2%95/">계산 방법 보기</a></p>`);
    }
    if (hist.length > 1) {
      const rate = new Map(months.map((r) => [r.ym, Number(r.rate)]));
      const body = hist.slice().reverse().map((h) => {
        const p = show && h.subs >= MIN && h.amount > 0 && rate.get(h.ym) ? man(h.amount / h.subs / rate.get(h.ym)) : "-";
        return `<tr><td>${ymShort(h.ym)}</td><td>${num(h.subs)}명</td><td>+${num(h.joined)}</td><td>−${num(h.lost)}</td><td>${p}</td></tr>`;
      }).join("");
      html += card("👥", "달마다 어떻게 바뀌었나요", hbars(hist.map((h) => [ymShort(h.ym), h.subs, `${num(h.subs)}명`, h.ym === c.ym]))
        + `<details class="tv"><summary>표로 보기</summary><div class="scroll"><table><thead><tr><th>달</th><th>직원</th><th>입사</th><th>퇴사</th><th>추정 월급</th></tr></thead><tbody>${body}</tbody></table></div></details>`);
    }
    const addr = c.addr_road || c.addr_jibun;
    if (addr) {
      const q = encodeURIComponent(`${addr} ${c.name}`);
      html += card("📍", "어디에 있나요", `<p>${esc(addr)}</p><p class="maps"><a href="https://map.kakao.com/?q=${q}" rel="nofollow noopener" target="_blank">카카오맵</a>`
        + `<a href="https://map.naver.com/p/search/${q}" rel="nofollow noopener" target="_blank">네이버 지도</a>`
        + `<a href="https://www.tmap.co.kr/tmap2/mobile/route.jsp?name=${encodeURIComponent(c.name)}" rel="nofollow noopener" target="_blank">티맵</a></p>`);
    }
    box.innerHTML = html;
    document.title = `${c.name} 직원 수·입퇴사·추정 연봉 | 연봉셈`;
  } catch {
    fail("지금은 불러올 수 없어요", "잠시 뒤에 다시 열어 보세요.");
  }
}
const box = document.querySelector("#view");
if (box) view(box);
