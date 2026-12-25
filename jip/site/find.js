// @ts-nocheck
// 내 조건으로 집 찾기(/조건-검색/). 내 돈·한 달에 낼 수 있는 돈·지역·면적을 넣으면 그 조건으로 살 수 있는 아파트를 골라 준다.
// 자료는 /match.json 한 파일(단지마다 대표 면적의 시세). 계산은 calc.js 와 기준값(params.js)을 그대로 쓴다.
import P from "./params.js";
import { acquisitionCosts, mortgageLimit, monthlyPayment } from "./calc.js";

const root = document.getElementById("match");
const KEEP = "jip.match";
const SHOW = 30;
const JEONSE_LOAN = 0.8; // 전세대출은 보증금의 80%까지로 본다

const num = (v) => Math.round(v).toLocaleString("ko-KR");
const eok = (v) => (v >= 1e8 ? `${+(v / 1e8).toFixed(1)}억` : `${num(v / 1e4)}만`);
const man = (v) => `${num(v / 1e4)}만원`;
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
};

/** 이 집을 이 방식으로 살 때: 대출, 한 달에 나가는 돈. 조건에 안 맞으면 까닭(why)을 단다. */
const LOANS = (P.loans && P.loans.items) || [];
const mid = (x) => (x[0] + x[1]) / 2;

function plan(kind, r, equity, loanId) {
  const lp = LOANS.find((l) => l.id === loanId && l.kind === (kind === "buy" ? "buy" : "jeonse") && kind !== "wolse");
  const p = plain(kind, r, equity, lp ? mid(lp.rate) : null);
  if (p && lp) {
    p.ok = p.ok && p.price <= lp.maxPrice && r[4] <= lp.maxArea && p.loan <= lp.cap;
    p.label += ` · ${lp.name}`;
  }
  return p;
}

function plain(kind, r, equity, rate) {
  const [, , , , , sale, jeonse, wDep, wMon] = r;
  if (kind === "buy") {
    if (!sale) return null;
    const need = sale + acquisitionCosts(sale, r[4], P.acquisition, P.brokerage.sale).total;
    const loan = Math.max(0, need - equity);
    const limit = P.mortgage ? mortgageLimit(sale, P.mortgage.ltv, P.mortgage.caps) : Infinity;
    return { price: sale, loan, monthly: monthlyPayment(loan, rate ?? P.rates.mortgage), ok: loan <= limit, label: `매매 ${eok(sale)}` };
  }
  if (kind === "jeonse") {
    if (!jeonse) return null;
    const loan = Math.max(0, jeonse - equity);
    return { price: jeonse, loan, monthly: (loan * (rate ?? P.rates.jeonse)) / 12, ok: loan <= jeonse * JEONSE_LOAN, label: `전세 ${eok(jeonse)}` };
  }
  if (wMon == null) return null;
  const loan = Math.max(0, (wDep || 0) - equity);
  return { price: wDep || 0, loan, monthly: wMon + (loan * P.rates.jeonse) / 12, ok: loan <= (wDep || 0) * JEONSE_LOAN,
    label: `보증금 ${eok(wDep || 0)} / 월 ${eok(wMon)}` };
}

if (root) {
  const form = root.querySelector("form");
  const out = root.querySelector(".found");
  let rows = null;
  let more = SHOW;

  try {
    const v = JSON.parse(localStorage.getItem(KEEP) || "{}");
    for (const [k, x] of Object.entries(v)) if (form.elements[k]) form.elements[k].value = x;
  } catch { /* 저장을 막아 둔 브라우저 */ }

  const read = () => {
    const f = form.elements;
    return { kind: f.kind.value, equity: (+f.equity.value || 0) * 1e4, monthly: (+f.monthly.value || 0) * 1e4, gu: f.gu.value, size: f.size.value, loan: f.loan ? f.loan.value : "" };
  };

  function draw() {
    const q = read();
    try { localStorage.setItem(KEEP, JSON.stringify({ kind: q.kind, equity: form.elements.equity.value, monthly: form.elements.monthly.value, gu: q.gu, size: q.size, loan: q.loan })); } catch { /* 넘어간다 */ }
    for (const o of root.querySelectorAll("output[data-for]")) {
      const v = (+form.elements[o.dataset.for].value || 0) * 1e4;
      o.textContent = v ? eok(v) + "원" : "";
    }
    out.textContent = "";
    if (!rows) { out.append(el("p", "empty", "불러오는 중이에요…")); return; }
    const hit = [];
    for (const r of rows) {
      if (q.gu && r[2] !== q.gu && !r[2].startsWith(q.gu + " ")) continue;  // 값은 "서울"(시·도 전체)이거나 "서울 강남구"
      const a = r[4];
      if (q.size === "s" ? a >= 60 : q.size === "m" ? a < 60 || a > 85 : q.size === "l" ? a <= 85 : false) continue;
      const p = plan(q.kind, r, q.equity, q.loan);
      if (!p || !p.ok || p.monthly > q.monthly) continue;
      hit.push([r, p]);
    }
    hit.sort((x, y) => y[1].price - x[1].price || y[0][9] - x[0][9]);
    const head = el("div", "out");
    head.append(el("strong", "", hit.length ? `조건에 맞는 아파트 ${num(hit.length)}곳` : "조건에 맞는 아파트가 없어요"));
    head.append(el("p", "", hit.length ? "비싼 집부터 보여 드려요. 이름을 누르면 살 때·빌릴 때 비용을 자세히 계산해요."
      : "내 돈이나 한 달에 낼 수 있는 돈을 늘리거나, 지역·면적을 넓혀 보세요."));
    out.append(head);
    const ul = el("ul", "matches");
    for (const [r, p] of hit.slice(0, more)) {
      const li = el("li");
      const a = el("a");
      a.href = `/apt/${r[0]}/`;
      const top = el("div");
      top.append(el("b", "", r[1]), el("small", "", `${r[2]} ${r[3]} · 전용 ${r[4]}㎡${r[10] ? ` · ${r[10]}년` : ""}`));
      const side = el("div", "pay");
      side.append(el("strong", "", p.label), el("small", "", p.monthly >= 5e3 ? `한 달 ${man(p.monthly)}${p.loan ? ` · 대출 ${eok(p.loan)}` : ""}` : "대출 없이 가능"));
      a.append(top, side);
      li.append(a);
      ul.append(li);
    }
    out.append(ul);
    if (hit.length > more) {
      const b = el("button", "btn more-btn", `${num(Math.min(SHOW, hit.length - more))}곳 더 보기`);
      b.type = "button";
      b.onclick = () => { more += SHOW; draw(); };
      out.append(b);
    }
  }

  form.addEventListener("input", () => { more = SHOW; draw(); });
  form.addEventListener("submit", (e) => e.preventDefault());
  for (const b of form.querySelectorAll(".seg button")) {
    b.addEventListener("click", () => {
      form.elements.kind.value = b.value;
      for (const x of form.querySelectorAll(".seg button")) x.setAttribute("aria-pressed", String(x === b));
      more = SHOW;
      draw();
    });
    b.setAttribute("aria-pressed", String(b.value === form.elements.kind.value));
  }
  root.hidden = false;
  draw();
  fetch("/match.json").then((r) => r.json()).then((d) => { rows = d; draw(); })
    .catch(() => { out.textContent = ""; out.append(el("p", "empty", "자료를 불러오지 못했어요. 잠시 뒤 다시 열어 주세요.")); });
}
