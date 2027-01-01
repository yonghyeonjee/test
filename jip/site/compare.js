// 아파트 비교(/아파트-비교/). 담은 아파트(saved.js)를 표 하나에 나란히 놓는다. 시세는 match.json, 비용은 calc.js 로 센다.
import P from "./params.js";
import { conversionRate, jeonseRatio, scenario } from "./calc.js";
import { MAX, saved, share, toast, toggle } from "./saved.js";

const REST = { ...P, ...P.rest };  // 수도권 밖은 대출 기준이 다르다
const root = document.getElementById("compare");
const NAME = { buy: "매매", jeonse: "전세", wolse: "월세" };
const num = (v) => Math.round(v).toLocaleString("ko-KR");
const eok = (v) => (Math.abs(v) >= 1e8 ? `${+(v / 1e8).toFixed(1)}억` : `${num(v / 1e4)}만`);
const el = (tag, props = {}, ...kids) => {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) if (k.startsWith("on")) n.addEventListener(k.slice(2), v); else if (v !== null) n.setAttribute(k, v);
  n.append(...kids.filter((x) => x !== null));
  return n;
};

if (root) {
  const out = root.querySelector(".versus-out");
  const form = root.querySelector("form.find");
  const [equity, years] = [root.querySelector("[name=equity]"), root.querySelector("[name=years]")];
  let all = null;

  // 보낸 사람이 견주던 아파트를 그대로 보는 주소(#a=일련번호,일련번호). 받은 사람이 담아 둔 것은 건드리지 않는다.
  let guest = /^#a=/.test(location.hash) ? decodeURIComponent(location.hash.slice(3)).split(",").filter((x) => /^\d+-\d+$/.test(x)).slice(0, MAX) : null;
  const now = () => guest || saved();
  const flip = (seq) => {
    if (!guest) { toggle(seq); draw(); return; }
    if (guest.includes(seq)) guest = guest.filter((x) => x !== seq);
    else if (guest.length < MAX) guest.push(seq);
    else toast(`${MAX}곳까지 견줄 수 있어요.`);
    draw();
  };

  function draw() {
    if (!all) return;
    root.querySelector(".yr").textContent = `${years.value}년`;
    const money = (+equity.value || 0) * 1e4;
    root.querySelector("output").textContent = money ? `${eok(money)}원` : "";
    const rows = now().map((seq) => all.find((r) => r[0] === seq)).filter(Boolean);
    if (!rows.length) {
      const hot = [...all].sort((a, b) => b[9] - a[9]).slice(0, 5);
      out.replaceChildren(el("div", { class: "empty" }, el("b", {}, "견줄 아파트를 담아 보세요"), "위에서 이름을 찾거나, 아파트 페이지의 하트를 누르면 여기에 모여요.",
        el("p", { class: "chips go" }, ...hot.map((r) => el("a", { href: "#", role: "button", onclick: (e) => { e.preventDefault(); flip(r[0]); } }, `+ ${r[1]}`)))));
      return;
    }
    const got = rows.map((r) => {
      const [, , , , area, sale, jeonse, wd, wm, total, year] = r;
      const sc = scenario(/^(서울|경기|인천) /.test(r[2]) ? P : REST, { price: sale, area, jeonse, wolseDeposit: wd, wolseMonthly: wm, equity: money, years: +years.value });
      return { r, area, sale, jeonse, wd, wm, total, year, ratio: sale && jeonse ? jeonseRatio(jeonse, sale) : null,
        conv: jeonse && wm && jeonse > (wd || 0) ? conversionRate(jeonse, wd || 0, wm) : null, sc };
    });
    /** 한 줄. pick 은 견줄 값, show 는 적는 꼴, why 는 가장 낮은 칸에 다는 말(없으면 달지 않는다). */
    const line = (label, pick, show, why) => {
      const vs = got.map(pick);
      const real = vs.filter((v) => v !== null && v !== undefined);
      const low = why && real.length > 1 && new Set(real).size > 1 ? Math.min(...real) : null;
      return el("tr", {}, el("th", { scope: "row" }, label), ...vs.map((v, i) => el("td", v !== null && v === low ? { class: "low", "data-why": why } : {},
        v === null || v === undefined ? "–" : show(v, got[i]))));
    };
    const part = (t) => el("tr", { class: "part" }, el("th", { scope: "colgroup", colspan: String(got.length + 1) }, t));
    const cost = (k) => (g) => g.sc.costs[k]?.total ?? null;
    const won = (v) => (v < 0 ? `${eok(-v)}원 이익` : `${eok(v)}원`);
    out.replaceChildren(
      el("div", { class: "versus" }, el("table", {}, el("caption", { class: "sr" }, "담은 아파트의 시세와 비용 비교"),
        el("thead", {}, el("tr", {}, el("th", { scope: "col" }, `${got.length}곳 비교`), ...got.map(({ r }) => el("th", { scope: "col" },
          el("a", { href: `/apt/${r[0]}/` }, r[1]), el("small", {}, `${r[2]} ${r[3]}`),
          el("button", { type: "button", class: "drop", "aria-label": `${r[1]} 빼기`, onclick: () => flip(r[0]) }, "빼기"))))),
        el("tbody", {},
          part("시세"),
          line("대표 면적", (g) => g.area, (v) => `전용 ${v}㎡`),
          line("매매", (g) => g.sale || null, (v) => eok(v), "낮아요"),
          line("전세", (g) => g.jeonse || null, (v) => eok(v), "낮아요"),
          line("보증금 / 월세", (g) => g.wm ?? null, (v, g) => `${eok(g.wd || 0)} / ${eok(v)}`),
          line("전세가율", (g) => g.ratio, (v) => (v >= 0.8 ? el("span", { class: "risk" }, `${(v * 100).toFixed(0)}% 높음`) : `${(v * 100).toFixed(0)}%`), "낮아요"),
          line("전월세전환율", (g) => g.conv, (v) => `${(v * 100).toFixed(1)}%`),
          line("1년 거래", (g) => g.total, (v) => `${num(v)}건`),
          line("준공", (g) => g.year || null, (v) => `${v}년`),
          part(`내 돈 ${eok(money)}원으로 ${years.value}년 살면`),
          line("가장 덜 드는 방식", (g) => g.sc.best || null, (v) => NAME[v]),
          line("매매 비용", cost("buy"), won, "덜 들어요"),
          line("전세 비용", cost("jeonse"), won, "덜 들어요"),
          line("월세 비용", cost("wolse"), won, "덜 들어요")))),
      el("p", { class: "more gos" }, el("button", { type: "button", class: "btn", onclick: () => share("아파트 비교 | 내집셈", `${location.origin}${location.pathname}#a=${got.map((g) => g.r[0]).join(",")}`) }, "이 비교 공유하기")));
  }

  form.addEventListener("pick", (e) => { if (!now().includes(e.detail)) flip(e.detail); });
  equity.addEventListener("input", draw);
  years.addEventListener("input", draw);
  root.hidden = false;
  fetch("/match.json").then((r) => r.json()).then((d) => { all = d; draw(); })
    .catch(() => { out.replaceChildren(el("p", { class: "empty" }, "자료를 불러오지 못했어요. 잠시 뒤 다시 열어 주세요.")); });
}
