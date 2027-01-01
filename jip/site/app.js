// 내집셈 화면. 검색에 잡혀야 하는 글과 숫자는 쪽을 만들 때 HTML 로 이미 들어 있고(jip/pages.py),
// 여기는 손님이 숫자를 바꿔 다시 세는 일과 아파트 찾기, 그림 위의 값 읽기만 한다.
// 계산은 calc.js, 금리·세율 같은 기준값은 params.js(쪽을 만들 때 DB 에서 골라 적는다).
// 바깥에서 온 글자(아파트 이름 등)는 textContent 로만 넣는다.
import BASE from "./params.js";
import { buyCost, conversionRate, monthlyPayment, scenario } from "./calc.js";
import { search } from "./search.js";
import { paint, recent, share, toast, toggle, visited } from "./saved.js";

// 수도권 밖은 대출 기준이 다르다(params.js 의 rest). 계산기가 집이 있는 곳에 맞춰 바꾼다.
let P = BASE;
const usePlace = (rest) => { P = rest && BASE.rest ? { ...BASE, ...BASE.rest } : BASE; };

const NS = "http://www.w3.org/2000/svg";

/** 요소 하나. props 의 text 는 글자로, on* 은 듣는 함수로, 나머지는 속성으로. */
function make(ns, tag, props, kids) {
  const n = ns ? document.createElementNS(ns, tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "text") n.textContent = v;
    else if (k.startsWith("on")) n.addEventListener(k.slice(2), v);
    else n.setAttribute(k, v === true ? "" : v);
  }
  for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) n.append(kid);
  return n;
}
const h = (tag, props, ...kids) => make(null, tag, props, kids);
const s = (tag, props, ...kids) => make(NS, tag, props, kids);
/** 글자 옆에 붙이는 선 아이콘(icons.svg)과, 둥근 네모 안에 든 이모지. 꾸밈이라 화면 읽어 주는 프로그램에는 숨긴다(pages.py 의 emo, ico 와 같다). */
const ICON = {
  "🏠": "home", "🔑": "key", "📅": "calendar", "🏦": "bank", "⚠️": "warn", "💳": "card", "💰": "wallet", "🗓️": "calendar",
  "📈": "up", "📊": "bars", "🧾": "receipt", "🏷️": "tag", "🙋": "user", "📉": "down", "⚖️": "scale", "🎯": "target",
  "🔄": "swap", "🌡️": "thermo", "⏱️": "clock", "🧮": "calc", "🔁": "swap", "📍": "pin", "🏢": "building",
};
const emo = (ch) => s("svg", { class: "e", "aria-hidden": "true" }, s("use", { href: `/icons.svg#${ICON[ch]}` }));
const ico = (ch, cls) => h("span", { class: cls ? `ico ${cls}` : "ico", "aria-hidden": "true", text: ch });

const num = (v) => v.toLocaleString("ko-KR");
function money(v) {
  const man = Math.floor(Math.abs(v) / 1e4 + 0.5);
  const eok = Math.floor(man / 1e4);
  const rest = man % 1e4;
  const sign = v < 0 && man ? "-" : "";
  if (eok && rest) return `${sign}${num(eok)}억 ${num(rest)}만`;
  if (eok) return `${sign}${num(eok)}억`;
  return rest ? `${sign}${num(rest)}만` : "0";
}
const won = (v) => money(v) + "원";
const short = (v) => (v === 0 ? "0" : Math.abs(v) >= 1e8 ? `${+(v / 1e8).toFixed(1)}억` : `${num(Math.round(v / 1e4))}만`);
const pct = (x, d = 1) => `${(x * 100).toFixed(d)}%`;
/** 오르내림을 적는 꼴: +2.5%, 0%, -5% */
const tidy = (x) => (x > 0 ? "+" : "") + (x * 100).toFixed(1).replace(/\.0$/, "") + "%";

const NAME = { buy: "매매", jeonse: "전세", wolse: "월세" };
const EMO = { buy: "🏠", jeonse: "🔑", wolse: "📅" };
const CLS = { buy: "s1", jeonse: "s2", wolse: "s3" };
const ITEM = {
  acquisition: "살 때 세금·중개보수", loanInterest: "대출이자", opportunity: "내 돈의 기회비용", holding: "재산세",
  selling: "팔 때 중개보수", priceChange: "집값 변동", brokerage: "중개보수", guaranteeFee: "보증료", rent: "월세", taxCredit: "세액공제",
};

// ── 그림에 함께 쓰는 것 ─────────────────────────────────────────────────────

/** lo~hi 를 덮는 깔끔한 눈금(pages.py 의 ticks 와 같다). */
function ticks(lo, hi, n = 4) {
  if (hi <= lo) hi = lo + 1;
  const raw = (hi - lo) / n;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((x) => x * mag).find((x) => x >= raw);
  const out = [];
  for (let v = Math.floor(lo / step) * step; v < hi + step * 0.999; v += step) out.push(v);
  return out;
}

/** 손가락으로 눌러 띄운 말풍선은 그림 밖을 누를 때까지 둔다(마우스는 그림을 벗어나면 바로 지운다). */
let shown = null;
document.addEventListener("pointerdown", (ev) => {
  if (shown && !(ev.target instanceof Element && ev.target.closest("figure.chart"))) { shown(); shown = null; }
});

/** 그림 하나에 말풍선 하나. rows: [계열 class 또는 null, 값, 이름] */
function tipFor(figure) {
  const tip = h("div", { class: "pop", hidden: true });
  figure.append(tip);
  return {
    show(title, rows, x, y) {
      tip.replaceChildren(h("b", { text: title }), ...rows.map(([cls, value, name]) =>
        h("div", {}, cls && h("i", { class: `key ${cls}` }), h("strong", { text: value }), name && h("span", { text: name }))));
      tip.hidden = false;
      const box = figure.getBoundingClientRect();
      const left = Math.min(Math.max(4, x - box.left + 12), box.width - tip.offsetWidth - 4);
      tip.style.left = `${left}px`;
      tip.style.top = `${Math.max(4, y - box.top - tip.offsetHeight - 10)}px`;
    },
    hide() { tip.hidden = true; },
  };
}

