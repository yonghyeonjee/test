// 목록 그리기(문연약국). 자료 한 줄: [갈래(p 약국·h 병의원·e 응급실), 이름, 주소, 전화, 구, 동, 위도, 경도, 시간표]
import { state, km, sort, kst, slot, clock } from "./open.js";

const $ = (s) => document.querySelector(s);
const box = $("#finder");
const STEP = 0.05; // build.py TILE 과 같게
const RADII = [1, 2, 4, 8, 16, 30]; // 내 주변: 이 거리(km)까지 넓혀 가며 찾는다
const ENOUGH = 20; // 그 거리 안에 이만큼 있으면 더 넓히지 않는다
const HEAVY = 5000; // 이만큼 받았으면 문 연 곳이 적어도 더 넓히지 않는다(밤의 서울에서 수도권 병의원을 다 받지 않게)
const MORE = 30;
const WHAT = { p: "약국", h: "병원·의원", e: "응급실" };
const DAYS = ["월", "화", "수", "목", "금", "토", "일", "공휴일"];
const view = { kind: "p", open: true, sub: "", dong: "", pos: null, shown: MORE, least: 0 }; // least: 손님이 "더 멀리"를 눌러 청한 거리(km)
const cache = new Map();
let holidays = {}, rows = null, failed = false, turn = 0, reach = 0;

const num = (v) => v.toLocaleString("ko-KR");

function el(tag, props = {}, ...kids) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.filter(Boolean));
  return node;
}

function get(url) {
  if (!cache.has(url)) {
    const once = () => fetch(url).then((r) => {
      if (!r.ok) throw new Error(`${r.status} ${url}`);
      return r.json();
    });
    // 내 주변 찾기는 칸 수십 개를 한꺼번에 받는다. 이동통신에서는 그 가운데 하나가 끊기는 일이 흔해 한 번은 다시 받는다.
    const p = once().catch(() => new Promise((ok) => setTimeout(ok, 600)).then(once));
    p.catch(() => cache.delete(url)); // 그래도 실패한 것은 다음에 다시 받는다
    cache.set(url, p);
  }
  return cache.get(url);
}

const openNow = (r) => ["open", "soon"].includes(state(r[8], Date.now(), holidays).s);
/** 고른 갈래(와 병원 종류)에 드는 줄인가. */
const picked = (r) => r[0] === view.kind && (view.kind !== "h" || !view.sub || sort(r[1]) === view.sub);
/** 지금 화면에 보일 줄인가. 응급실은 늘 보인다. */
const wanted = (r) => picked(r) && (view.kind === "e" || !view.open || openNow(r));

/** 내 자리에서 가까운 칸부터 받는다. 보일 곳이 그 거리 안에 넉넉해지면 멈춘다. */
async function nearby(file, lat, lng) {
  const have = new Set(await get(`/data/tiles-${file}.json`));
  const seen = new Set();
  let out = [];
  for (const far of RADII) {
    const dy = far / 111, dx = far / (111 * Math.cos((lat * Math.PI) / 180));
    const keys = [];
    for (let y = Math.floor((lat - dy) / STEP); y <= Math.floor((lat + dy) / STEP); y++) {
      for (let x = Math.floor((lng - dx) / STEP); x <= Math.floor((lng + dx) / STEP); x++) {
        const k = `${y}_${x}`;
        if (have.has(k) && !seen.has(k)) keys.push(k);
        seen.add(k);
      }
    }
    out = out.concat(...(await Promise.all(keys.map((k) => get(`/data/${file}/${k}.json`)))));
    // 받은 칸은 네모라 모서리 쪽이 더 멀다. 찾은 거리 안의 것만 돌려줘 "가까운 순서"가 어긋나지 않게 한다.
    const near = out.filter((r) => km(lat, lng, r[6], r[7]) <= far);
    const enough = out.length >= HEAVY || near.filter(wanted).length >= ENOUGH;
    if (far === RADII[RADII.length - 1] || (enough && far >= view.least)) return { rows: near, reach: far };
  }
}

async function load() {
  const mine = ++turn, list = $("#list");
  const file = view.kind === "h" ? "h" : "p";
  failed = false;
  list.setAttribute("aria-busy", "true");
  try {
    let got = { rows: null, reach: 0 };
    if (view.pos) got = view.kind === "e" ? { rows: await get("/data/e.json"), reach: 0 } : await nearby(file, ...view.pos);
    else if (box.dataset.area) got.rows = await get(`/data/area/${encodeURI(box.dataset.area)}-${file}.json`);
    if (mine !== turn) return; // 그사이 다른 것을 골랐다
    ({ rows, reach } = got);
  } catch {
    if (mine !== turn) return;
    failed = true;
  }
  list.removeAttribute("aria-busy");
  draw();
}

