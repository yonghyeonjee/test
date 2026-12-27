// 목록 그리기(문연약국). 자료 한 줄: [갈래(p 약국·h 병의원·e 응급실), 이름, 주소, 전화, 구, 동, 위도, 경도, 시간표]
import { state, km, sort, kst, slot, clock, range, late } from "./open.js";
import { makeMap } from "./map.js";

const $ = (s) => document.querySelector(s);
const box = $("#finder");
const ART = new URL(".", import.meta.url).href; // 그림은 이 파일과 같은 폴더에 있다
const SMOOTH = matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
const STEP = 0.05; // build.py TILE 과 같게
const RADII = [1, 2, 4, 8, 16, 30]; // 내 주변: 이 거리(km)까지 넓혀 가며 찾는다
const ENOUGH = 20; // 그 거리 안에 이만큼 있으면 더 넓히지 않는다
const HEAVY = 5000; // 이만큼 받았으면 문 연 곳이 적어도 더 넓히지 않는다(밤의 서울에서 수도권 병의원을 다 받지 않게)
const MORE = 30;
const WHAT = { p: "약국", h: "병원·의원", e: "응급실" };
const FACE = { p: "💊", e: "🚑", "병원·의원": "🏥", 치과: "🦷", 한의원: "🌿", 요양병원: "🛏️" };
const DAYS = ["월", "화", "수", "목", "금", "토", "일", "공휴일"];
// 언제 여는 곳을 볼까(now 지금 · late 오늘 밤늦게 · sun 일요일 · hol 공휴일 · all 모두) → 수 앞에 적는 말
const WHEN = { now: "지금 문 연", late: "오늘 밤 10시 이후까지 여는", sun: "일요일에 여는", hol: "공휴일에 여는", all: "" };
const view = { kind: "p", when: "now", sub: "", dong: "", pos: null, shown: MORE, least: 0 }; // least: 손님이 "더 멀리"를 눌러 청한 거리(km)
const cache = new Map();
let holidays = {}, rows = null, failed = false, turn = 0, reach = 0;

const num = (v) => v.toLocaleString("ko-KR");

function el(tag, props = {}, ...kids) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...kids.filter(Boolean));
  return node;
}

/** 꾸밈 이모지. 화면 읽어 주는 프로그램은 건너뛴다. */
function ico(text, className = "e") {
  const s = el("span", { className, textContent: text });
  s.setAttribute("aria-hidden", "true");
  return s;
}

const button = (text, onclick) => el("button", { type: "button", textContent: text, onclick });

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

const FITS = {
  now: (r) => ["open", "soon"].includes(state(r[8], Date.now(), holidays).s),
  late: (r) => late(r[8], Date.now(), holidays),
  sun: (r) => !!slot(r[8], 7),
  hol: (r) => !!slot(r[8], 8),
  all: () => true,
};
/** 고른 갈래(와 병원 종류)에 드는 줄인가. */
const picked = (r) => r[0] === view.kind && (view.kind !== "h" || !view.sub || sort(r[1]) === view.sub);
/** 지금 화면에 보일 줄인가. 응급실은 늘 보인다. */
const wanted = (r) => picked(r) && (view.kind === "e" || FITS[view.when](r));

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
  if (view.pos || box.dataset.area) {
    list.setAttribute("aria-busy", "true");
    if (!list.children.length) list.replaceChildren(...[0, 1, 2].map(() => el("li", { className: "place skel" })));
  }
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

const note = (text, ...kids) => el("li", { className: "empty" }, el("img", { src: `${ART}empty.svg`, width: 96, height: 72, alt: "" }), el("p", { textContent: text }), ...kids);
const hint = (text) => el("p", { className: "dim", textContent: text });
/** 받침이 있으면 a, 없으면 b: 약국"이" · 치과"가". */
const josa = (word, a, b) => ((word.charCodeAt(word.length - 1) - 0xac00) % 28 ? a : b);

