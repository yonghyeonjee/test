// 내집셈 관리자. 화면은 나라지원 관리자(web/app/admin 의 AdminTabs·StatsBoard·StatsExplorer)와 같은 배치다.
// 서버 앱이 없어 DB 함수(003_visits.sql, 004_admin_series.sql)를 공개 키로 부른다.
// 로그인하면 8시간짜리 표를 받아 이 탭에만 둔다. 맨 위에서 기간을 한 번 고르면 아래 숫자가 모두 그 기간으로 바뀐다.
import DB from "./db.js";

const root = document.querySelector("#admin");
const NS = "http://www.w3.org/2000/svg";
let token = sessionStorage.getItem("jip-admin") || "";

function put(n, props, kids) {
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  n.append(...kids.flat().filter((x) => x !== null && x !== undefined && x !== false));
  return n;
}
const h = (tag, props, ...kids) => put(document.createElement(tag), props, kids);
const s = (tag, props, ...kids) => put(document.createElementNS(NS, tag), props, kids);
const fmt = (v, digits = 0) => Number(v).toLocaleString("ko-KR", { maximumFractionDigits: digits, minimumFractionDigits: digits });
const add = (list) => list.reduce((a, x) => a + x, 0);

class Ended extends Error {}
async function rpc(name, body) {
  const r = await fetch(`${DB[0]}/rest/v1/rpc/${name}`, {
    method: "POST", headers: { apikey: DB[1], "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const v = await r.json().catch(() => null);
  if (!r.ok) throw new (/다시 로그인/.test(v?.message) ? Ended : Error)(v?.message || `오류 ${r.status}`);
  return v;
}
const stats = (d1, d2) => rpc("jip_admin_stats", { t: token, d1, d2 });
const series = (d1, d2, k, m) => rpc("jip_admin_series", { t: token, d1, d2, k, m });
const ended = (err) => err instanceof Ended && (login("로그인이 끝났습니다. 다시 로그인해 주세요."), true);

const say = (box, text, bad) => { box.textContent = text; box.className = bad ? "msg bad" : "msg"; };
const field = (label, props) => { const input = h("input", { class: "field", required: true, ...props }); return [h("label", {}, label, input), input]; };

function mark() {
  const v = s("svg", { viewBox: "0 0 32 32", width: 28, height: 28, "aria-hidden": "true" });
  v.append(s("rect", { width: 32, height: 32, rx: 9, fill: "#2563eb" }), s("path", { d: "M6 16 16 7l10 9v9a1 1 0 0 1-1 1h-6v-7h-6v7H7a1 1 0 0 1-1-1z", fill: "#fff" }));
  return v;
}

// ── 로그인 ────────────────────────────────────────────────────────────────

function login(note = "") {
  token = "";
  sessionStorage.removeItem("jip-admin");
  const [ul, u] = field("아이디", { type: "text", autocomplete: "username" });
  const [pl, p] = field("비밀번호", { type: "password", autocomplete: "current-password" });
  const msg = h("p", { class: "msg", role: "status", text: note });
  const go = h("button", { class: "btn", text: "로그인" });
  root.replaceChildren(h("div", { class: "gate" }, h("form", { class: "card", onsubmit: async (ev) => {
    ev.preventDefault();
    go.disabled = true;
    go.textContent = "확인 중...";
    try {
      const t = await rpc("jip_admin_login", { u: u.value, p: p.value });
      if (!t) return say(msg, "아이디나 비밀번호가 맞지 않습니다.", true);
      token = t;
      sessionStorage.setItem("jip-admin", t);
      try { localStorage.setItem("jip-me", "1"); } catch { /* 저장이 막힌 브라우저 */ }
      panel();
    } catch (err) { say(msg, err.message, true); } finally { go.disabled = false; go.textContent = "로그인"; }
  } }, h("div", { class: "brand" }, mark(), "내집셈"), h("h1", { text: "관리자 로그인" }),
  h("p", { class: "sub", text: "운영 화면입니다. 검색엔진에 노출되지 않습니다." }), ul, pl, msg, go,
  h("p", { class: "tip", text: "10번 틀리면 10분 동안 잠깁니다." }))));
}

// ── 날짜. 모두 한국 날짜 "YYYY-MM-DD" 로 다룬다 ─────────────────────────────

const DAY = 864e5;
const FIRST = "2026-12-27";  // 세기 시작한 날
const iso = (ms) => new Date(ms).toISOString().slice(0, 10);
const today = () => iso(Date.now() + 9 * 3600e3);
const back = (d, n) => iso(Date.parse(d) - n * DAY);
const spanOf = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / DAY) + 1;
const PRESETS = [["today", "오늘"], ["yday", "어제"], ["7d", "7일"], ["30d", "30일"], ["90d", "90일"], ["year", "올해"], ["all", "전체"], ["custom", "직접"]];
function preset(key) {
  const t = today();
  if (key === "today") return [t, t];
  if (key === "yday") return [back(t, 1), back(t, 1)];
  if (key === "year") return [`${t.slice(0, 4)}-01-01`, t];
  if (key === "all") return [FIRST < t ? FIRST : t, t];
  return [back(t, parseInt(key, 10) - 1), t];
}

// ── 부품 ──────────────────────────────────────────────────────────────────

const PALETTE = ["#4A6CF7", "#03C75A", "#EA4335", "#F59E0B", "#0C8484", "#10A37F", "#8B5CF6", "#EC4899", "#64748B", "#A16207", "#0EA5E9", "#84CC16", "#9AA3AF"];
const REST = "(기타)", NOREF = "(알 수 없음·기타)";
const FIXED = { "직접": "#9AA3AF", "네이버": "#03C75A", "다음": "#4A6CF7", "구글": "#EA4335", "빙": "#0C8484", "카카오톡": "#F59E0B", "이웃 사이트": "#8B5CF6", "SNS": "#EC4899",
  "다른 사이트": "#0EA5E9", m: "#4A6CF7", pc: "#F59E0B", [REST]: "#CBD5E1", [NOREF]: "#CBD5E1" };
const NAMES = { m: "휴대폰·태블릿", pc: "컴퓨터", "/": "첫 화면", "/404": "없는 주소" };
const nice = (k, kind) => (kind === "hour" ? `${k}시` : NAMES[k] || k);

function seg(items, value, pick, label) {
  return h("div", { class: "seg", role: "group", "aria-label": label }, items.map(([v, t, off]) =>
    h("button", { type: "button", text: t, disabled: off, "aria-pressed": String(v === value), onclick: () => pick(v) })));
}

/** 날짜·값 줄들을 값별로 더해 큰 것부터. */
function byKey(rows) {
  const m = new Map();
  for (const [, k, n] of rows) m.set(k, (m.get(k) || 0) + n);
  return [...m].sort((a, b) => b[1] - a[1]);
}

/** 순위 줄. color 를 주면 번호 대신 색 표가 붙는다. sum 은 비율의 분모. */
function rank(items, sum, { kind = "", unit = "", color } = {}) {
  if (!items.length) return h("p", { class: "none", text: "이 기간에는 기록이 없습니다." });
  const top = Math.max(...items.map((x) => x[1]), 1);
  return h("ol", { class: color ? "rank wide" : "rank" }, items.map(([k, n], i) => h("li", {},
    color ? h("i", { class: "dot", style: `background:${color(k)}` }) : h("span", { class: "no num", text: i + 1 }),
    kind === "page" && k.startsWith("/") && k !== "/404"
      ? h("a", { class: "name", href: encodeURI(k), target: "_blank", rel: "noopener", title: k, text: nice(k) }) : h("span", { class: "name", title: nice(k, kind), text: nice(k, kind) }),
    h("span", { class: "track", "aria-hidden": "true" }, h("i", { style: `width:${(n / (color ? Math.max(sum, 1) : top)) * 100}%${color ? `;background:${color(k)}` : ""}` })),
    h("span", { class: "n num", text: fmt(n) + unit }), h("span", { class: "p num", text: `${sum ? fmt((n / sum) * 100, color ? 1 : 0) : 0}%` }))));
}
const card = (title, note, body) => h("section", { class: "card" }, h("div", { class: "row" }, h("h3", { text: title }), h("span", { text: note })), body);

// ── 통계 ──────────────────────────────────────────────────────────────────

const vs = (a, b) => (b > 0 ? ` (${a >= b ? "+" : ""}${fmt(((a - b) / b) * 100)}%)` : "");

/** 하루 평균과 견주기. 고른 기간과 상관없이 오늘 기준. 평균은 세기 시작한 뒤의 다 찬 날들로만 낸다. */
async function compare(box) {
  const t = today();
  const [long, now, week] = await Promise.all([stats(back(t, 28), t), stats(t, t), stats(back(t, 7), back(t, 1))]);
  const first = long.first || t;
  const at = new Map(long.days.map((x) => [x[0], x]));
  const mean = (backs, i) => { const v = backs.map((n) => back(t, n)).filter((d) => d >= first).map((d) => at.get(d)?.[i] || 0); return v.length ? add(v) / v.length : null; };
  const upTo = (n) => Array.from({ length: n }, (_, i) => i + 1);
  const cell = (v, u, digits = 1) => (v === null ? "–" : fmt(v, digits) + u);
  const line = (name, i, u) => {
    const a7 = mean(upTo(7), i), y = mean([1], i);
    return h("tr", {}, h("th", { text: name }), h("td", { text: fmt(at.get(t)?.[i] || 0) + u }),
      h("td", {}, cell(y, u, 0), y !== null && a7 ? h("small", { text: vs(y, a7) }) : null),
      h("td", { text: cell(a7, u) }), h("td", { text: cell(mean(upTo(28), i), u) }), h("td", { text: cell(mean([7, 14, 21, 28], i), u) }));
  };
  // 이 시각까지: 지난 날은 지금 시(時)의 몫을 지난 분만큼만 쳐서 같은 시각까지로 맞춘다.
  const clock = (Date.now() + 9 * 3600e3) % DAY, hour = Math.floor(clock / 3600e3), part = (clock % 3600e3) / 3600e3;
  const until = (r, f) => add((r.by.hour || []).map(([k, , n]) => (+k < hour ? n : +k === hour ? n * f : 0)));
  const daysIn = upTo(7).filter((n) => back(t, n) >= first).length;
  const sofar = until(now, 1), usual = daysIn ? until(week, part) / daysIn : 0;
  box.replaceChildren(h("div", { class: "row" }, h("h3", { text: "하루 평균과 견주기" }), h("span", { text: "위에서 고른 기간과 상관없이 오늘 기준 · 평균은 오늘을 뺀 지난 날들" })),
    h("div", { class: "scroll" }, h("table", { class: "num" }, h("thead", {}, h("tr", {}, ["", "오늘(지금까지)", "어제", "7일 평균", "28일 평균", "같은 요일 평균(4주)"].map((x) => h("th", { text: x })))),
      h("tbody", {}, line("방문자", 1, "명"), line("방문", 2, "번"), line("페이지뷰", 3, "회")))),
    h("p", { class: "pace" }, "오늘 이 시각까지 방문 ", h("b", { text: `${fmt(sofar)}번` }),
      daysIn ? ` — 지난 ${daysIn}일은 같은 시각까지 평균 ${fmt(usual, 1)}번${vs(sofar, usual)}. 어제 옆 괄호는 7일 평균과 견준 것입니다.` : ". 하루가 다 차면 여기에 평균이 나옵니다."));
  box.hidden = false;
}

function circles(m, pc) {
  const big = Math.max(m, pc, 1), rad = (v) => Math.max(6, 46 * Math.sqrt(v / big));
  const one = (x, v, c, name) => [s("circle", { cx: x, cy: 55, r: rad(v), fill: c, "fill-opacity": .28, stroke: c }), s("text", { x, y: 59, text: name })];
  return h("figure", { class: "box" }, s("svg", { viewBox: "0 0 220 110", role: "img", "aria-label": `휴대폰 ${fmt(m)}번과 컴퓨터 ${fmt(pc)}번의 크기 비교` },
    one(62, m, "#4A6CF7", "휴대폰"), one(158, pc, "#F59E0B", "컴퓨터")),
  h("figcaption", { text: `원의 넓이가 방문 수입니다. 휴대폰·태블릿 ${fmt(m)}번, 컴퓨터 ${fmt(pc)}번.` }));
}

const MEASURE = { people: ["방문자", "명", 1], visits: ["방문", "번", 2], hits: ["페이지뷰", "회", 3] };
const UNITS = { hour: "시간", day: "일", week: "주", month: "월", year: "년" };
const DIMS = { src: "들어온 곳", ref: "보낸 사이트", page: "화면", device: "기기" };

/** 날짜가 들어갈 칸의 열쇠. 주는 월요일 날짜. */
function bucket(unit, d) {
  if (unit === "week") return back(d, (new Date(d).getUTCDay() + 6) % 7);
  return unit === "month" ? d.slice(0, 7) : unit === "year" ? d.slice(0, 4) : d;
}
const short = (unit, k) => (unit === "hour" ? `${+k.slice(11)}시` : unit === "month" ? `${+k.slice(5)}월` : unit === "year" ? k : k.slice(5).replace("-", "."));

/** 날짜별 흐름. 자료·단위·나누기를 고르면 쌓은 막대와 값별 표가 바뀐다. */
function explorer(d1, d2, days) {
  const n = spanOf(d1, d2);
  let m = "people", dim = "src", unit = n <= 2 ? "hour" : n <= 100 ? "day" : n <= 740 ? "week" : "month", turn = 0;
  const pick = h("div", { class: "pick" }), out = h("div", { "aria-live": "polite" });
  async function load() {
    const mine = ++turn;
    if (m === "hits" && !["page", "device"].includes(dim)) dim = "page";  // 들어온 곳은 방문할 때 한 번만 적는다
    const dims = Object.entries(DIMS).filter(([k]) => m !== "hits" || k === "page" || k === "device");
    pick.replaceChildren(h("span", { text: "자료" }), seg(Object.entries(MEASURE).map(([k, v]) => [k, v[0]]), m, (v) => { m = v; load(); }, "자료"),
      h("span", { text: "단위" }), seg(Object.entries(UNITS).map(([k, v]) => [k, v, k === "hour" && n > 31]), unit, (v) => { unit = v; load(); }, "단위"),
      h("span", { text: "나누기" }), unit === "hour" ? seg([["", "시간 단위는 나누지 않습니다", true]], "", null, "나누기") : seg(dims, dim, (v) => { dim = v; load(); }, "나누기"));
    out.style.opacity = ".5";
    try {
      const rows = await series(d1, d2, unit === "hour" ? "hour" : dim, m);
      if (mine === turn) draw(rows);
    } catch (err) {
      if (!ended(err) && mine === turn) out.replaceChildren(h("p", { class: "msg bad", text: err.message }));
    } finally { if (mine === turn) out.style.opacity = ""; }
  }
  function draw(rows) {
    const [name, u, col] = MEASURE[m];
    const total = add(days.map((x) => x[col])), rest = dim === "ref" ? NOREF : REST;
    const cells = new Map();  // 칸 → 값별 수
    const put1 = (b, k, v) => { const c = cells.get(b); if (c && v > 0) c.set(k, (c.get(k) || 0) + v); };
    if (unit === "hour") {
      for (const [d] of days) for (let i = 0; i < 24; i++) cells.set(`${d} ${String(i).padStart(2, "0")}`, new Map());
      for (const [d, k, v] of rows) put1(`${d} ${k.padStart(2, "0")}`, name, v);
    } else {
      for (const [d] of days) cells.set(bucket(unit, d), new Map());
      const seen = new Map();
      for (const [d, k, v] of rows) { put1(bucket(unit, d), k, v); seen.set(d, (seen.get(d) || 0) + v); }
      for (const x of days) put1(bucket(unit, x[0]), rest, x[col] - (seen.get(x[0]) || 0));
    }
    const list = byKey([...cells.values()].flatMap((c) => [...c].map(([k, v]) => [0, k, v])));
    const keys = list.map((x) => x[0]), color = (k) => FIXED[k] || PALETTE[keys.indexOf(k) % PALETTE.length];
    const cols = [...cells], max = Math.max(1, ...cols.map(([, c]) => add([...c.values()])));
    const dense = cols.length > 90, wide = Math.max(dense ? 4 : 7, (root.clientWidth - 80) / cols.length), every = Math.ceil(Math.max(44 / wide, cols.length / 12 / (dense ? 4 : 1)));
    const pop = h("span", { class: "pop num", hidden: true });
    const inner = h("div", { class: "flow-in", style: `min-width:${cols.length * (dense ? 4 : 7)}px` });
    const flow = h("div", { class: "flow" }, inner);
    inner.append(pop, h("div", { class: dense ? "cols dense" : "cols", role: "img", "aria-label": `${name} ${UNITS[unit]} 단위 막대 그래프`, onpointerleave: () => { pop.hidden = true; } }, cols.map(([b, c], i) => {
      const sum = add([...c.values()]);
      const show = () => {
        pop.textContent = `${unit === "hour" && n > 1 ? `${b.slice(5, 10).replace("-", ".")} ` : ""}${short(unit, b)} · ${fmt(sum)}${u}${sum && unit !== "hour" ? ` (${keys.filter((k) => c.has(k)).map((k) => `${nice(k)} ${fmt(c.get(k))}`).join(", ")})` : ""}`;
        pop.hidden = false;
        const w = inner.clientWidth, left = ((i + .5) / cols.length) * w - pop.offsetWidth / 2;
        pop.style.left = `${Math.max(flow.scrollLeft, Math.min(flow.scrollLeft + flow.clientWidth - pop.offsetWidth, left))}px`;
        pop.style.top = `${Math.max(-30, 160 * (1 - sum / max) - pop.offsetHeight - 4)}px`;
      };
      return h("div", { onpointerenter: show, onpointerdown: show }, sum ? keys.filter((k) => c.has(k)).map((k) => h("i", { style: `height:${(c.get(k) / max) * 100}%;background:${color(k)}` })) : h("i", { class: "zero" }));
    })), h("div", { class: dense ? "days dense" : "days" }, cols.map(([b], i) => h("span", { text: (cols.length - 1 - i) % every === 0 ? short(unit, b) : "" }))));
    out.replaceChildren(h("div", { class: "sum num" }, h("b", {}, fmt(total), h("small", { text: u })),
      h("span", { text: `하루 평균 ${fmt(total / n, 1)} · ${d1} ~ ${d2} · ${UNITS[unit]} 단위${unit === "hour" ? "" : ` · ${DIMS[dim]}별`}` })), flow,
    unit === "hour" ? "" : rank(list, total, { kind: dim, color }));
    flow.scrollLeft = flow.scrollWidth;
  }
  load();
  return h("div", { class: "card panel" }, h("h3", { text: "날짜별 흐름" }), h("p", { class: "foot", style: "margin-top:2px", text: "위에서 고른 기간 그대로입니다. 자료·단위·나누기만 여기서 바꿉니다." }), pick, out);
}

function statsBoard() {
  let key = "30d", [d1, d2] = preset(key), turn = 0;
  const when = h("div", { class: "when" }), body = h("div", { "aria-live": "polite" }), base = h("div", { class: "box base", hidden: true }), rest = h("div");
  const own = (label, value, set) => h("input", { class: "field", type: "date", min: FIRST, max: today(), value, "aria-label": label, onchange: (ev) => { if (ev.target.value) { set(ev.target.value); load(); } } });
  function bar(busy) {
    when.replaceChildren(seg(PRESETS, key, (v) => { key = v; if (v !== "custom") [d1, d2] = preset(v); load(); }, "기간"),
      key === "custom" ? h("span", { class: "own" }, own("시작일", d1, (v) => { d1 = v; if (d2 < v) d2 = v; }), h("span", { class: "faint", text: "~" }), own("끝일", d2, (v) => { d2 = v; if (d1 > v) d1 = v; })) : "",
      h("span", { class: "span num", text: `${d1} ~ ${d2} · ${spanOf(d1, d2)}일${busy ? " · 불러오는 중…" : ""}` }));
  }
  async function load() {
    const mine = ++turn, a = d1, b = d2, n = spanOf(a, b);
    bar(true);
    body.style.opacity = rest.style.opacity = ".5";
    try {
      const [r, land] = await Promise.all([stats(a, b), series(a, b, "page", "visits")]);
      if (mine !== turn) return;  // 늦게 온 앞 기간의 답은 버린다
      const [people, visits, hits] = [1, 2, 3].map((i) => add(r.days.map((x) => x[i])));
      const by = (k, i) => (r.by[k] || []).map((x) => [x[0], x[i]]).filter((x) => x[1] > 0).sort((x, y) => y[1] - x[1]);
      const dev = Object.fromEntries(by("device", 2));
      const per = (v, prev, u) => (n > 1 ? `하루 평균 ${fmt(v / n, 1)}${u}` : prev ? `하루 전 ${fmt(prev)}${u}${vs(v, prev)}` : "하루 전 기록 없음");
      const tile = (name, v, sub) => h("div", { class: "box" }, h("dt", { text: name }), h("dd", { class: "num", text: v }), h("dd", { class: "num", text: sub }));
      body.replaceChildren(h("div", { class: "top" }, h("dl", { class: "tiles" },
        tile("방문자", `${fmt(people)}명`, per(people, r.prev[0], "명")), tile("방문", `${fmt(visits)}번`, per(visits, r.prev[1], "번")), tile("페이지뷰", `${fmt(hits)}회`, per(hits, r.prev[2], "회")),
        tile("방문 1번당 화면", visits ? `${fmt(hits / visits, 2)}개` : "–", "페이지뷰 ÷ 방문")), circles(dev.m || 0, dev.pc || 0)));
      rest.replaceChildren(h("div", { class: "cards" },
        card("들어온 곳", "방문", rank(by("src", 2).slice(0, 10), visits)), card("보낸 사이트", "방문", rank(by("ref", 2).slice(0, 10), visits)),
        card("처음 열린 화면", "방문", rank(byKey(land).slice(0, 10), visits, { kind: "page" })), card("많이 본 화면", "페이지뷰", rank(by("page", 3).slice(0, 10), hits, { kind: "page" })),
        card("많이 보는 시간", "페이지뷰", rank(by("hour", 3).slice(0, 10), hits, { kind: "hour" })), card("기기", "방문", rank(by("device", 2), visits))),
      explorer(a, b, r.days));
    } catch (err) {
      if (!ended(err) && mine === turn) { body.replaceChildren(h("p", { class: "msg bad", text: err.message })); rest.replaceChildren(); }
    } finally { if (mine === turn) { bar(false); body.style.opacity = rest.style.opacity = ""; } }
  }
  load();
  compare(base).catch(() => { /* 이 칸이 없어도 나머지 통계는 그대로 쓴다 */ });
  return h("section", { id: "a-visit" }, h("div", { class: "card panel" },
    h("div", { class: "row" }, h("h2", { text: "통계" }), h("span", { text: "기간을 고르면 아래 숫자·순위·그래프가 모두 그 기간으로 바뀝니다" })), when, body, base), rest,
  h("p", { class: "foot", text: "방문자는 하루에 한 번만 셉니다. 여러 날을 고르면 날마다의 방문자를 더한 값이라 이틀 온 사람은 두 번 들어갑니다. 방문은 한 탭에서 첫 화면을 열 때 한 번이고, 로봇과 관리자로 로그인한 브라우저는 빼고 셉니다." }),
  h("p", { class: "foot", text: "통계에는 개인을 식별할 수 있는 정보가 들어 있지 않습니다. IP·브라우저 정보는 저장하지 않습니다. 2026년 12월 27일부터 셉니다. 시각은 한국 기준입니다." }));
}

// ── 설정 ──────────────────────────────────────────────────────────────────

function settings() {
  const [al, a] = field("지금 비밀번호", { type: "password", autocomplete: "current-password" });
  const [bl, b] = field("새 비밀번호(10자 이상)", { type: "password", autocomplete: "new-password", minlength: 10 });
  const [cl, c] = field("새 비밀번호 한 번 더", { type: "password", autocomplete: "new-password" });
  const msg = h("p", { class: "msg", role: "status" });
  const form = h("form", { class: "pw", onsubmit: async (ev) => {
    ev.preventDefault();
    if (b.value !== c.value) return say(msg, "새 비밀번호 두 칸이 다릅니다.", true);
    say(msg, "바꾸는 중…");
    try {
      await rpc("jip_admin_password", { t: token, old_p: a.value, new_p: b.value });
      form.reset();
      say(msg, "비밀번호를 바꿨습니다. 다른 기기의 로그인은 끊었습니다.");
    } catch (err) { if (!ended(err)) say(msg, err.message, true); }
  } }, al, bl, cl, msg, h("button", { class: "btn", text: "비밀번호 바꾸기" }));
  return h("section", { id: "a-settings", class: "card panel" }, h("h2", { text: "비밀번호" }), form);
}

const TABS = [["#a-visit", "통계"], ["#a-settings", "설정"]];

function panel() {
  const parts = [statsBoard(), settings()];
  const nav = h("nav", { class: "tabs", role: "tablist", "aria-label": "관리자 메뉴" }, TABS.map(([id, t]) =>
    h("button", { type: "button", role: "tab", text: t, onclick: () => { history.replaceState(null, "", id); show(id); window.scrollTo({ top: 0 }); } })));
  const show = (cur) => TABS.forEach(([id], i) => { parts[i].hidden = id !== cur; nav.children[i].setAttribute("aria-selected", String(id === cur)); });
  const read = () => show(TABS.some(([id]) => id === location.hash) ? location.hash : "#a-visit");
  read();
  window.onhashchange = read;
  root.replaceChildren(nav, h("div", { class: "head" }, h("h1", { text: "관리자" }), h("div", {}, h("button", { type: "button", text: "로그아웃", onclick: async () => {
      await rpc("jip_admin_logout", { t: token }).catch(() => {});
      login("로그아웃했습니다.");
    } }))), ...parts);
}

if (!DB[0]) root.replaceChildren(h("p", { text: "DB 주소가 없어 관리자 화면을 열 수 없습니다." }));
else if (token) panel();
else login();