const note = (text, ...kids) => el("li", { className: "empty" }, el("p", { textContent: text }), ...kids);

/** 보일 곳이 없을 때의 말. all 은 닫힌 곳까지 센 수, wide 는 동네를 풀면 지금 보일 수. */
function empty(all, wide) {
  const what = WHAT[view.kind];
  if (wide) {
    // 밤에 동네 쪽으로 들어온 사람: 그 동네에는 없어도 옆 동네에는 문 연 곳이 있다.
    const all_dong = () => { view.dong = ""; $("#dong").value = ""; view.shown = MORE; draw(); };
    return note(`이 동네에는 지금 문 연 ${what}이 없어요. 가까운 동네에는 ${num(wide)}곳이 열려 있어요.`,
      el("button", { type: "button", textContent: `문 연 ${what} ${num(wide)}곳 보기`, onclick: all_dong }));
  }
  if (all) {
    // 밤에 병원을 찾는 사람에게 필요한 것은 대개 응급실이다.
    const er = view.kind === "h" && el("button", { type: "button", textContent: "응급실 보기", onclick: () => box.querySelector("[data-kind=e]").click() });
    return note(`지금 문 연 ${what}을 찾지 못했어요. ‘지금 문 연 곳만’을 끄면 ${num(all)}곳이 모두 보여요. 급하면 119에 물어보세요.`, er);
  }
  if (view.pos) return note(`가까운 곳(${reach}km 안)에서 ${what}을 찾지 못했어요. 급하면 119에 물어보세요.`);
  if (view.kind === "e") return note("이 지역에는 응급실이 없어요. ‘내 주변 찾기’를 누르면 가까운 응급실부터 보여 드려요.");
  return note(`이 지역에는 ${what} 자료가 없어요.`);
}

function draw() {
  const now = kst(Date.now());
  const list = $("#list"), more = $("#more"), count = $("#count");
  $("#today").textContent = `오늘 ${Number(now.day.slice(5, 7))}월 ${Number(now.day.slice(8))}일 ${DAYS[now.dow - 1]}요일${holidays[now.day] ? ` · ${holidays[now.day]}(공휴일)` : ""}`;
  $("#subs").hidden = view.kind !== "h";
  $("#open-wrap").hidden = view.kind === "e";
  more.hidden = true;
  count.textContent = "";
  if (failed) return void list.replaceChildren(note("목록을 불러오지 못했어요. 인터넷 연결을 확인하고 다시 시도해 주세요.", el("button", { type: "button", textContent: "다시 시도", onclick: load })));
  if (!rows) return void list.replaceChildren(note("‘내 주변 찾기’를 누르거나 아래에서 지역을 골라 주세요."));
  // 지역 쪽에서는 그 쪽의 구·고른 동네만. 내 주변일 때는 거리로만 보고, 응급실은 드물어 그 시·군·구 것을 모두 보인다.
  // 구가 있는 시는 동네 값이 "구|동" 이다(같은 이름의 동이 구마다 있다. build.py area_page 와 같은 꼴).
  const dkey = (r) => (r[4] ? `${r[4]}|` : "") + r[5];
  const loose = view.pos || view.kind === "e";
  const inGu = (r) => loose || !box.dataset.gu || r[4] === box.dataset.gu;
  const here = (r) => inGu(r) && (loose || !view.dong || dkey(r) === view.dong);
  const all = rows.filter((r) => picked(r) && here(r));
  const got = all.filter(wanted);
  let far = null;
  if (view.pos) {
    far = new Map(got.map((r) => [r, km(view.pos[0], view.pos[1], r[6], r[7])]));
    got.sort((a, b) => far.get(a) - far.get(b));
  }
  const onlyOpen = view.open && view.kind !== "e";
  count.textContent = `${view.pos ? "가까운 순서로 " : ""}${onlyOpen ? "지금 문 연 곳" : "모두"} ${num(got.length)}곳${view.pos && reach ? ` · ${reach}km 안` : ""}`;
  const today = holidays[now.day] ? 8 : now.dow;
  list.replaceChildren(...got.slice(0, view.shown).map((r) => card(r, far && far.get(r), today)));
  if (!got.length) list.append(empty(all.length, !loose && view.dong ? rows.filter((r) => inGu(r) && wanted(r)).length : 0));
  more.hidden = got.length <= view.shown;
  // 내 주변: 목록을 끝까지 봤으면 다음 거리까지 넓혀 찾게 한다(밤의 도심은 가까운 데서 멈춰 문 연 곳이 몇 안 된다).
  const next = RADII[RADII.indexOf(reach) + 1];
  if (view.pos && view.kind !== "e" && next && more.hidden) {
    const wider = () => { view.least = next; load(); };
    list.append(el("li", { className: "wider" }, el("button", { type: "button", textContent: `더 멀리까지 찾기 (${next}km 안)`, onclick: wider })));
  }
}