/** 보일 곳이 없을 때의 말. all 은 때를 가리지 않고 센 수, wide 는 동네를 풀면 보일 수. */
function empty(all, wide) {
  const what = view.sub || WHAT[view.kind];
  const how = `${WHEN[view.when]} ${what}`.trim();
  if (wide) {
    // 밤에 동네 쪽으로 들어온 사람: 그 동네에는 없어도 옆 동네에는 문 연 곳이 있다.
    const all_dong = () => { view.dong = ""; $("#dong").value = ""; view.shown = MORE; draw(); };
    return note(`이 동네에는 ${how}${josa(what, "이", "가")} 없어요`, hint(`가까운 동네에는 ${num(wide)}곳이 있어요.`), button(`가까운 동네 ${num(wide)}곳 보기`, all_dong));
  }
  if (all) {
    // 밤에 병원을 찾는 사람에게 필요한 것은 대개 응급실이다.
    const er = view.kind === "h" && view.when === "now" && button("응급실 보기", () => box.querySelector("[data-kind=e]").click());
    return note(`${how}${josa(what, "을", "를")} 찾지 못했어요`, hint("급하면 119에 물어보세요."), button(`전체 ${num(all)}곳 보기`, () => box.querySelector("[data-when=all]").click()), er);
  }
  if (view.pos) return note(`가까운 곳(${reach}km 안)에서 ${what}${josa(what, "을", "를")} 찾지 못했어요`, hint("급하면 119에 물어보세요."));
  if (view.kind === "e") return note("이 지역에는 응급실이 없어요", hint("‘내 주변에서 찾기’를 누르면 가까운 응급실부터 보여 드려요."));
  return note(`이 지역에는 ${what} 자료가 없어요`);
}

function draw() {
  const now = kst(Date.now());
  const list = $("#list"), more = $("#more"), count = $("#count");
  $("#today").textContent = `오늘 ${Number(now.day.slice(5, 7))}월 ${Number(now.day.slice(8))}일 ${DAYS[now.dow - 1]}요일${holidays[now.day] ? ` · ${holidays[now.day]}(공휴일)` : ""} · ${clock(now.min)} 기준`;
  $("#sub").hidden = view.kind !== "h";
  $("#whens").hidden = view.kind === "e";
  if ($("#dong")) $("#dong").hidden = view.kind === "e"; // 응급실은 드물어 동네로 가르지 않는다
  box.classList.toggle("idle", !rows && !failed); // 첫 화면: 위치를 받기 전에는 고르는 칸을 숨긴다
  more.hidden = true;
  count.textContent = "";
  if ($("#map") && !view.pos) $("#map").hidden = true;
  if (failed) return void list.replaceChildren(note("목록을 불러오지 못했어요", hint("인터넷 연결을 확인하고 다시 시도해 주세요."), button("다시 시도", load)));
  if (!rows) return void list.replaceChildren();
  // 지역 쪽에서는 그 쪽의 구·고른 동네만. 내 주변일 때는 거리로만 보고, 응급실은 드물어 그 시·군·구 것을 모두 보인다.
  // 구가 있는 시는 동네 값이 "구|동" 이다(같은 이름의 동이 구마다 있다. build.py area_page 와 같은 꼴).
  const dkey = (r) => (r[4] ? `${r[4]}|` : "") + r[5];
  const loose = view.pos || view.kind === "e";
  const inGu = (r) => loose || !box.dataset.gu || r[4] === box.dataset.gu;
  const here = (r) => inGu(r) && (loose || !view.dong || dkey(r) === view.dong);
  const all = rows.filter((r) => picked(r) && here(r));
  const got = all.filter(wanted);
  const today = holidays[now.day] ? 8 : now.dow;
  let far = null;
  if (view.pos) {
    far = new Map(got.map((r) => [r, km(view.pos[0], view.pos[1], r[6], r[7])]));
    got.sort((a, b) => far.get(a) - far.get(b));
  } else if (view.when === "late" && view.kind !== "e") {
    // 늦게까지 여는 곳부터. 24시간 여는 곳이 맨 앞이다.
    const until = (s) => (s[0] === 0 && s[1] === 1440 ? 9999 : s[1]);
    const end = new Map(got.map((r) => [r, until(slot(r[8], today))]));
    got.sort((a, b) => end.get(b) - end.get(a));
  }
  const label = view.kind === "e" ? "응급실" : `${WHEN[view.when]} ${view.sub || WHAT[view.kind]}`.trim();
  count.replaceChildren(`${label} `, el("b", { textContent: `${num(got.length)}곳` }),
    view.pos ? el("small", { textContent: `가까운 순${reach ? ` · ${reach}km 안` : ""}` }) : "");
  const cards = got.slice(0, view.shown).map((r, i) => card(r, far && far.get(r), today, view.pos ? i + 1 : 0));
  list.replaceChildren(...cards);
  pinMap(got.slice(0, view.shown), cards, today);
  // 응급실은 카드마다 되풀이하지 않고 맨 위에 한 번만 알린다.
  if (view.kind === "e" && got.length) list.prepend(el("li", { className: "caution" }, ico("🚨"), "가기 전에 전화로 진료가 되는지 확인하세요. 위급하면 119에 전화하세요."));
  if (!got.length) list.append(empty(all.length, !loose && view.dong ? rows.filter((r) => inGu(r) && wanted(r)).length : 0));
  more.hidden = got.length <= view.shown;
  // 내 주변: 목록을 끝까지 봤으면 다음 거리까지 넓혀 찾게 한다(밤의 도심은 가까운 데서 멈춰 문 연 곳이 몇 안 된다).
  const next = RADII[RADII.indexOf(reach) + 1];
  if (view.pos && view.kind !== "e" && next && more.hidden) {
    const wider = () => { view.least = next; load(); };
    list.append(el("li", { className: "wider" }, button(`더 멀리까지 찾기 (${next}km 안)`, wider)));
  }
}

