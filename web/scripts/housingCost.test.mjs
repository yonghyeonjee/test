// 매매·전세·월세 주거비용 계산.
//   node --experimental-strip-types scripts/housingCost.test.mjs
import {
  breakEvenGrowthRate, buyCost, compareTenures, conversionRate, jeonseCost, jeonseRatio, jeonseShare,
  thresholdMortgageRate, wolseCost,
} from "../lib/housingCost.ts";

let bad = 0;
const check = (name, ok, extra = "") => { if (!ok) { bad++; console.log("FAIL", name, extra); } else console.log("ok  ", name); };
const near = (a, b, tol = 1) => typeof a === "number" && Math.abs(a - b) <= tol;
const throws = (fn) => { try { fn(); return false; } catch (e) { return e instanceof RangeError; } };

const common = { years: 4, equity: 300_000_000, depositRate: 0.03 };
const buy = { price: 1_000_000_000, mortgageRate: 0.04, acquisitionCostRate: 0.04, annualHoldingCostRate: 0.003, sellingCostRate: 0.005, annualGrowthRate: 0 };
const jeonse = { deposit: 650_000_000, loanRate: 0.053, brokerageRate: 0.003, guaranteeFeeRate: 0.0015 };
const wolse = { deposit: 100_000_000, monthlyRent: 2_000_000, loanRate: 0.053, brokerageFee: 0, annualTaxCredit: 0 };

// 매매: 취득 4,000만 + 이자 7.4억×4%×4년 + 기회비용 3억×3%×4년 + 보유 1,200만 + 매도 500만
const b = buyCost(common, buy);
check("매매: 대출금", near(b.loan, 740_000_000), String(b.loan));
check("매매: 넣은 자기자금", near(b.equityUsed, 300_000_000), String(b.equityUsed));
check("매매: 대출이자", near(b.items.loanInterest, 118_400_000), String(b.items.loanInterest));
check("매매: 집값 그대로일 때 합계", near(b.total, 211_400_000), String(b.total));
check("매매: 집값이 오르면 비용이 준다", buyCost(common, { ...buy, annualGrowthRate: 0.03 }).total < b.total);
const rich = { ...common, equity: 2_000_000_000 };
const br = buyCost(rich, buy);
check("매매: 자기자금이 넉넉하면 대출 없음", br.loan === 0 && br.items.loanInterest === 0 && near(br.equityUsed, 1_040_000_000));
check("매매: 거주 기간 0 이면 오류", throws(() => buyCost({ ...common, years: 0 }, buy)));

// 전세: 이자 3.5억×5.3%×4년 7,420만 + 기회비용 3,600만 + 중개 195만 + 보증료 390만
const j = jeonseCost(common, jeonse);
check("전세: 대출금", near(j.loan, 350_000_000), String(j.loan));
check("전세: 합계", near(j.total, 116_050_000), String(j.total));
check("전세: 대출 금리가 오르면 비용이 는다", j.total > jeonseCost(common, { ...jeonse, loanRate: 0.03 }).total);

// 월세: 200만×48개월 9,600만 + 기회비용 1억×3%×4년 1,200만
const w = wolseCost(common, wolse);
check("월세: 대출 없음", w.loan === 0);
check("월세: 합계", near(w.total, 108_000_000), String(w.total));
check("월세: 세액공제는 뺀다", near(wolseCost(common, { ...wolse, annualTaxCredit: 1_000_000 }).total, 104_000_000));

const c = compareTenures(common, buy, jeonse, wolse);
check("비교: 낮은 순서", c.ranking.join(",") === "wolse,jeonse,buy" && c.best === "wolse", c.ranking.join(","));

// 손익분기 상승률: 그 상승률에서 매매 비용이 전세 비용과 같아진다(손으로 풀면 연 2.31%).
const g = breakEvenGrowthRate(common, buy, j.total);
check("손익분기: 값", g !== null && Math.abs(g - 0.0231) < 0.0005, String(g));
check("손익분기: 그 상승률에서 매매 = 전세", g !== null && near(buyCost(common, { ...buy, annualGrowthRate: g }).total, j.total));
const gCheap = breakEvenGrowthRate(common, buy, jeonseCost(common, { ...jeonse, loanRate: 0.03 }).total);
check("손익분기: 전세대출 금리가 높을수록 문턱이 낮다", g !== null && gCheap !== null && g < gCheap, `${g} ${gCheap}`);
check("손익분기: 범위 안에 답이 없으면 null", breakEvenGrowthRate(common, buy, -100_000_000_000) === null);

// 임계 금리: 그 금리에서 매매 비용이 전세 비용과 같아진다.
const rising = { ...buy, annualGrowthRate: 0.02 };
const r = thresholdMortgageRate(common, rising, j.total);
check("임계 금리: 그 금리에서 매매 = 전세", r !== null && near(buyCost(common, { ...rising, mortgageRate: r }).total, j.total), String(r));
check("임계 금리: 대출이 없으면 null", thresholdMortgageRate(rich, buy, 100_000_000) === null);
check("임계 금리: 금리 0 이어도 매매가 비싸면 null", thresholdMortgageRate(common, buy, 0) === null);

check("전세가율", near(jeonseRatio(650_000_000, 1_000_000_000), 0.65, 1e-9) && jeonseRatio(650_000_000, 0) === null);
// 월세 200만×12 ÷ (6.5억 − 1억)
check("전월세전환율", near(conversionRate(650_000_000, 100_000_000, 2_000_000), 0.043636, 1e-5) && conversionRate(100_000_000, 100_000_000, 2_000_000) === null);
check("전세 비중", near(jeonseShare(3, 7), 0.3, 1e-9) && jeonseShare(0, 0) === null);

console.log(bad ? `${bad} failed` : "all passed");
process.exit(bad ? 1 : 0);
