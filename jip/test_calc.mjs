// site/calc.js 시험. cases.json 의 문제를 푼다 — 같은 문제를 cost.py 도 푼다(test_cost.py).   node jip/test_calc.mjs
import { readFileSync } from "node:fs";
import * as calc from "./site/calc.js";

const cases = JSON.parse(readFileSync(new URL("./cases.json", import.meta.url), "utf8"));
const P = cases.params;
let fails = 0;
const ok = (cond, name) => { if (!cond) { fails += 1; console.log("실패:", name); } };

function same(got, want) {
  if (want == null || got == null) return got == null && want == null;
  if (Array.isArray(want)) return Array.isArray(got) && got.length === want.length && want.every((w, i) => same(got[i], w));
  if (typeof want === "object") {
    const keys = Object.keys(want);
    return typeof got === "object" && Object.keys(got).length === keys.length && keys.every((k) => same(got[k], want[k]));
  }
  if (typeof want === "string") return got === want;
  return Math.abs(got - want) <= 1e-6 * Math.abs(want) + 1e-9;
}
const arg = (a) => (typeof a === "string" && a.startsWith("$") ? a.slice(1).split(".").reduce((v, k) => v[k], P) : a);
const camel = (s) => s.replace(/_(\w)/g, (_, c) => c.toUpperCase());

for (const [name, fn, args, want] of cases.basic) {
  const [f, field] = fn.split(".");
  const got = calc[camel(f)](...args.map(arg));
  ok(same(field ? got[field] : got, want), name);
}

for (const [name, a, want] of cases.scenario) {
  const sc = calc.scenario(P, a);
  const costs = {};
  for (const [k, c] of Object.entries(sc.costs)) costs[k] = { total: c.total, loan: c.loan, items: c.items };
  const got = { costs, ranking: sc.ranking, best: sc.best, breakEven: sc.breakEven, threshold: sc.threshold,
    limit: sc.limit, short: sc.short, inputs: { years: sc.inputs.years, growth: sc.inputs.growth } };
  ok(same(got, want), name);
}

// 손님이 바꾸는 값(화면에서만 쓴다)
const base = { price: null, jeonse: null, wolseDeposit: 1e8, wolseMonthly: 5e5, equity: 1e8 };
const plain = calc.scenario(P, base).costs.wolse.total;
ok(same(calc.scenario(P, { ...base, taxCreditRate: 0.17 }).costs.wolse.total, plain - 1020000 * 4), "월세 세액공제를 켜면 그만큼 준다");
ok(calc.scenario(P, { price: 1e9, equity: 0, mortgageRate: 0.1 }).costs.buy.total > calc.scenario(P, { price: 1e9, equity: 0 }).costs.buy.total, "금리를 올리면 매매 비용이 는다");
let threw = false;
try { calc.buyCost({ years: 0, equity: 0, depositRate: 0 }, /** @type {any} */ ({})); } catch { threw = true; }
ok(threw, "기간 0 은 받지 않는다");

console.log("calc: 실패", fails);
process.exit(fails ? 1 : 0);