/** 내 주변일 때 목록 위 지도에 카드 번호대로 점을 찍는다. 점을 누르면 그 카드로 간다. */
let map = null;
function pinMap(rows, cards, today) {
  const host = $("#map");
  if (!host) return;
  host.hidden = !view.pos || !rows.length;
  if (host.hidden) return;
  map ||= makeMap(host);
  map.show(rows.map((r, i) => ({
    lat: r[6], lng: r[7], n: i + 1, name: r[1], tone: tone(r[0], r[8], today)[0],
    go: () => {
      cards[i].scrollIntoView({ block: "center", behavior: SMOOTH });
      cards[i].classList.remove("hit");
      void cards[i].offsetWidth;
      cards[i].classList.add("hit");
    },
  })), view.pos);
}

const link = (href, icon, text) => el("a", { href, target: "_blank", rel: "noopener" }, ico(icon), text);
/** 공유: 휴대폰의 공유 창(카카오톡·문자 등), 없으면 주소를 복사한다. */
async function share(title, text, url, from) {
  if (navigator.share) {
    try { return await navigator.share({ title, text, url }); } catch (e) { if (e.name === "AbortError") return; }
  }
  try {
    await navigator.clipboard.writeText(`${text}\n${url}`);
    toast("주소를 복사했어요. 원하는 곳에 붙여 넣으세요.");
  } catch {
    prompt("이 주소를 복사해 주세요", url);
  }
  from && from.focus();
}

function toast(msg) {
  const t = el("div", { className: "toast", textContent: msg, role: "status" });
  document.body.append(t);
  setTimeout(() => t.remove(), 2600);
}

// 쪽 머리의 공유 단추(build.py page). 모든 쪽에 있다.
for (const b of document.querySelectorAll("[data-share]")) {
  b.hidden = false;
  b.onclick = () => share(document.title, document.querySelector('meta[name="description"]')?.content || document.title, location.href.split("#")[0], b);
}

const PHONE = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent);
const APP = "yakguk.knowhow-it.com"; // 네이버 지도 앱 호출에 적는 우리 이름

/** 앱을 부르고, 앱이 없어 그대로 이 화면이면 웹 지도로 보낸다. */
function viaApp(scheme, web) {
  return (ev) => {
    ev.preventDefault();
    const t = setTimeout(() => { if (!document.hidden) location.href = web; }, 1500);
    document.addEventListener("visibilitychange", () => clearTimeout(t), { once: true });
    location.href = scheme;
  };
}