/** 선 그림 위를 움직이면 가장 가까운 가로 자리를 찾아 세로선과 값을 보여 준다. 화살표 키로도 움직인다. */
function crosshair(figure, svg, geo, count, read, start = 0) {
  const tip = tipFor(figure);
  const line = s("line", { class: "cross", y1: geo.T, y2: geo.H - geo.B, visibility: "hidden" });
  svg.append(line);
  let at = start;
  const x = (i) => geo.L + (i * (geo.W - geo.L - geo.R)) / (count - 1);
  const show = (i) => {
    at = Math.min(count - 1, Math.max(0, i));
    const box = svg.getBoundingClientRect();
    line.setAttribute("x1", x(at));
    line.setAttribute("x2", x(at));
    line.setAttribute("visibility", "visible");
    const [title, rows] = read(at);
    tip.show(title, rows, box.left + (x(at) / geo.W) * box.width, box.top + (geo.T / geo.H) * box.height + 24);
  };
  const hide = () => { line.setAttribute("visibility", "hidden"); tip.hide(); };
  const move = (ev) => {
    const box = svg.getBoundingClientRect();
    const px = ((ev.clientX - box.left) / box.width) * geo.W;
    show(Math.round(((px - geo.L) / (geo.W - geo.L - geo.R)) * (count - 1)));
    shown = hide;
  };
  svg.addEventListener("pointermove", move);
  svg.addEventListener("pointerdown", move);
  svg.addEventListener("pointerleave", (ev) => { if (ev.pointerType === "mouse") hide(); });
  svg.setAttribute("tabindex", "0");
  svg.addEventListener("focus", () => show(at));
  svg.addEventListener("blur", hide);
  svg.addEventListener("keydown", (ev) => {
    if (ev.key === "ArrowLeft" || ev.key === "ArrowRight") { ev.preventDefault(); show(at + (ev.key === "ArrowLeft" ? -1 : 1)); }
  });
}

/** 쪽에 이미 그려져 있는 그림(실거래가 흐름, 거래량)에 값 읽기를 붙인다. */
function initCharts() {
  for (const figure of document.querySelectorAll("figure.chart[data-line]")) {
    const data = JSON.parse(figure.dataset.line);
    const svg = figure.querySelector("svg");
    const [W, H, L, R, T, B] = data.g;
    crosshair(figure, svg, { W, H, L, R, T, B }, data.m.length, (i) => {
      const rows = data.s.filter(([, , vals]) => vals[i] !== null).map(([name, cls, vals]) => [cls, won(vals[i]), name]);
      return [data.m[i], rows.length ? rows : [[null, "거래 없음", ""]]];
    }, data.m.length - 1);
  }
  for (const figure of document.querySelectorAll("figure.chart")) {
    const marks = figure.querySelectorAll("[data-tip]");  // 막대와, 그 달의 칸 전체를 덮는 투명한 자리
    if (!marks.length) continue;
    const tip = tipFor(figure);
    for (const mark of marks) {
      const [month, value] = mark.dataset.tip.split(" · ");
      const show = (ev) => { tip.show(month, [["s1 box", value, ""]], ev.clientX, ev.clientY); shown = tip.hide; };
      mark.addEventListener("pointermove", show);
      mark.addEventListener("pointerdown", show);
      mark.addEventListener("pointerleave", (ev) => { if (ev.pointerType === "mouse") tip.hide(); });
    }
  }
}

// ── 아파트 찾기 ─────────────────────────────────────────────────────────────

/**
 * 찾기 칸은 쪽에 여럿 있을 수 있다(머리, 첫 화면, 비교). 목록은 처음 쓸 때 한 번만 받아 함께 쓴다.
 * 빈칸이면 최근 본 아파트를, 글자를 넣으면 지역과 아파트를 보여 준다. 위아래 화살표로 고른다.
 * 칸에 data-pick 이 있으면 쪽을 옮기지 않고 고른 일련번호를 pick 이벤트로 알린다.
 */
const SHOW = 30;
function initFind() {
  let all = null;
  let places = [];  // [이름, 덧말, 주소]
  let loading = null;
  const norm = (t) => t.replace(/\s+/g, "").toLowerCase();
  const gather = (rows) => {
    const seen = new Map();
    for (const [, , where, dong] of rows) {
      const [sido, ...gu] = where.split(" ");
      const at = `/${sido}/${gu.join("-")}/`;
      seen.set(`/${sido}/`, [sido, "지역", `/${sido}/`]);
      seen.set(at, [gu.join(" "), sido, at]);
      seen.set(`${at}${dong}`, [dong, where, `${at}${dong.replaceAll(" ", "-")}/`]);
    }
    places = [...seen.values()];
  };
  for (const form of document.querySelectorAll("form.find")) {
    form.hidden = false;
    const input = form.querySelector("input");
    const list = form.querySelector("ul");
    const pick = "pick" in form.dataset;
    const item = (icon, name, sub, href, seq) => h("li", {}, h("a", { href, onclick: pick && ((ev) => {
      ev.preventDefault();
      form.dispatchEvent(new CustomEvent("pick", { detail: seq }));
      input.value = "";
      list.hidden = true;
      input.focus();
    }) }, emo(icon), name, h("span", { text: sub })));
    const show = () => {
      const q = norm(input.value);
      list.replaceChildren();
      if (!q) {
        const last = recent();
        if (last.length) list.append(h("li", { class: "cap", text: "최근 본 아파트" }), ...last.map(([seq, name, where]) => item("⏱️", name, where, `/apt/${seq}/`, seq)));
        list.hidden = !last.length;
        return;
      }
      if (!all) { list.hidden = true; return; }
      if (!pick) {
        const near = places.filter(([name, sub]) => norm(name).includes(q) || norm(sub + name).includes(q))
          .sort((x, y) => norm(x[0]).indexOf(q) - norm(y[0]).indexOf(q) || x[0].length - y[0].length).slice(0, 3);
        for (const [name, sub, href] of near) list.append(item("📍", name, sub, encodeURI(href)));
      }
      const hits = search(all, input.value);
      for (const [seq, name, gu, dong] of hits.slice(0, SHOW)) list.append(item("🏢", name, `${gu} ${dong}`, `/apt/${seq}/`, seq));
      if (hits.length > SHOW) list.append(h("li", { class: "none", text: `${num(hits.length - SHOW)}곳이 더 있어요. “시흥 신명”처럼 지역을 함께 넣어 보세요.` }));
      if (!list.children.length) list.append(h("li", { class: "none", text: "찾는 아파트가 없어요. 이름을 줄여서 넣어 보세요." }));
      list.hidden = false;
    };
    const load = () => {
      show();
      loading ??= fetch("/search.json").then((r) => r.json()).then((d) => { all = d; gather(d); }).catch(() => { all = []; });
      loading.then(() => { if (form.contains(document.activeElement)) show(); });
    };
    input.addEventListener("focus", load);
    input.addEventListener("input", load);
    form.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") { list.hidden = true; input.blur(); }
      if (ev.key !== "ArrowDown" && ev.key !== "ArrowUp") return;
      const links = [...list.querySelectorAll("a")];
      if (list.hidden || !links.length) return;
      ev.preventDefault();
      const to = links.indexOf(document.activeElement) + (ev.key === "ArrowDown" ? 1 : -1);
      (to < 0 ? input : links[Math.min(to, links.length - 1)]).focus({ preventScroll: to < 0 });
    });
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const first = !list.hidden && input.value.trim() && list.querySelector("a");
      if (first) first.click();
    });
    document.addEventListener("pointerdown", (ev) => { if (!form.contains(ev.target)) list.hidden = true; });
    form.addEventListener("focusout", (ev) => { if (ev.relatedTarget && !form.contains(ev.relatedTarget)) list.hidden = true; });
  }
}