const link = (href, text) => el("a", { href, target: "_blank", rel: "noopener", textContent: text });

function week(hours, today) {
  const dl = el("dl", { className: "week" });
  DAYS.forEach((d, i) => {
    const s = slot(hours, i + 1);
    const text = s ? `${clock(s[0])}–${s[1] > 1440 ? "다음 날 " : ""}${clock(s[1])}` : i === 7 ? "정보 없음" : "쉼";
    const className = i + 1 === today ? "today" : "";
    dl.append(el("dt", { textContent: d, className }), el("dd", { textContent: text, className }));
  });
  return dl;
}

function card(r, dist, today) {
  const [kind, name, addr, tel, , , lat, lng, hours] = r;
  const st = kind === "e" ? { s: "er", t: "24시간 · 가기 전에 전화로 확인하세요" } : state(hours, Date.now(), holidays);
  const badge = { open: "영업 중", soon: "곧 닫음", closed: "닫힘", unknown: "확인 필요", er: "응급실" }[st.s];
  const far = dist == null ? "" : ` · ${dist < 1 ? `${Math.round(dist * 100) * 10}m` : `${dist.toFixed(1)}km`}`;
  const q = encodeURIComponent(name.replace(/[,/]/g, " "));
  const act = el("div", { className: "act" });
  if (tel) act.append(el("a", { className: "call", href: `tel:${tel.replace(/[^\d+]/g, "")}`, textContent: `전화 ${tel}` }));
  if (lat == null) act.append(link(`https://map.kakao.com/link/search/${encodeURIComponent(addr || name)}`, "지도"));
  else act.append(link(`https://map.kakao.com/link/map/${q},${lat},${lng}`, "지도"), link(`https://map.kakao.com/link/to/${q},${lat},${lng}`, "길찾기"));
  const li = el("li", { className: `place ${st.s}` },
    el("div", { className: "top" }, el("h3", { textContent: name }), el("span", { className: "badge", textContent: badge })),
    el("p", { className: "when", textContent: st.t + far }),
    addr && el("p", { className: "addr", textContent: addr }),
    act);
  if (hours.replace(/\|/g, "")) li.append(el("details", {}, el("summary", { textContent: "요일별 영업시간" }), week(hours, today)));
  return li;
}

function locate() {
  const msg = $("#where");
  if (!navigator.geolocation) {
    msg.textContent = "이 브라우저에서는 위치를 쓸 수 없어요. 지역을 골라 주세요.";
    return;
  }
  msg.textContent = "위치를 찾는 중…";
  navigator.geolocation.getCurrentPosition((p) => {
    view.pos = [p.coords.latitude, p.coords.longitude];
    view.least = 0;
    view.dong = "";
    if ($("#dong")) $("#dong").value = "";
    view.shown = MORE;
    msg.textContent = "내 위치에서 가까운 순서예요. 정확한 위치는 기기 밖으로 보내지 않아요.";
    load();
  }, () => {
    msg.textContent = "위치를 가져오지 못했어요. 위치 권한을 켜거나 지역을 골라 주세요.";
  }, { timeout: 10000, maximumAge: 60000 });
}

async function start() {
  box.hidden = false;
  try {
    holidays = await get("/data/holidays.json");
  } catch {
    $("#where").textContent = "공휴일 자료를 불러오지 못했어요. 공휴일에는 표시가 틀릴 수 있어요.";
  }
  const again = () => { view.shown = MORE; load(); };
  const dong = $("#dong");
  if (dong) {
    view.dong = dong.value;
    dong.onchange = () => { view.dong = dong.value; view.pos = null; $("#where").textContent = ""; again(); };
  }
  // 브라우저가 새로 고침 뒤에 되살린 값을 따른다
  view.open = $("#open-only").checked;
  view.sub = $("#sub").value;
  for (const b of box.querySelectorAll("[data-kind]")) {
    b.onclick = () => {
      view.kind = b.dataset.kind;
      view.least = 0;
      for (const o of box.querySelectorAll("[data-kind]")) o.setAttribute("aria-pressed", String(o === b));
      again();
    };
  }
  $("#open-only").onchange = (e) => { view.open = e.target.checked; again(); };
  $("#sub").onchange = (e) => { view.sub = e.target.value; again(); };
  $("#near").onclick = locate;
  $("#more").onclick = () => { view.shown += MORE; draw(); };
  // 시간이 지나면 영업 중·닫힘이 바뀐다
  setInterval(() => { if (!document.hidden) draw(); }, 5 * 60000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) draw(); });
  load();
}

if (box) start();