/** 길찾기(route)·지도에서 고를 앱: 카카오맵 · 네이버 지도 · 티맵(휴대폰에서만, 웹 길찾기가 없다). */
function maps(name, addr, lat, lng, route) {
  const q = encodeURIComponent(name.replace(/[,/]/g, " "));
  const where = encodeURIComponent(`${name} ${addr || ""}`.trim());
  const naverWeb = `https://map.naver.com/p/search/${where}`;
  const out = [];
  const opt = (cls, text, href, onclick) => {
    const a = el("a", { className: cls, href, target: "_blank", rel: "noopener", textContent: text });
    if (onclick) a.onclick = onclick;
    out.push(a);
  };
  if (lat == null) {
    opt("m-kakao", "카카오맵", `https://map.kakao.com/link/search/${where}`);
    opt("m-naver", "네이버 지도", naverWeb);
    return out;
  }
  opt("m-kakao", "카카오맵", route ? `https://map.kakao.com/link/to/${q},${lat},${lng}` : `https://map.kakao.com/link/map/${q},${lat},${lng}`);
  if (PHONE) {
    const n = route ? `nmap://route/public?dlat=${lat}&dlng=${lng}&dname=${q}&appname=${APP}` : `nmap://place?lat=${lat}&lng=${lng}&name=${q}&appname=${APP}`;
    opt("m-naver", "네이버 지도", naverWeb, viaApp(n, naverWeb));
    const store = /iPhone|iPad|iPod/i.test(navigator.userAgent) ? "https://apps.apple.com/kr/app/id431589174" : "https://play.google.com/store/apps/details?id=com.skt.tmap.ku";
    opt("m-tmap", "티맵", store, viaApp(`tmap://route?goalname=${q}&goalx=${lng}&goaly=${lat}`, store));
  } else {
    opt("m-naver", "네이버 지도", naverWeb);
  }
  return out;
}

function week(hours, today) {
  const dl = el("dl", { className: "week" });
  DAYS.forEach((d, i) => {
    const s = slot(hours, i + 1);
    const text = s ? range(s) : i === 7 ? "정보 없음" : "쉼";
    const className = i + 1 === today ? "today" : "";
    dl.append(el("dt", { textContent: d, className }), el("dd", { textContent: text, className }));
  });
  return dl;
}

/** 카드의 색·배지·한 줄 말. 일요일·공휴일을 고른 때는 지금 여는지가 아니라 그날 시간을 적는다. */
function tone(kind, hours, today) {
  if (kind === "e") return ["er", "응급실", "24시간"];
  if (view.when === "sun") return ["plan", "일요일", range(slot(hours, 7))];
  if (view.when === "hol") return ["plan", "공휴일", range(slot(hours, 8))];
  const st = state(hours, Date.now(), holidays);
  const t = view.when === "late" && slot(hours, today);
  return [st.s, { open: "영업 중", soon: "곧 닫음", closed: "닫힘", unknown: "확인 필요" }[st.s], t ? `오늘 ${range(t)}` : st.t];
}

function card(r, dist, today, n = 0) {
  const [kind, name, addr, tel, , , lat, lng, hours] = r;
  const [cls, badge, text] = tone(kind, hours, today);
  const far = dist == null ? "" : dist < 1 ? `${Math.round(dist * 100) * 10}m` : `${dist.toFixed(1)}km`;
  const q = encodeURIComponent(name.replace(/[,/]/g, " "));
  const act = el("div", { className: "act" });
  if (tel) act.append(el("a", { className: "call", href: `tel:${tel.replace(/\D/g, "")}` }, ico("📞"), tel));
  const apps = el("div", { className: "apps", hidden: true });
  const menu = (icon, text, list) => {
    const b = el("button", { type: "button" }, ico(icon), text);
    b.setAttribute("aria-expanded", "false");
    b.onclick = () => {
      const open = b.getAttribute("aria-expanded") !== "true" || apps.dataset.for !== text;
      for (const o of act.querySelectorAll("button[aria-expanded]")) o.setAttribute("aria-expanded", "false");
      apps.replaceChildren(...(open ? list() : []));
      apps.dataset.for = open ? text : "";
      apps.hidden = !open;
      b.setAttribute("aria-expanded", String(open));
    };
    return b;
  };
  act.append(menu("🧭", "길찾기", () => maps(name, addr, lat, lng, true)), menu("🗺️", "지도", () => maps(name, addr, lat, lng, false)));
  const sh = el("button", { type: "button", className: "share-one", title: "공유" }, ico("📤"));
  sh.setAttribute("aria-label", `${name} 공유`);
  sh.onclick = () => share(name, [name, text && `${badge} ${text}`, addr, tel && `☎ ${tel}`].filter(Boolean).join("\n"), location.href, sh);
  const li = el("li", { className: `place ${cls}` },
    el("div", { className: "top" },
      n ? el("span", { className: `ava num ${cls}`, textContent: String(n), title: "지도의 번호" }) : ico(FACE[kind === "h" ? sort(name) : kind], "ava"),
      el("div", { className: "who" }, el("h3", { textContent: name }), el("p", { className: "when" }, el("span", { className: "badge", textContent: badge }), text)),
      far && el("span", { className: "far", textContent: far }), sh),
    addr && el("p", { className: "addr", textContent: addr }),
    act, apps);
  if (hours.replace(/\|/g, "")) li.append(el("details", {}, el("summary", { textContent: "요일별 영업시간" }), week(hours, today)));
  return li;
}