/** 아파트 쪽의 담기·공유·티맵 단추, 최근 본 아파트, 쪽 안 차례. */
function initApt() {
  const box = document.querySelector(".acts");
  if (!box) return;
  const { seq, name, where } = box.dataset;
  visited([seq, name, where]);
  const heart = box.querySelector(".heart");
  heart.addEventListener("click", () => {
    if (toggle(seq)) toast("담았어요.", [encodeURI("/아파트-비교/"), "나란히 비교하기"]);
  });
  const tmap = box.querySelector(".tmap");
  tmap.hidden = !/Android|iPhone|iPad/i.test(navigator.userAgent);  // 티맵은 앱에서만 열린다
  heart.hidden = false;
  const links = [...document.querySelectorAll(".jump a")];
  const spots = links.map((a) => document.getElementById(a.hash.slice(1)));
  const mark = () => {
    let at = 0;
    spots.forEach((n, i) => { if (n && n.getBoundingClientRect().top < 180) at = i; });
    links.forEach((a, i) => a.classList.toggle("on", i === at));
  };
  document.addEventListener("scroll", mark, { passive: true });
  mark();
}

// ── 계산기 ──────────────────────────────────────────────────────────────────

const KEEP = "jip.calc";
function saved() {
  try { return JSON.parse(localStorage.getItem(KEEP)) || {}; } catch { return {}; }
}
function keep(v) {
  try { localStorage.setItem(KEEP, JSON.stringify(v)); } catch { /* 저장을 막아 둔 브라우저. 그냥 넘어간다 */ }
}

let made = 0;
const nextId = () => `f${(made += 1)}`;
const caption = (id, icon, label, unit, ...more) =>
  h("label", { for: id }, icon && emo(icon), label, unit && h("span", { class: "sr", text: `(${unit})` }), ...more);

/** 만원으로 적는 돈 칸. get() 은 원 또는 null. */
function moneyField(icon, label, onChange) {
  const id = nextId();
  const input = h("input", { id, type: "text", inputmode: "numeric", autocomplete: "off" });
  const out = h("output", { for: id });
  const read = () => {
    const digits = input.value.replace(/[^\d]/g, "");
    return digits ? Number(digits) * 1e4 : null;
  };
  const hint = () => { const v = read(); out.textContent = v === null ? "" : won(v); };
  input.addEventListener("input", () => { hint(); onChange(); });
  input.addEventListener("change", () => { const v = read(); input.value = v === null ? "" : num(v / 1e4); });
  return {
    node: h("div", { class: "field" }, caption(id, icon, label, "만원"), h("div", { class: "in" }, input, h("i", { text: "만원" })), out),
    get: read,
    set(v) { input.value = v === null || v === undefined ? "" : num(Math.round(v / 1e4)); hint(); },
  };
}

/** %로 적는 칸. get() 은 소수(4% = 0.04) 또는 null. */
function rateField(icon, label, onChange) {
  const id = nextId();
  const input = h("input", { id, type: "number", step: "0.05", min: "0", max: "30", inputmode: "decimal" });
  input.addEventListener("input", onChange);
  return {
    node: h("div", { class: "field" }, caption(id, icon, label, "%"), h("div", { class: "in" }, input, h("i", { text: "%" }))),
    get() { const v = parseFloat(input.value); return Number.isFinite(v) ? v / 100 : null; },
    set(v) { input.value = (v * 100).toFixed(2); },
  };
}

function slider(icon, label, min, max, step, show, onChange) {
  const id = nextId();
  const val = h("span", { class: "val", "aria-hidden": "true" });
  const input = h("input", { id, type: "range", min, max, step });
  const say = () => { const t = show(Number(input.value)); val.textContent = t; input.setAttribute("aria-valuetext", t); };
  input.addEventListener("input", () => { say(); onChange(); });
  return {
    node: h("div", { class: "field" }, caption(id, icon, label, null, val), input),
    get: () => Number(input.value),
    set(v) { input.value = v; say(); },
  };
}

// ── 정책 대출(청년 버팀목처럼 나라에서 싸게 빌려주는 대출). 값은 params.js 의 loans ──
const loansNow = () => (P.loans && P.loans.items) || [];
const mid = (r) => Math.round(((r[0] + r[1]) / 2) * 1e4) / 1e4;
const range = (r) => `연 ${+(r[0] * 100).toFixed(2)}~${+(r[1] * 100).toFixed(2)}%`;

function loanPick(kind, label, onChange) {
  const id = nextId();
  const sel = h("select", { id });
  const fillUp = () => {
    const old = sel.value;
    sel.replaceChildren(h("option", { value: "", text: "일반 은행 대출" }),
      ...loansNow().filter((l) => l.kind === kind).map((l) => h("option", { value: l.id, text: `${l.name} (${range(l.rate)})` })));
    sel.value = old;
  };
  fillUp();
  sel.addEventListener("change", onChange);
  return {
    node: h("div", { class: "field" }, caption(id, "🏦", label), sel),
    get: () => loansNow().find((l) => l.id === sel.value) || null,
    fillUp,
    set(v) { sel.value = v || ""; },
  };
}

/** 이 집에 이 대출 상품을 쓸 수 있는지 보고 계산에 쓸 이자율을 돌려준다. 못 쓰거나 한도를 넘으면 까닭을 notes 에 적는다. */
function fit(loan, price, area, equity, rate, bank, notes) {
  if (!loan || !price) return rate;
  const word = loan.kind === "jeonse" ? "보증금" : "집값";
  notes.push(`${loan.name}: ${loan.who}, ${loan.income}. ${range(loan.rate)}(소득에 따라 달라 가운데 값을 넣었어요), 한도 ${short(loan.cap)}.`);
  if (price > loan.maxPrice || area > loan.maxArea) {
    notes.push(`!${loan.name}은 ${word} ${short(loan.maxPrice)} 이하, 전용 ${loan.maxArea}㎡ 이하인 집만 돼요. 이 집은 일반 은행 금리(${pct(bank, 2)})로 계산했어요.`);
    return bank;
  }
  const need = Math.max(0, price - equity);
  if (need > loan.cap) {
    notes.push(`!${loan.name} 한도는 ${short(loan.cap)}이에요. 넘는 ${short(need - loan.cap)}은 일반 은행 금리(${pct(bank, 2)})로 계산했어요.`);
    return (loan.cap * rate + (need - loan.cap) * bank) / need;
  }
  return rate;
}

