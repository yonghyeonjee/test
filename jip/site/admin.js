// 내집셈 관리자. 서버 앱이 없어 DB 함수(003_visits.sql)를 공개 키로 부른다.
// 로그인하면 8시간짜리 표를 받아 이 탭에만 둔다. 날짜를 한 번 고르면 아래 숫자가 모두 그 기간으로 바뀐다.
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
const h2 = (icon, text) => h("h2", {}, h("span", { class: "e", "aria-hidden": "true", text: icon }), text);
const num = (v) => Number(v).toLocaleString("ko-KR");

async function rpc(name, body) {
  const r = await fetch(`${DB[0]}/rest/v1/rpc/${name}`, {
    method: "POST", headers: { apikey: DB[1], "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const v = await r.json().catch(() => null);
  if (!r.ok) throw new Error(v?.message || `오류 ${r.status}`);
  return v;
}

const say = (box, text, bad) => { box.textContent = text; box.className = bad ? "msg bad" : "msg"; };
const field = (label, input) => h("div", { class: "field" }, h("label", {}, label, input));

// ── 로그인 ────────────────────────────────────────────────────────────────

function login(note = "") {
  token = "";
  sessionStorage.removeItem("jip-admin");
  const u = h("input", { type: "text", autocomplete: "username", required: true });
  const p = h("input", { type: "password", autocomplete: "current-password", required: true });
  const msg = h("p", { class: "msg", role: "status", text: note });
  root.replaceChildren(h("form", { class: "card login", onsubmit: async (ev) => {
    ev.preventDefault();
    say(msg, "확인하는 중…");
    try {
      const t = await rpc("jip_admin_login", { u: u.value, p: p.value });
      if (!t) return say(msg, "아이디나 비밀번호가 맞지 않아요.", true);
      token = t;
      sessionStorage.setItem("jip-admin", t);
      try { localStorage.setItem("jip-me", "1"); } catch { /* 저장이 막힌 브라우저 */ }
      panel();
    } catch (err) { say(msg, err.message, true); }
  } }, h2("🔐", "로그인"), field("아이디", u), field("비밀번호", p), h("button", { class: "btn go", text: "로그인" }), msg));
}

// ── 날짜 ──────────────────────────────────────────────────────────────────

const DAY = 864e5;
const iso = (ms) => new Date(ms).toISOString().slice(0, 10);
const now = () => Date.parse(iso(Date.now() + 9 * 3600e3));  // 한국의 오늘 0시(UTC 로 적은 값)
const PRESET = [["오늘", 0, 0], ["어제", 1, 1], ["7일", 6, 0], ["30일", 29, 0], ["90일", 89, 0]];
const WEEK = "일월화수목금토";
const md = (d) => `${+d.slice(5, 7)}.${+d.slice(8)}`;
const full = (d) => `${md(d)}(${WEEK[new Date(d).getUTCDay()]})`;

// ── 그림 ──────────────────────────────────────────────────────────────────

/** 막대 그림. items: [가로축 글자, 풍선 제목, 값]. 값은 풍선과 "표로 보기"에도 있다. */
function bars(items, unit, head) {
  const W = Math.max(280, Math.min(860, root.clientWidth - 36)), H = 190, L = 38, B = 24, T = 10;
  const top = Math.max(4, ...items.map((x) => x[2]));
  const mag = 10 ** Math.floor(Math.log10(top / 4));
  const step = Math.max(1, [1, 2, 5, 10].map((x) => x * mag).find((x) => x * 4 >= top));
  const hi = step * Math.ceil(top / step);
  const y = (v) => T + (H - T - B) * (1 - v / hi);
  const slot = (W - L) / items.length, w = Math.max(1, Math.min(28, slot - 2));
  const every = Math.ceil(items.length / Math.max(2, Math.floor((W - L) / 46)));
  const svg = s("svg", { class: "fit", viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": `${head} 막대 그림. 값은 아래 표에 있어요.` });
  const pop = h("div", { class: "pop", hidden: true });
  const box = h("figure", { class: "chart" }, svg, pop);
  for (let v = 0; v <= hi; v += step) {
    svg.append(s("line", { class: v ? "grid" : "axis", x1: L, x2: W, y1: y(v), y2: y(v) }),
      s("text", { class: "tick", x: L - 6, y: y(v) + 4, "text-anchor": "end", text: num(v) }));
  }
  items.forEach(([label, name, v], i) => {
    const x = L + slot * i, cx = x + slot / 2, r = Math.min(4, w / 2, y(0) - y(v));
    if (i % every === 0) svg.append(s("text", { class: "tick", x: cx, y: H - 7, "text-anchor": "middle", text: label }));
    if (v > 0) svg.append(s("path", { class: "bar s1", d: `M${cx - w / 2},${y(0)} V${y(v) + r} q0,${-r} ${r},${-r} H${cx + w / 2 - r} q${r},0 ${r},${r} V${y(0)} Z` }));
    const show = () => {
      pop.replaceChildren(h("b", { text: name }), h("div", {}, h("strong", { text: `${num(v)}${unit}` })));
      pop.hidden = false;
      const k = svg.getBoundingClientRect().width / W;
      pop.style.left = `${Math.max(0, Math.min(W * k - pop.offsetWidth, cx * k - pop.offsetWidth / 2))}px`;
      pop.style.top = `${Math.max(0, y(v) * k - pop.offsetHeight - 6)}px`;
    };
    svg.append(s("rect", { class: "hit", x, y: T, width: slot, height: H - T - B, onpointermove: show, onpointerdown: show }));
  });
  svg.addEventListener("pointerleave", () => { pop.hidden = true; });
  return box;
}

const tableOf = (head, rows) => h("details", { class: "chart" }, h("summary", { text: "표로 보기" }), h("div", { class: "scroll" },
  h("table", { class: "num" }, h("thead", {}, h("tr", {}, head.map((x) => h("th", { text: x })))),
    h("tbody", {}, rows.map((r) => h("tr", {}, r.map((x, i) => h(i ? "td" : "th", { text: x }))))))));

/** 이름 · 가는 막대 · 숫자로 늘어놓은 순위. */
function rank(items, unit, link) {
  if (!items.length) return h("p", { class: "dim", text: "이 기간에는 아직 없어요." });
  const top = Math.max(...items.map((x) => x[1])), sum = items.reduce((a, x) => a + x[1], 0);
  return h("ol", { class: "ladder" }, items.map(([name, v]) => h("li", {},
    link && name.startsWith("/") && name !== "/404" ? h("a", { href: encodeURI(name), text: name === "/" ? "첫 화면" : name }) : h("span", { text: name === "/404" ? "없는 주소" : name }),
    h("b", { text: `${num(v)}${unit}` }), h("small", { text: `${Math.round((v / sum) * 100)}%` }),
    h("i", { style: `width:${(v / top) * 100}%` }))));
}

function tile(icon, name, v, before, span) {
  const d = v - before;
  const sub = before ? `${span} ${num(before)} · ${d === 0 ? "같음" : `${d > 0 ? "▲" : "▼"} ${Math.abs(Math.round((d / before) * 100))}%`}` : `${span} 기록 없음`;
  return h("div", {}, h("dt", {}, h("span", { class: "e", "aria-hidden": "true", text: icon }), name), h("dd", { text: num(v) }), h("dd", { class: "sub", text: sub }));
}

// ── 화면 ──────────────────────────────────────────────────────────────────

function draw(out, r, d1, d2) {
  const one = d1 === d2, n = r.days.length;
  const sum = (i) => r.days.reduce((a, x) => a + x[i], 0);
  const by = (k) => r.by[k] || [];
  const people = sum(1), visits = sum(2), hits = sum(3);
  const span = one ? "하루 전" : `앞 ${n}일`;
  const hours = Array.from({ length: 24 }, (_, i) => by("hour").find((x) => +x[0] === i)?.[3] || 0);
  const dev = Object.fromEntries(by("device").map((x) => [x[0], x[2]]));
  out.replaceChildren(
    h("p", { class: "dim", text: `${full(d1)}${one ? "" : ` ~ ${full(d2)}`}${r.first ? ` · ${full(r.first)}부터 세기 시작했어요` : " · 아직 기록이 없어요"}` }),
    h("dl", { class: "tiles" }, tile("🙋", "방문자", people, r.prev[0], span), tile("🚪", "방문", visits, r.prev[1], span), tile("📄", "페이지뷰", hits, r.prev[2], span)),
    h("p", { class: "dim", text: "방문자는 하루에 한 번만 세요. 여러 날을 고르면 날마다의 방문자를 더한 값이라, 이틀 온 사람은 두 번 들어가요." }),
    one ? null : h("section", { class: "card" }, h2("📈", "날짜별 방문자"), bars(r.days.map((x) => [md(x[0]), full(x[0]), x[1]]), "명", "날짜별 방문자"),
      tableOf(["날짜", "방문자", "방문", "페이지뷰"], [...r.days].reverse().map((x) => [full(x[0]), num(x[1]), num(x[2]), num(x[3])]))),
    h("div", { class: "two" },
      h("section", { class: "card" }, h2("🧭", "들어온 곳"), rank(by("src").map((x) => [x[0], x[2]]), "회")),
      h("section", { class: "card" }, h2("🔗", "보낸 사이트"), rank(by("ref").slice(0, 10).map((x) => [x[0], x[2]]), "회"))),
    h("section", { class: "card" }, h2("📄", "많이 본 페이지"), rank(by("page").slice(0, 20).map((x) => [x[0], x[3]]), "회", true)),
    h("section", { class: "card" }, h2("🕐", "시간대별 페이지뷰"), bars(hours.map((v, i) => [`${i}시`, `${i}시~${i + 1}시`, v]), "회", "시간대별 페이지뷰"),
      tableOf(["시간", "페이지뷰"], hours.map((v, i) => [`${i}시`, num(v)]))),
    h("section", { class: "card" }, h2("📱", "기기"), rank([["휴대폰·태블릿", dev.m || 0], ["컴퓨터", dev.pc || 0]].filter((x) => x[1]).sort((a, b) => b[1] - a[1]), "회")));
}

function panel() {
  const out = h("div", { "aria-live": "polite" });
  const from = h("input", { type: "date" }), to = h("input", { type: "date" });
  const seg = h("div", { class: "seg" });
  let turn = 0;
  async function load() {
    const mine = ++turn;
    from.max = to.max = iso(now());
    for (const b of seg.children) b.setAttribute("aria-pressed", String(b.dataset.a === from.value && b.dataset.b === to.value));
    if (!from.value || !to.value) return;
    if (from.value > to.value) return out.replaceChildren(h("p", { class: "msg bad", text: "시작 날짜가 끝 날짜보다 늦어요." }));
    out.style.opacity = ".5";
    try {
      const r = await rpc("jip_admin_stats", { t: token, d1: from.value, d2: to.value });
      if (mine === turn) draw(out, r, from.value, to.value);  // 늦게 온 앞 기간의 답은 버린다
    } catch (err) {
      if (/로그인/.test(err.message)) return login("로그인이 끝났어요. 다시 로그인해 주세요.");
      if (mine === turn) out.replaceChildren(h("p", { class: "msg bad", text: err.message }));
    } finally { if (mine === turn) out.style.opacity = ""; }
  }
  for (const [name, a, b] of PRESET) {
    const d1 = iso(now() - a * DAY), d2 = iso(now() - b * DAY);
    seg.append(h("button", { type: "button", "data-a": d1, "data-b": d2, text: name, onclick: () => { from.value = d1; to.value = d2; load(); } }));
  }
  from.addEventListener("change", load);
  to.addEventListener("change", load);
  root.replaceChildren(
    h("section", { class: "card when" }, h2("🗓️", "기간"), seg, h("div", { class: "fields" }, field("시작", from), field("끝", to))),
    out, password(), h("button", { type: "button", class: "plain", text: "로그아웃", onclick: async () => {
      await rpc("jip_admin_logout", { t: token }).catch(() => {});
      login("로그아웃했어요.");
    } }));
  seg.children[2].click();
}

function password() {
  const a = h("input", { type: "password", autocomplete: "current-password", required: true });
  const b = h("input", { type: "password", autocomplete: "new-password", minlength: 10, required: true });
  const c = h("input", { type: "password", autocomplete: "new-password", required: true });
  const msg = h("p", { class: "msg", role: "status" });
  const form = h("form", { onsubmit: async (ev) => {
    ev.preventDefault();
    if (b.value !== c.value) return say(msg, "새 비밀번호 두 칸이 달라요.", true);
    say(msg, "바꾸는 중…");
    try {
      await rpc("jip_admin_password", { t: token, old_p: a.value, new_p: b.value });
      form.reset();
      say(msg, "비밀번호를 바꿨어요. 다른 기기의 로그인은 끊었어요.");
    } catch (err) { say(msg, err.message, true); }
  } }, field("지금 비밀번호", a), field("새 비밀번호(10자 이상)", b), field("새 비밀번호 한 번 더", c), h("button", { class: "btn", text: "비밀번호 바꾸기" }), msg);
  return h("details", { class: "card" }, h("summary", { text: "🔑 비밀번호 바꾸기" }), form);
}

if (!DB[0]) root.replaceChildren(h("p", { text: "DB 주소가 없어 관리자 화면을 열 수 없어요." }));
else if (token) panel();
else login();