/** 갈래와 때를 고르고 누름 표시를 맞춘다. */
function pick(kind, when = view.when) {
  Object.assign(view, { kind, when, least: 0, shown: MORE });
  for (const o of box.querySelectorAll("[data-kind]")) o.setAttribute("aria-pressed", String(o.dataset.kind === kind));
  for (const o of box.querySelectorAll("[data-when]")) o.setAttribute("aria-pressed", String(o.dataset.when === when));
}

const reveal = () => box.scrollIntoView({ block: "start", behavior: SMOOTH });

function locate(auto = false) {
  const msg = $("#where");
  const fail = (text) => {
    msg.textContent = text;
    msg.scrollIntoView({ block: "center", behavior: SMOOTH });
  };
  if (!navigator.geolocation) return fail("이 브라우저에서는 위치를 쓸 수 없어요. 지역을 골라 주세요.");
  msg.textContent = "위치를 찾는 중…";
  navigator.geolocation.getCurrentPosition(async (p) => {
    view.pos = [p.coords.latitude, p.coords.longitude];
    view.least = 0;
    view.dong = "";
    if ($("#dong")) $("#dong").value = "";
    view.shown = MORE;
    msg.textContent = "내 위치에서 가까운 순서예요. 위치는 기기 밖으로 보내지 않아요.";
    await load();
    if (!auto) reveal();
  }, () => fail("위치를 가져오지 못했어요. 위치 권한을 켜거나 지역을 골라 주세요."), { timeout: 10000, maximumAge: 60000 });
}

async function start() {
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
  view.sub = $("#sub").value; // 브라우저가 새로 고침 뒤에 되살린 값을 따른다
  for (const b of box.querySelectorAll("[data-kind]")) b.onclick = () => { pick(b.dataset.kind); load(); };
  // 때만 바꾸면 받은 자료로 다시 그리면 된다. 내 주변일 때는 보일 곳이 모자라면 더 멀리까지 받아야 해 다시 받는다.
  for (const b of box.querySelectorAll("[data-when]")) b.onclick = () => { pick(view.kind, b.dataset.when); if (view.pos) load(); else draw(); };
  // 첫 화면의 바로 찾기 단추: 갈래와 때를 고르고 내 주변에서 찾는다
  for (const b of document.querySelectorAll("[data-go]")) {
    b.onclick = async () => {
      pick(...b.dataset.go.split(","));
      if (!view.pos) return locate();
      await load();
      reveal();
    };
  }
  $("#sub").onchange = (e) => { view.sub = e.target.value; again(); };
  $("#near").onclick = () => locate();
  $("#more").onclick = () => { view.shown += MORE; draw(); };
  // 시간이 지나면 영업 중·닫힘이 바뀐다
  setInterval(() => { if (!document.hidden) draw(); }, 5 * 60000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) draw(); });
  load();
  // 첫 화면: 위치를 이미 허락한 손님에게는 바로 내 주변을 보인다(허락을 묻는 창은 먼저 띄우지 않는다)
  if (!box.dataset.area && navigator.permissions) navigator.permissions.query({ name: "geolocation" }).then((p) => { if (p.state === "granted") locate(true); }, () => {});
}