/** 보유 현금 · 대출금 · 이자율 · 한 달에 나가는 돈을 방식별로 한 표에. */
function loanTable(sc, input) {
  const { rate } = sc.inputs;
  const rows = ["buy", "jeonse", "wolse"].filter((k) => sc.costs[k]).map((k) => {
    const loan = sc.costs[k].loan || 0;
    const r = k === "buy" ? rate.mortgage : rate.jeonse;
    const interest = (loan * r) / 12;
    const monthly = interest + (k === "wolse" ? input.wolseMonthly || 0 : 0);
    return h("tr", {}, h("th", { scope: "row" }, emo(EMO[k]), NAME[k]),
      h("td", { text: loan ? `${short(loan)}원` : "없음" }), h("td", { text: loan ? pct(r, 2) : "–" }),
      h("td", {}, h("b", { text: `${short(monthly)}원` })));
  });
  return [h("div", { class: "group loanbox" }, h("b", {}, emo("💳"), `보유 현금 ${won(input.equity)}으로 빌리면`),
    h("div", { class: "scroll" }, h("table", { class: "num" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col", text: "방식" }), h("th", { scope: "col", text: "대출금" }), h("th", { scope: "col", text: "이자율" }), h("th", { scope: "col", text: "한 달" }))),
      h("tbody", {}, rows))))];
}

/** 전세가 있으면 전세보증금만큼, 없으면 매매가의 절반쯤(pages.py 의 equity_for 와 같다). */
function defaultEquity(sale, jeonse, wolseDeposit) {
  if (jeonse) return jeonse;
  if (sale) return Math.round(sale / 2 / 1e7) * 1e7;
  return wolseDeposit || 0;
}

function initCalc() {
  const root = document.getElementById("calc");
  if (!root) return;
  const home = Boolean(root.dataset.home);
  const data = JSON.parse(root.dataset.apt || root.dataset.home || "null");
  const mine = saved();
  usePlace(data && data.rest);
  let type = data && (data.types.find((t) => t[0] === data.main) || data.types[0]);
  // 쪽에 미리 적혀 있는 결과 자리를 그대로 쓴다(기본 조건의 결과가 들어 있다). 조건을 바꾸면 여기를 다시 그린다.
  const result = root.querySelector(".result") || root.appendChild(h("div", { class: "result" }));
  const controls = root.querySelector(".controls") || h("div", { class: "controls" });
  if (!controls.parentNode) root.prepend(controls);
  let stale = false;  // 조건을 바꾸고 아직 계산하지 않았다
  let guest = false;  // 받은 주소로 열었을 때는 손님이 고치기 전까지 저장해 둔 내 조건을 덮어쓰지 않는다
  const hint = h("p", { class: "hint", role: "status" });
  const setStale = (on) => {
    stale = on;
    result.classList.toggle("stale", on);
    hint.textContent = on ? "조건이 바뀌었어요. 계산하기를 누르면 결과가 새로 나와요." : "";
  };
  const update = () => { guest = false; setStale(true); };
  const go = h("button", { type: "submit", class: "btn go calc-go" }, emo("🧮"), "계산하기");
  const calc = () => { render(); result.scrollIntoView({ block: "start" }); };

  const f = {
    price: moneyField("🏠", "매매가", update),
    jeonse: moneyField("🔑", "전세보증금", update),
    wolseDeposit: moneyField("📅", "월세 보증금", update),
    wolseMonthly: moneyField("📅", "월세", update),
    equity: moneyField("💰", "보유 현금", () => { mine.equity = f.equity.get(); update(); }),
    years: slider("🗓️", "사는 기간", 1, 20, 1, (v) => `${v}년`, update),
    growth: slider("📈", "집값 변동", -5, 10, 0.5, (v) => (v === 0 ? "그대로" : `해마다 ${tidy(v / 100)}`), update),
    mortgage: rateField("📊", "매매대출 이자율", update),
    lease: rateField("📊", "전세대출 이자율", update),
    jl: loanPick("jeonse", "전세대출 상품", () => { const l = f.jl.get(); f.lease.set(l ? mid(l.rate) : P.rates.jeonse); mine.jl = l && l.id; update(); }),
    bl: loanPick("buy", "매매대출 상품", () => { const l = f.bl.get(); f.mortgage.set(l ? mid(l.rate) : P.rates.mortgage); mine.bl = l && l.id; update(); }),
    deposit: rateField(null, "예금(세금 뗀 뒤)", update),
  };
  // 첫 화면에서는 집이 있는 곳을 고른다(아파트 쪽은 이미 정해져 있다).
  const spotId = nextId();
  const spot = h("select", { id: spotId }, h("option", { value: "", text: "서울·경기·인천" }), h("option", { value: "1", text: "그 밖의 지역" }));
  const move = (rest) => {
    spot.value = rest ? "1" : "";
    usePlace(rest);
    for (const [pick, rate] of [[f.jl, f.lease], [f.bl, f.mortgage]]) { pick.fillUp(); const l = pick.get(); if (l) rate.set(mid(l.rate)); }
  };
  spot.addEventListener("change", () => { move(spot.value === "1"); update(); });
  const creditId = nextId();
  const credit = h("select", { id: creditId }, h("option", { value: "0", text: "받지 않음" }),
    ...P.taxCredit.rates.map(([pay, rate]) => h("option", { value: String(rate), text: `${pct(rate, 0)} (총급여 ${money(pay)}원 이하)` })));
  credit.addEventListener("change", update);

  // 시세를 낸 기간과 거래 수(값 아래에 적는다). 손님이 값을 고치면 지운다.
  const when = { price: h("p", { class: "when" }), jeonse: h("p", { class: "when" }), wolse: h("p", { class: "when" }) };
  const WHEN = ["price", "jeonse", "wolse"];
  for (const [k, field] of [["price", f.price], ["jeonse", f.jeonse], ["wolse", f.wolseDeposit], ["wolse", f.wolseMonthly]]) {
    field.node.addEventListener("input", () => { when[k].textContent = "직접 넣은 값"; });
  }

  function fill(t) {
    type = t;
    f.price.set(t[2]);
    f.jeonse.set(t[3]);
    f.wolseDeposit.set(t[5] === null ? null : t[4] || 0);
    f.wolseMonthly.set(t[5]);
    f.equity.set(mine.equity ?? defaultEquity(t[2], t[3], t[4]));
    WHEN.forEach((k, i) => {
      const w = t[6] && t[6][i];
      when[k].textContent = w ? `최근 ${w[0]}개월 ${num(w[1])}건 · 마지막 계약 ${w[2]}` : "최근 거래가 없어 비워 뒀어요";
    });
  }

  let seg = null;
  if (data && data.types.length > 1) {
    seg = h("div", { class: "seg", role: "group", "aria-label": "면적 고르기" }, data.types.map((t) =>
      h("button", { type: "button", "aria-pressed": String(t === type), text: `전용 ${t[0]}㎡`, onclick: (ev) => {
        for (const b of seg.children) b.setAttribute("aria-pressed", String(b === ev.currentTarget));
        fill(t);
        render();
        const near = document.getElementById(`near-${t[0]}`);  // 아래 "같은 평수 주변 아파트"도 그 면적으로
        if (near) near.checked = true;
      } })));
  }
  const reset = h("button", { type: "button", class: "plain", text: "처음 값으로", onclick: () => {
    const { step } = mine;
    for (const k of Object.keys(mine)) delete mine[k];
    if (step) mine.step = step;
    start();
    render();
  } });

  function start() {
    f.years.set(mine.years ?? P.defaults.years);
    f.growth.set((mine.growth ?? P.defaults.growth) * 100);
    f.mortgage.set(mine.mortgage ?? P.rates.mortgage);
    f.lease.set(mine.lease ?? P.rates.jeonse);
    f.deposit.set(mine.deposit ?? P.rates.depositNet);
    f.jl.set(mine.jl);
    f.bl.set(mine.bl);
    credit.value = String(mine.credit ?? 0);
    if (type) fill(type);
  }

  const creditBox = h("div", { class: "field" }, caption(creditId, "🧾", "월세 세액공제"), credit);
  const spotBox = home && BASE.rest && h("div", { class: "field spot" }, caption(spotId, "📍", "집이 있는 곳"), spot);
  const fields = (...kids) => h("div", { class: "fields" }, kids);
  const zone = (cls, icon, title, sub, ...kids) => h("div", { class: `zone ${cls}`, role: "group", "aria-label": title },
    h("p", { class: "zt" }, ico(icon, cls), h("span", {}, h("b", { text: title }), h("small", { text: sub }))), kids.flat());
  const form = h("form", { novalidate: true, onsubmit: (ev) => {
    ev.preventDefault();
    if (mine.step && at < steps.length - 1) walk(at + 1); else calc();
  } });

  // 하나씩 입력하기: 물음 하나에 칸 하나. 칸은 한 번에 입력하기와 같은 것을 옮겨 쓴다(값이 그대로 이어진다).
  const skip = "비워 두고 넘어가면 이 방식은 빼고 계산해요.";
  const steps = [
    seg && ["me", "📐", "어떤 면적을 보고 있나요?", "고르면 최근 실거래 시세가 저절로 채워져요.", () => [seg]],
    spotBox && ["me", "📍", "집이 어디에 있나요?", "지역에 따라 대출 기준이 달라요.", () => [spotBox]],
    ["s1", "🏠", "산다면 얼마인가요?", skip, () => [f.price.node, when.price]],
    ["s2", "🔑", "전세로 살면 보증금이 얼마인가요?", skip, () => [f.jeonse.node, when.jeonse]],
    ["s3", "📅", "월세로 살면 얼마인가요?", skip, () => [fields(f.wolseDeposit.node, f.wolseMonthly.node), when.wolse]],
    ["me", "💰", "지금 가진 돈은 얼마인가요?", "모자라는 돈은 대출로 계산해요.", () => [f.equity.node]],
    ["me", "🗓️", "몇 년쯤 살 생각인가요?", "오래 살수록 살 때 낸 세금과 중개보수가 나뉘어요.", () => [f.years.node]],
    ["s1", "📈", "집값은 어떻게 될까요?", "잘 모르겠으면 그대로 두세요.", () => [f.growth.node]],
    ["s1", "🏦", "살 때 어떤 대출을 받나요?", "받을 수 있는 금리를 알면 바꿔 주세요.", () => [f.bl.node, f.mortgage.node]],
    ["s2", "🏦", "전세·보증금은 어떤 대출로 빌리나요?", "청년·신혼부부는 나라 대출 금리가 더 낮아요.", () => [f.jl.node, f.lease.node]],
  ].filter(Boolean);
  let at = 0;
  const modes = [["", "한 번에 입력하기"], ["1", "하나씩 입력하기"]].map(([v, text]) => h("button", { type: "button", text, onclick: () => {
    if (v) mine.step = 1; else delete mine.step;
    at = 0;
    keep(mine);
    draw();
  } }));
  const filled = data && h("p", { class: "checked" }, emo("📅"), h("span", {}, h("b", { text: `${data.day}에 확인한 시세` }),
    home ? `${data.name} 실거래 중앙값으로 채워 뒀어요. 내가 보는 집의 값으로 바꿔 보세요.` : "최근 실거래 중앙값으로 채워 뒀어요. 값은 바꿀 수 있어요."));

  function walk(to) {
    at = Math.max(0, to);
    draw();
    controls.scrollIntoView({ block: "start" });
    form.querySelector(".zone input, .zone select, .zone button")?.focus({ preventScroll: true });
  }
  function draw() {
    modes.forEach((b, i) => b.setAttribute("aria-pressed", String(Boolean(mine.step) === (i === 1))));
    if (mine.step) {
      const [cls, icon, q, sub, nodes] = steps[at];
      const last = at === steps.length - 1;
      form.replaceChildren(h("div", { class: "walk" },
        h("p", { class: "steps" }, h("span", { text: `${at + 1} / ${steps.length}` }), h("i", {}, h("i", { style: `width:${((at + 1) / steps.length) * 100}%` }))),
        zone(cls, icon, q, sub, nodes()),
        h("div", { class: "gorow" }, at > 0 && h("button", { type: "button", class: "btn", text: "이전", onclick: () => walk(at - 1) }),
          last ? go : h("button", { type: "submit", class: "btn go", text: "다음" })),
        !last && h("button", { type: "button", class: "plain", text: "나머지는 채워진 값으로 바로 계산", onclick: calc }), hint));
      return;
    }
    form.replaceChildren(...[seg,
      zone("me", "🙋", "내 조건", "가진 돈과 살 기간", h("div", { class: "fields wide" }, spotBox, f.equity.node, f.years.node, f.deposit.node)),
      h("div", { class: "zones" },
        zone("s1", "🏠", "매매", "집을 살 때", f.price.node, when.price, f.bl.node, f.mortgage.node, f.growth.node),
        zone("s2", "🔑", "전세", "보증금을 맡기고 살 때", f.jeonse.node, when.jeonse, f.jl.node, f.lease.node),
        zone("s3", "📅", "월세", "다달이 내고 살 때", f.wolseDeposit.node, f.wolseMonthly.node, when.wolse, creditBox)),
      h("div", { class: "gorow" }, go, reset), hint,
      h("p", { class: "dim", text: `기본 금리는 ${P.rates.source}, ${P.rates.month} 기준이에요. 월세 보증금을 빌릴 때도 전세대출 이자율로 계산해요.` })].filter(Boolean));
  }
  controls.replaceChildren(...[filled, h("div", { class: "seg mode", role: "group", "aria-label": "입력 방법" }, modes), form].filter(Boolean));
  draw();
  start();
  // 공유한 주소(#v=매매.전세.월세보증금.월세.내돈.기간.변동.매매금리.전세금리). 돈은 만원, 비율은 %. 빈칸은 비워 둔다.
  if (location.hash.startsWith("#v=")) {
    const v = decodeURIComponent(location.hash.slice(3)).split("_").map((x) => (x === "" || !Number.isFinite(+x) ? null : +x));
    if (v.length === 9 || v.length === 10) {
      if (home) move(v[9] === 1);
      guest = true;
      const won4 = (x) => (x === null ? null : x * 1e4);
      f.price.set(won4(v[0])); f.jeonse.set(won4(v[1])); f.wolseDeposit.set(won4(v[2])); f.wolseMonthly.set(won4(v[3])); f.equity.set(won4(v[4]));
      if (v[5]) f.years.set(v[5]);
      f.growth.set(v[6] || 0);
      if (v[7] !== null) f.mortgage.set(v[7] / 100);
      if (v[8] !== null) f.lease.set(v[8] / 100);
      f.jl.set(""); f.bl.set("");
      requestAnimationFrame(() => root.scrollIntoView());
    }
  }
  render();

  function render() {
    setStale(false);
    const years = f.years.get();
    const input = {
      price: f.price.get(), area: type ? type[1] : 84, jeonse: f.jeonse.get(),
      wolseDeposit: f.wolseDeposit.get(), wolseMonthly: f.wolseMonthly.get(), equity: f.equity.get() || 0,
      years, growth: f.growth.get() / 100,
      mortgageRate: f.mortgage.get() ?? P.rates.mortgage, jeonseRate: f.lease.get() ?? P.rates.jeonse,
      depositRate: f.deposit.get() ?? P.rates.depositNet, taxCreditRate: Number(credit.value),
    };
    Object.assign(mine, { years, growth: input.growth, mortgage: input.mortgageRate, lease: input.jeonseRate, deposit: input.depositRate, credit: input.taxCreditRate });
    if (!guest) keep(mine);
    const typed = { mortgage: input.mortgageRate, lease: input.jeonseRate };
    const notes = [];
    input.jeonseRate = fit(f.jl.get(), input.jeonse ?? input.wolseDeposit, input.area, input.equity, typed.lease, P.rates.jeonse, notes);
    input.mortgageRate = fit(f.bl.get(), input.price, input.area, input.equity, typed.mortgage, P.rates.mortgage, notes);
    const sc = scenario(P, input);
    const out = view(sc, input, result.clientWidth || 640);
    if (sc.ranking.length) out.splice(2, 0, ...loanTable(sc, input), ...notes.map((t) => (t[0] === "!" ? h("p", { class: "note" }, emo("⚠️"), h("span", { text: t.slice(1) })) : h("p", { class: "dim", text: t }))));
    if (sc.ranking.length) {
      const m4 = (v) => (v === null || v === undefined ? "" : Math.round(v / 1e4));
      const link = [m4(input.price), m4(input.jeonse), m4(input.wolseDeposit), m4(input.wolseMonthly), m4(input.equity), years, +(input.growth * 100).toFixed(1),
        +(typed.mortgage * 100).toFixed(2), +(typed.lease * 100).toFixed(2), ...(home && P !== BASE ? [1] : [])].join("_");
      out.push(h("p", { class: "more" }, h("button", { type: "button", class: "btn", text: "이 계산 결과 공유하기",
        onclick: () => share("매매·전세·월세 비교 결과 | 내집셈", `${location.origin}${location.pathname}#v=${link}`) })));
    }
    result.replaceChildren(...out);
    Object.assign(mine, typed);
  }

  // 화면 너비가 바뀌면(휴대전화를 돌리면) 그림을 그 너비로 다시 그린다.
  let seen = result.clientWidth;
  window.addEventListener("resize", () => {
    if (!stale && Math.abs(result.clientWidth - seen) > 24) { seen = result.clientWidth; render(); }
  });
}

const monthlyText = (total, years) => {
  const m = total / (years * 12);
  return m >= 0 ? `한 달 ${won(m)}꼴` : `한 달 ${won(-m)}씩 버는 셈`;
};

/**
 * 계산 결과를 화면 조각으로: 결론 한 줄 → 방식별 순위 → 알아 둘 숫자 → 그림 → 항목별 표.
 * 앞의 셋은 pages.py 의 result_html() 과 같은 모양이다(쪽에 미리 적혀 있던 것을 같은 모양으로 바꿔 그린다).
 * width 는 결과를 그릴 자리의 너비(px).
 */
function view(sc, input, width) {
  const { years, growth, rate } = sc.inputs;
  const { costs, ranking: order, best } = sc;
  if (!order.length) return [h("p", { class: "empty", text: "매매가나 전세보증금, 월세를 넣으면 계산해 드려요." })];
  const out = [];

  if (order.length > 1) {
    const gaps = order.slice(1).map((k) => `${NAME[k]}보다 ${won(costs[k].total - costs[best].total)}`).join(", ");
    out.push(h("div", { class: "verdict" }, ico("🏆"), h("div", {},
      h("strong", {}, `${years}년 산다면 `, h("mark", { class: CLS[best], text: NAME[best] }), "가 가장 덜 들어요"),
      h("p", { text: `${gaps} 덜 들어요.` }))));
  } else {
    const c = costs[best].total;
    out.push(h("div", { class: "verdict" }, ico(EMO[best]), h("div", {},
      h("strong", { text: `${NAME[best]}로 ${years}년 살면 ${c < 0 ? `${won(-c)} 이익이에요` : `${won(c)} 들어요`}` }),
      h("p", { text: `${monthlyText(c, years)}이에요.` }))));
  }

  const top = Math.max(1, ...order.map((k) => costs[k].total));
  out.push(h("ol", { class: "ranks" }, order.map((k, i) => {
    const c = costs[k];
    const loan = (c.loan ? `대출 ${won(c.loan)}` : "대출 없이") + (k === "buy" && sc.short > 0 ? " · 한도 넘음" : "");
    const first = i === 0 && order.length > 1;
    return h("li", { class: first && "best" }, first && h("span", { class: "badge", text: "가장 덜 들어요" }), ico(EMO[k], CLS[k]),
      h("b", { text: NAME[k] }), h("strong", { text: c.total < 0 ? `${won(-c.total)} 이익` : won(c.total) }),
      h("i", { class: `bar ${CLS[k]}`, style: `width:${((Math.max(0, c.total) / top) * 100).toFixed(1)}%` }),
      h("p", {}, h("span", { text: loan }), h("span", { text: monthlyText(c.total, years) })));
  })));

  const facts = [];  // [이모지, 이름, 값, 풀이]
  for (const k of ["jeonse", "wolse"]) {
    const g = sc.breakEven[k];
    if (g === null || g === undefined) continue;
    if (g > 0.0005) facts.push(["📈", `매매가 ${NAME[k]}보다 덜 들려면`, `해마다 +${pct(g)}`, `집값이 이보다 더 올라야 해요(${years}년 동안 +${pct((1 + g) ** years - 1)}).`]);
    else if (g < -0.0005) facts.push(["📉", `매매가 ${NAME[k]}보다 덜 드는 집값`, `해마다 −${pct(-g)}까지`, "이만큼 떨어져도 매매가 덜 들어요."]);
    else facts.push(["⚖️", `매매와 ${NAME[k]}`, "비용이 거의 같아요", "집값이 그대로일 때예요."]);
  }
  const th = sc.threshold.jeonse;
  if (th !== null && th !== undefined && th > 0.001 && th < 0.2) {
    const when = growth === 0 ? "집값이 그대로여도" : "집값이 가정대로 움직일 때";
    facts.push(["🎯", "대출 금리가 이보다 낮으면", pct(th), `${when} 매매가 전세보다 덜 들어요.`]);
  }
  if (costs.jeonse && costs.wolse && input.jeonse > (input.wolseDeposit || 0)) {
    const conv = conversionRate(input.jeonse, input.wolseDeposit || 0, input.wolseMonthly);
    if (conv) facts.push(["🔄", "전월세전환율", pct(conv), `전세대출 금리(${pct(rate.jeonse, 2)})보다 ${conv > rate.jeonse ? "높아 전세가" : "낮아 월세가"} 유리한 편이에요.`]);
  }
  if (sc.short > 0) facts.push(["🏦", `대출 한도(${P.mortgage.basis})`, won(sc.limit), `내 돈이 ${won(sc.short)} 더 있어야 살 수 있어요.`]);
  if (costs.buy && costs.buy.loan > 0) {
    facts.push(["🗓️", "30년 동안 나눠 갚으면", `한 달 ${won(monthlyPayment(costs.buy.loan, rate.mortgage))}`, "매매 대출의 원금과 이자예요."]);
    facts.push(["🌡️", "대출 금리가 1%p 오르면", `+${won(costs.buy.loan * 0.01 * years)}`, `${years}년 동안 매매 비용이 이만큼 늘어요.`]);
  }
  if (costs.buy && years < 2) facts.push(["⏱️", "2년 안에 팔면", "양도소득세 주의", "이 계산에는 넣지 않았어요."]);
  if (facts.length) {
    out.push(h("dl", { class: "tiles facts" }, facts.map(([icon, k, v, sub]) =>
      h("div", {}, h("dt", {}, emo(icon), k), h("dd", { text: v }), h("dd", { class: "sub", text: sub })))));
  }

  if (sc.buy && (costs.jeonse || costs.wolse)) out.push(...growthChart(sc, width));

  const keys = [...new Set(order.flatMap((k) => Object.keys(costs[k].items)))];
  const cols = ["buy", "jeonse", "wolse"].filter((k) => costs[k]);
  out.push(h("details", { class: "more" }, h("summary", { text: "항목별로 보기" }),
    h("div", { class: "scroll" }, h("table", { class: "num" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col", text: "항목" }), cols.map((k) => h("th", { scope: "col", text: NAME[k] })))),
      h("tbody", {},
        keys.map((key) => h("tr", {}, h("th", { scope: "row", text: ITEM[key] || key }),
          cols.map((k) => { const v = costs[k].items[key]; return h("td", { text: v === undefined ? "–" : won(v) }); }))),
        h("tr", {}, h("th", { scope: "row", text: "합계" }), cols.map((k) => h("td", {}, h("b", { text: won(costs[k].total) })))))))));
  const used = [costs.buy && `주택담보대출 ${pct(rate.mortgage, 2)}`, `전세·보증금 대출 ${pct(rate.jeonse, 2)}`, `예금 ${pct(rate.deposit, 2)}`].filter(Boolean);
  out.push(h("p", { class: "dim" }, `${used.join(", ")}로 계산했어요. 양도소득세와 이사비는 넣지 않았어요. `,
    h("a", { href: encodeURI("/계산-방법/"), text: "계산 방법 보기" })));
  return out;
}

/** 집값이 해마다 얼마나 오르내리느냐에 따라 매매 비용이 어떻게 달라지는지. 전세·월세는 집값과 상관없어 가로선이다. */
function growthChart(sc, width) {
  const { years } = sc.inputs;
  const xs = [];
  for (let i = -10; i <= 20; i += 1) xs.push(i / 200);  // -5% ~ +10%, 0.5%p 간격
  const lines = [["buy", xs.map((g) => buyCost(sc.common, { ...sc.buy, annualGrowthRate: g }).total)]];
  for (const k of ["jeonse", "wolse"]) if (sc.costs[k]) lines.push([k, xs.map(() => sc.costs[k].total)]);

  // 좁은 화면에서는 화면 너비 그대로 그린다(넓게 그려 줄이면 글자가 깨알이 된다).
  const narrow = width < 520;
  const geo = narrow ? { W: Math.max(280, Math.round(width)), H: 230, L: 46, R: 36, T: 14, B: 28 } : { W: 640, H: 260, L: 54, R: 44, T: 14, B: 30 };
  const all = lines.flatMap(([, v]) => v);
  const tk = ticks(Math.min(...all), Math.max(...all));
  const lo = tk[0];
  const hi = tk[tk.length - 1];
  const x = (i) => geo.L + (i * (geo.W - geo.L - geo.R)) / (xs.length - 1);
  const xg = (g) => geo.L + ((g - xs[0]) / (xs[xs.length - 1] - xs[0])) * (geo.W - geo.L - geo.R);
  const y = (v) => geo.T + ((hi - v) / (hi - lo)) * (geo.H - geo.T - geo.B);

  const svg = s("svg", { class: narrow ? "fit" : null, viewBox: `0 0 ${geo.W} ${geo.H}`, role: "img", "aria-label": "집값 변동에 따른 매매·전세·월세 비용" });
  for (const v of tk) {
    svg.append(s("line", { class: v === 0 ? "axis" : "grid", x1: geo.L, x2: geo.W - geo.R, y1: y(v), y2: y(v) }),
      s("text", { class: "tick", x: geo.L - 6, y: y(v) + 4, "text-anchor": "end", text: short(v) }));
  }
  xs.forEach((g, i) => {
    if (Math.round(g * 1000) % (narrow ? 50 : 25) === 0) svg.append(s("text", { class: "tick", x: x(i), y: geo.H - 10, "text-anchor": "middle", text: tidy(g) }));
  });
  // 지금 넣은 집값 변동
  const now = Math.min(xs[xs.length - 1], Math.max(xs[0], sc.inputs.growth));
  const flip = now > 0.06;  // 오른쪽 끝에 가까우면 글자를 선 왼쪽에 적는다
  svg.append(s("line", { class: "ref", x1: xg(now), x2: xg(now), y1: geo.T, y2: geo.H - geo.B }),
    s("text", { class: "tick", x: xg(now) + (flip ? -5 : 5), y: geo.T + 9, "text-anchor": flip ? "end" : "start", text: `지금 가정 ${tidy(sc.inputs.growth)}` }));
  for (const [k, vals] of lines) {
    svg.append(s("polyline", { class: `line ${CLS[k]}`, points: vals.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ") }));
  }
  // 매매 선이 전세·월세 선과 만나는 자리가 손익분기 상승률이다
  for (const k of ["jeonse", "wolse"]) {
    const g = sc.breakEven[k];
    if (g !== null && g !== undefined && g >= xs[0] && g <= xs[xs.length - 1]) {
      svg.append(s("circle", { class: `dot ${CLS[k]}`, cx: xg(g), cy: y(sc.costs[k].total), r: 4 }));
    }
  }
  // 선 끝에 이름을 적는다(색만으로 가리지 않게). 서로 붙으면 아래로 벌린다.
  const ends = lines.map(([k, vals]) => ({ k, at: y(vals[vals.length - 1]) })).sort((a, b) => a.at - b.at);
  for (let i = 1; i < ends.length; i += 1) ends[i].at = Math.max(ends[i].at, ends[i - 1].at + 13);
  for (const end of ends) svg.append(s("text", { class: "end", x: geo.W - geo.R + 6, y: end.at + 4, text: NAME[end.k] }));
  const legend = h("p", { class: "legend" }, lines.map(([k]) => h("span", {}, h("i", { class: `key ${CLS[k]}` }), NAME[k])),
    h("span", { text: "· 점은 매매와 비용이 같아지는 자리" }));
  const rows = xs.map((g, i) => [g, i]).filter(([g]) => Math.round(g * 1000) % 20 === 0);
  const figure = h("figure", { class: "chart" }, legend, svg,
    h("figcaption", { text: `가로는 집값이 해마다 오르내리는 폭, 세로는 ${years}년 동안 드는 돈이에요.` }),
    h("details", {}, h("summary", { text: "표로 보기" }), h("div", { class: "scroll" }, h("table", { class: "num" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col", text: "집값 변동(해마다)" }), lines.map(([k]) => h("th", { scope: "col", text: NAME[k] })))),
      h("tbody", {}, rows.map(([g, i]) => h("tr", {}, h("th", { scope: "row", text: tidy(g) }), lines.map(([, vals]) => h("td", { text: won(vals[i]) })))))))));
  crosshair(figure, svg, geo, xs.length, (i) => [`집값 ${tidy(xs[i])}`, lines.map(([k, vals]) => [CLS[k], won(vals[i]), NAME[k]])],
    xs.findIndex((g) => g >= now));
  return [h("h3", {}, emo("📉"), "집값이 달라지면 매매 비용은"), figure];
}

// ── 전월세전환율 계산기 ─────────────────────────────────────────────────────

function initConv() {
  const root = document.getElementById("conv");
  if (!root) return;
  const cap = P.rates.base + P.conversionCap.add;
  const big1 = h("strong");
  const say1 = h("p");
  const big2 = h("strong");
  const say2 = h("p");
  const a = { jeonse: moneyField("🔑", "전세보증금", go), deposit: moneyField("📅", "월세 보증금", go), monthly: moneyField("📅", "월세", go) };
  const b = { jeonse: moneyField("🔑", "지금 전세보증금", go), deposit: moneyField("📅", "바꾼 뒤 보증금", go), rate: rateField("🔄", "적용할 전환율", go) };
  function go() {
    const [j, d, m] = [a.jeonse.get(), a.deposit.get() || 0, a.monthly.get()];
    const rate = j && m ? conversionRate(j, d, m) : null;
    big1.textContent = rate === null ? "–" : `전환율 ${pct(rate, 2)}`;
    say1.textContent = rate === null ? "전세보증금과 월세를 넣어 주세요(월세 보증금은 전세보증금보다 작아야 해요)."
      : `전세대출 금리(${pct(P.rates.jeonse, 2)})보다 ${rate > P.rates.jeonse ? "높아요. 대출을 받아 전세로 사는 쪽이 덜 들어요." : "낮아요. 월세 쪽이 덜 들어요."}`;
    const [j2, d2, r2] = [b.jeonse.get(), b.deposit.get() || 0, b.rate.get()];
    const ok = j2 && r2 !== null && j2 > d2;
    big2.textContent = ok ? `월세 ${won(((j2 - d2) * r2) / 12)}` : "–";
    say2.textContent = ok ? `보증금 ${won(j2 - d2)}을 월세로 바꾼 값이에요. 전환율 칸에는 법이 정한 상한(${pct(cap, 2)})을 넣어 뒀어요.` : "지금 전세보증금과 바꾼 뒤 보증금을 넣어 주세요.";
  }
  root.append(
    h("section", { class: "card" }, h("h2", {}, emo("🧮"), "전환율 구하기"),
      h("div", { class: "fields" }, a.jeonse.node, a.deposit.node, a.monthly.node), h("div", { class: "out", "aria-live": "polite" }, big1, say1)),
    h("section", { class: "card" }, h("h2", {}, emo("🔁"), "전세를 월세로 바꾸면"),
      h("div", { class: "fields" }, b.jeonse.node, b.deposit.node, b.rate.node), h("div", { class: "out", "aria-live": "polite" }, big2, say2)));
  a.jeonse.set(5e8); a.deposit.set(1e8); a.monthly.set(15e5);
  b.jeonse.set(5e8); b.deposit.set(1e8); b.rate.set(cap);
  go();
}

for (const b of document.querySelectorAll(".act.share")) {
  b.hidden = false;
  b.addEventListener("click", () => share(document.title, location.origin + location.pathname));
}
paint();
initFind();
initApt();
initCalc();
initConv();
initCharts();