/** 광고 자리(build.py ad)를 관리자가 켠 광고로 채운다. 켠 것이 없으면 자리는 숨긴 채 둔다. 설정은 5분 동안 기억한다. */
async function ads() {
  const spots = document.querySelectorAll("[data-ad]");
  const meta = document.querySelector('meta[name="yakguk-db"]');
  if (!spots.length || !meta) return;
  let cfg = null;
  try {
    const kept = JSON.parse(sessionStorage.getItem("yk-ads") || "null");
    if (kept && Date.now() - kept.at < 5 * 60000) cfg = kept.cfg;
  } catch { /* 저장소를 못 쓰는 브라우저 */ }
  if (!cfg) {
    const [url, key] = meta.content.split("|");
    try {
      const r = await fetch(`${url}/rest/v1/yakguk_settings?select=key,value&key=in.(ads_on,ads)`, { headers: { apikey: key, Authorization: `Bearer ${key}` } });
      if (!r.ok) return;
      cfg = Object.fromEntries((await r.json()).map((x) => [x.key, x.value]));
      try { sessionStorage.setItem("yk-ads", JSON.stringify({ at: Date.now(), cfg })); } catch { /* 그대로 쓴다 */ }
    } catch {
      return;
    }
  }
  if (cfg.ads_on === false || (cfg.ads_on && cfg.ads_on.on === false)) return;
  for (const spot of spots) {
    const s = (cfg.ads || {})[spot.dataset.ad];
    if (!s || !s.on) continue;
    if (s.kind === "image" && s.img) {
      const img = el("img", { src: s.img, alt: s.alt || "광고", loading: "lazy" });
      spot.replaceChildren(s.href ? el("a", { href: s.href, target: "_blank", rel: "noopener sponsored" }, img) : img);
    } else if (s.html) {
      spot.innerHTML = s.html;
      // innerHTML 로 넣은 <script> 는 돌지 않는다(애드센스 코드). 새로 만들어 끼운다.
      for (const old of spot.querySelectorAll("script")) {
        const s2 = document.createElement("script");
        for (const a of old.attributes) s2.setAttribute(a.name, a.value);
        s2.textContent = old.textContent;
        old.replaceWith(s2);
      }
    } else continue;
    spot.hidden = false;
  }
}

/** 방문 세기(sql/029). 날짜별 합계만 보낸다 — 사람을 알아볼 값은 보내지 않는다.
 * 로봇·자동화 브라우저·관리자 본인·미리보기 주소는 세지 않는다. 그날 처음인지는 이 브라우저에 마지막 온 날짜만 적어 가린다. */
function hit() {
  const meta = document.querySelector('meta[name="yakguk-db"]');
  if (!meta || location.hostname !== "yakguk.knowhow-it.com" || location.pathname.startsWith("/admin")) return;
  const ua = navigator.userAgent || "";
  if (navigator.webdriver || /bot|crawl|spider|slurp|headless|lighthouse|preview|facebookexternalhit/i.test(ua)) return;
  let fresh = false;
  try {
    if (localStorage.getItem("yk-me")) return;
    const today = new Date(Date.now() + 9 * 3600000).toISOString().slice(0, 10);
    fresh = localStorage.getItem("yk-day") !== today;
    localStorage.setItem("yk-day", today);
  } catch { /* 저장소를 못 쓰면 처음 온 사람으로 세지 않는다 */ }
  let ref = "";
  try {
    const h = document.referrer ? new URL(document.referrer).hostname : "";
    if (h === location.hostname) ref = "";
    else if (!h) ref = fresh ? "직접" : "";
    else if (h.endsWith(".knowhow-it.com")) ref = h.split(".")[0]; // 나라지원(jiwon)·내집셈(jip)
    else ref = (h.match(/(google|naver|daum|bing|kakao|zum|instagram|facebook|youtube)\./) || [])[1] || h.replace(/^www\./, "");
  } catch { /* 주소를 못 읽으면 비워 둔다 */ }
  const dev = /iPad|Tablet/i.test(ua) ? "tablet" : /Mobi|Android|iPhone/i.test(ua) ? "mobile" : "pc";
  let page = location.pathname;
  try { page = decodeURIComponent(page); } catch { /* 그대로 */ }
  const [url, key] = meta.content.split("|");
  fetch(`${url}/rest/v1/rpc/yakguk_hit`, {
    method: "POST", keepalive: true,
    headers: { apikey: key, Authorization: `Bearer ${key}`, "Content-Type": "application/json" },
    body: JSON.stringify({ p: page, r: ref, d: dev, fresh }),
  }).catch(() => {});
}

if (box) start();
ads();
hit();
