// @ts-check
/**
 * 매매·전세·월세의 거주 기간 주거비용을 견준다. 브라우저가 그대로 읽는 파일이라 꾸러미(번들)를 만들지 않는다.
 * 같은 계산을 쪽을 만들 때도 써야 해서 jip/cost.py 에 한 벌이 더 있다. 둘이 어긋나지 않게 jip/cases.json 의
 * 같은 문제를 양쪽 시험이 푼다(test_cost.py, site/calc.test.mjs).
 *
 * 단위: 금액은 원, 비율은 소수(4% = 0.04), 기간은 년.
 *
 * 계산 가정
 *  - 대출은 만기일시상환으로 보고 이자를 단리로 센다(원리금을 나눠 갚으면 이자가 조금 준다).
 *  - 자기자금의 기회비용도 단리.
 *  - 넣지 않고 남은 자기자금은 어느 방식에서나 같은 예금이자를 받으므로 비교에서 뺀다.
 *  - 양도소득세는 넣지 않는다(1세대 1주택 비과세로 본다).
 *
 * 집값은 맞힐 수 없다. 그래서 "얼마나 오를까" 대신 "얼마 이상 오르면 매매가 낫나"(breakEvenGrowthRate)와
 * "금리가 얼마 이하면 매매가 낫나"(thresholdMortgageRate)를 답으로 낸다.
 */

/**
 * @typedef {{ years: number, equity: number, depositRate: number }} CommonInput
 *   거주 기간, 자기자금, 자기자금의 기회비용으로 쓰는 예금금리
 * @typedef {{ price: number, mortgageRate: number, acquisitionCostRate: number, annualHoldingCostRate: number,
 *   sellingCostRate: number, annualGrowthRate: number }} BuyInput
 *   매매가, 주택담보대출 금리, 취득 부대비용률(매매가 대비), 한 해 보유비용률(매매가 대비), 팔 때 비용률(파는 값 대비),
 *   가정하는 한 해 집값 상승률(음수면 하락)
 * @typedef {{ deposit: number, loanRate: number, brokerageRate: number, guaranteeFeeRate: number }} JeonseInput
 *   전세보증금, 전세자금대출 금리, 중개보수율(보증금 대비, 한 번), 전세보증보험 한 해 보증료율
 * @typedef {{ deposit: number, monthlyRent: number, loanRate: number, brokerageFee: number, annualTaxCredit: number }} WolseInput
 *   월세보증금, 월세, 보증금 대출 금리, 중개보수(금액, 한 번), 한 해 월세 세액공제 금액
 * @typedef {{ total: number, items: Record<string, number>, loan: number, equityUsed: number }} CostBreakdown
 *   total 은 거주 기간 전체의 순비용(음수면 이익). items 는 항목별 금액(비용은 양수, 빼는 항목은 음수)
 * @typedef {"buy" | "jeonse" | "wolse"} Tenure
 * @typedef {[number | null, number, number | null]} FeeRow  [금액 위끝(미만), 요율, 한도액]
 */

/** @param {number} years */
function assertYears(years) {
  if (!Number.isFinite(years) || years <= 0) throw new RangeError("years 는 0보다 커야 한다.");
}

/** @param {Record<string, number>} items */
function sum(items) {
  return Object.values(items).reduce((acc, v) => acc + v, 0);
}

/**
 * 매매의 거주 기간 순비용
 * @param {CommonInput} common @param {BuyInput} buy @returns {CostBreakdown}
 */
export function buyCost(common, buy) {
  assertYears(common.years);
  const { years, equity, depositRate } = common;

  const acquisition = buy.price * buy.acquisitionCostRate;
  const cashNeeded = buy.price + acquisition;
  const equityUsed = Math.min(equity, cashNeeded);
  const loan = Math.max(0, cashNeeded - equity);
  const futurePrice = buy.price * Math.pow(1 + buy.annualGrowthRate, years);

  const items = {
    acquisition,
    loanInterest: loan * buy.mortgageRate * years,
    opportunity: equityUsed * depositRate * years,
    holding: buy.price * buy.annualHoldingCostRate * years,
    selling: futurePrice * buy.sellingCostRate,
    priceChange: buy.price - futurePrice,
  };
  return { total: sum(items), items, loan, equityUsed };
}

/**
 * 전세의 거주 기간 순비용
 * @param {CommonInput} common @param {JeonseInput} jeonse @returns {CostBreakdown}
 */
export function jeonseCost(common, jeonse) {
  assertYears(common.years);
  const { years, equity, depositRate } = common;

  const equityUsed = Math.min(equity, jeonse.deposit);
  const loan = Math.max(0, jeonse.deposit - equity);

  const items = {
    loanInterest: loan * jeonse.loanRate * years,
    opportunity: equityUsed * depositRate * years,
    brokerage: jeonse.deposit * jeonse.brokerageRate,
    guaranteeFee: jeonse.deposit * jeonse.guaranteeFeeRate * years,
  };
  return { total: sum(items), items, loan, equityUsed };
}

/**
 * 월세의 거주 기간 순비용
 * @param {CommonInput} common @param {WolseInput} wolse @returns {CostBreakdown}
 */
export function wolseCost(common, wolse) {
  assertYears(common.years);
  const { years, equity, depositRate } = common;

  const equityUsed = Math.min(equity, wolse.deposit);
  const loan = Math.max(0, wolse.deposit - equity);

  const items = {
    rent: wolse.monthlyRent * 12 * years,
    loanInterest: loan * wolse.loanRate * years,
    opportunity: equityUsed * depositRate * years,
    brokerage: wolse.brokerageFee,
    taxCredit: 0 - wolse.annualTaxCredit * years,
  };
  return { total: sum(items), items, loan, equityUsed };
}

/**
 * 세 방식의 비용을 세고 낮은 순서로 줄 세운다.
 * @param {CommonInput} common @param {BuyInput} buy @param {JeonseInput} jeonse @param {WolseInput} wolse
 * @returns {{ costs: Record<Tenure, CostBreakdown>, ranking: Tenure[], best: Tenure }}
 */
export function compareTenures(common, buy, jeonse, wolse) {
  /** @type {Record<Tenure, CostBreakdown>} */
  const costs = { buy: buyCost(common, buy), jeonse: jeonseCost(common, jeonse), wolse: wolseCost(common, wolse) };
  /** @type {Tenure[]} */
  const ranking = ["buy", "jeonse", "wolse"];
  ranking.sort((a, b) => costs[a].total - costs[b].total);
  return { costs, ranking, best: ranking[0] };
}

/**
 * 손익분기 상승률: 매매 비용이 targetCost(전세나 월세 비용)와 같아지는 한 해 집값 상승률.
 * 집값이 이보다 더 오르면 매매가 낫다. 찾는 범위 안에 답이 없으면 null.
 * @param {CommonInput} common @param {BuyInput} buy @param {number} targetCost
 * @param {{ min: number, max: number }} [range] @returns {number | null}
 */
export function breakEvenGrowthRate(common, buy, targetCost, range = { min: -0.3, max: 0.3 }) {
  /** @param {number} g */
  const diff = (g) => buyCost(common, { ...buy, annualGrowthRate: g }).total - targetCost;

  // 상승률이 높을수록 매매 비용이 줄어 diff 는 줄어드는 함수다.
  let lo = range.min;
  let hi = range.max;
  if (diff(lo) < 0 || diff(hi) > 0) return null;
  for (let i = 0; i < 60; i += 1) {
    const mid = (lo + hi) / 2;
    if (diff(mid) > 0) lo = mid;
    else hi = mid;
  }
  return (lo + hi) / 2;
}

/**
 * 임계 금리: 매매 비용이 targetCost 와 같아지는 주택담보대출 금리. 금리가 이보다 낮으면 매매가 낫다.
 * 대출이 필요 없거나, 금리가 0 이어도 매매가 더 비싸면 null.
 * @param {CommonInput} common @param {BuyInput} buy @param {number} targetCost @returns {number | null}
 */
export function thresholdMortgageRate(common, buy, targetCost) {
  const base = buyCost(common, { ...buy, mortgageRate: 0 });
  if (base.loan <= 0) return null;
  const rate = (targetCost - base.total) / (base.loan * common.years);
  return rate >= 0 ? rate : null;
}

/**
 * 전세가율 = 전세가 ÷ 매매가. 높을수록 보증금을 돌려받지 못할 위험이 크다.
 * @param {number} jeonseDeposit @param {number} price @returns {number | null}
 */
export function jeonseRatio(jeonseDeposit, price) {
  return price > 0 ? jeonseDeposit / price : null;
}

/**
 * 전월세전환율 = 월세 × 12 ÷ (전세보증금 − 월세보증금).
 * 전세대출 금리보다 높으면 전세가, 낮으면 월세가 낫다는 신호다.
 * @param {number} jeonseDeposit @param {number} wolseDeposit @param {number} monthlyRent @returns {number | null}
 */
export function conversionRate(jeonseDeposit, wolseDeposit, monthlyRent) {
  const gap = jeonseDeposit - wolseDeposit;
  return gap > 0 ? (monthlyRent * 12) / gap : null;
}

/**
 * 전세 비중 = 전세 거래 수 ÷ 전체 전월세 거래 수. 낮아질수록 전세를 구하기 어렵다는 뜻이다. 거래가 없으면 null.
 * @param {number} jeonseCount @param {number} wolseCount @returns {number | null}
 */
export function jeonseShare(jeonseCount, wolseCount) {
  const n = jeonseCount + wolseCount;
  return n > 0 ? jeonseCount / n : null;
}

// ── 법이 정한 비용 ─────────────────────────────────────────────────────────
// 요율과 문턱은 법이 바뀌면 달라진다. 여기 박지 않고 인수로 받는다(쪽을 만들 때 jip_params 표에서 시행일로 골라 넘긴다).

/**
 * 주택 취득세율(1주택 기준). 6억 이하 low, 9억 초과 high, 그 사이는 (매매가 × 2/3억 − 3)% 를 소수 넷째 자리까지.
 * @param {number} price @param {{ lowUpTo: number, low: number, highOver: number, high: number }} t @returns {number}
 */
export function acquisitionTaxRate(price, t) {
  if (price <= t.lowUpTo) return t.low;
  if (price > t.highOver) return t.high;
  return Math.round(((price / 1e8) * 2 / 3 - 3) * 100) / 10000;
}

/**
 * 집을 살 때 드는 돈: 취득세, 지방교육세(취득세율의 eduShare), 농어촌특별세(전용 ruralAreaOver㎡ 초과만),
 * 등기·채권·법무 비용(어림), 중개보수.
 * @param {number} price @param {number} areaM2
 * @param {{ tax: { lowUpTo: number, low: number, highOver: number, high: number }, eduShare: number, ruralRate: number,
 *   ruralAreaOver: number, registrationRate: number }} a
 * @param {FeeRow[]} saleFees
 * @returns {{ tax: number, edu: number, rural: number, registration: number, brokerage: number, total: number }}
 */
export function acquisitionCosts(price, areaM2, a, saleFees) {
  const rate = acquisitionTaxRate(price, a.tax);
  const tax = price * rate;
  const edu = price * rate * a.eduShare;
  const rural = areaM2 > a.ruralAreaOver ? price * a.ruralRate : 0;
  const registration = price * a.registrationRate;
  const brokerage = brokerageFee(price, saleFees);
  return { tax, edu, rural, registration, brokerage, total: tax + edu + rural + registration + brokerage };
}

/**
 * 중개보수 상한. rows 는 [금액 위끝(미만, 마지막 줄은 null), 요율, 한도액(없으면 null)].
 * @param {number} amount @param {FeeRow[]} rows @returns {number}
 */
export function brokerageFee(amount, rows) {
  for (const [under, rate, cap] of rows) {
    if (under === null || amount < under) {
      const fee = amount * rate;
      return cap === null ? fee : Math.min(fee, cap);
    }
  }
  return 0;
}

/**
 * 월세의 중개보수를 셀 때 쓰는 거래금액: 보증금 + 월세 × 100. 그 값이 smallUnder 보다 작으면 월세 × 70.
 * @param {number} deposit @param {number} monthlyRent
 * @param {{ multiplier: number, smallMultiplier: number, smallUnder: number }} w @returns {number}
 */
export function wolseDealAmount(deposit, monthlyRent, w) {
  const amount = deposit + monthlyRent * w.multiplier;
  return amount < w.smallUnder ? deposit + monthlyRent * w.smallMultiplier : amount;
}

/**
 * 한 해 재산세 어림(1세대 1주택). 공시가격 = 시세 × realization, 과세표준 = 공시가격 × 공정시장가액비율.
 * 재산세 + 도시지역분 + 지방교육세(재산세의 eduShare)를 더한다.
 *   fairRatio: [공시가격 위끝(이하, 마지막은 null), 비율]
 *   brackets: [과세표준 위끝(이하, 마지막은 null), 그 구간의 세율] — special 은 공시가격 specialUpTo 이하일 때 쓴다
 * @param {number} price
 * @param {{ realization: number, fairRatio: [number | null, number][], specialUpTo: number,
 *   special: [number | null, number][], standard: [number | null, number][], urbanRate: number, eduShare: number }} t
 * @returns {number}
 */
export function propertyTax(price, t) {
  const official = price * t.realization;
  let ratio = t.fairRatio[t.fairRatio.length - 1][1];
  for (const [upTo, r] of t.fairRatio) {
    if (upTo === null || official <= upTo) { ratio = r; break; }
  }
  const base = official * ratio;
  const rows = official <= t.specialUpTo ? t.special : t.standard;
  let tax = 0;
  let from = 0;
  for (const [upTo, rate] of rows) {
    const to = upTo === null ? base : Math.min(base, upTo);
    if (to > from) tax += (to - from) * rate;
    if (upTo === null || base <= upTo) break;
    from = upTo;
  }
  return tax + base * t.urbanRate + tax * t.eduShare;
}

/**
 * 한 해 월세 세액공제 = min(한 해 월세, maxRent) × rate.
 * @param {number} monthlyRent @param {number} rate @param {number} maxRent @returns {number}
 */
export function wolseTaxCredit(monthlyRent, rate, maxRent) {
  return Math.min(monthlyRent * 12, maxRent) * rate;
}

/**
 * 주택담보대출을 얼마까지 빌릴 수 있나: 집값 × LTV 와 집값 구간별 한도 가운데 작은 값.
 * caps 는 [집값 위끝(이하, 마지막은 null), 한도액(없으면 null)].
 * @param {number} price @param {number} ltv @param {[number | null, number | null][]} caps @returns {number}
 */
export function mortgageLimit(price, ltv, caps) {
  let limit = price * ltv;
  for (const [upTo, cap] of caps) {
    if (upTo === null || price <= upTo) {
      if (cap !== null) limit = Math.min(limit, cap);
      break;
    }
  }
  return limit;
}

/**
 * 원리금균등으로 갚을 때 한 달에 내는 돈.
 * @param {number} loan @param {number} annualRate @param {number} [years] @returns {number}
 */
export function monthlyPayment(loan, annualRate, years = 30) {
  const n = years * 12;
  const r = annualRate / 12;
  if (loan <= 0) return 0;
  if (r === 0) return loan / n;
  return (loan * r) / (1 - Math.pow(1 + r, -n));
}

// ── 한 묶음으로: 시세와 기준값(params)으로 세 방식을 견준다 ──────────────────

/**
 * cost.py 의 scenario() 와 같은 순서로 센다. 없는 방식(전세가 없는 단지 등)은 건너뛴다.
 * 금리·세액공제·보유비용은 a 에 적으면 그 값을, 안 적으면 기준값을 쓴다.
 * @param {any} p 기준값(params.js)
 * @param {{ price?: number | null, area?: number, jeonse?: number | null, wolseDeposit?: number | null,
 *   wolseMonthly?: number | null, equity: number, years?: number, growth?: number, mortgageRate?: number,
 *   jeonseRate?: number, depositRate?: number, taxCreditRate?: number, upkeepRate?: number }} a
 */
export function scenario(p, a) {
  const years = a.years ?? p.defaults.years;
  const growth = a.growth ?? p.defaults.growth;
  const rate = {
    mortgage: a.mortgageRate ?? p.rates.mortgage,
    jeonse: a.jeonseRate ?? p.rates.jeonse,
    deposit: a.depositRate ?? p.rates.depositNet,
  };
  /** @type {CommonInput} */
  const common = { years, equity: a.equity, depositRate: rate.deposit };
  /** @type {Partial<Record<Tenure, CostBreakdown>>} */
  const costs = {};
  /** @type {Partial<Record<Tenure, number | null>>} */
  const breakEven = {};
  /** @type {Partial<Record<Tenure, number | null>>} */
  const threshold = {};
  /** @type {BuyInput | null} */
  let buy = null;
  /** @type {ReturnType<typeof acquisitionCosts> | null} */
  let acquisition = null;
  let limit = null;
  let short = 0;

  if (a.price) {
    acquisition = acquisitionCosts(a.price, a.area ?? 84, p.acquisition, p.brokerage.sale);
    buy = {
      price: a.price,
      mortgageRate: rate.mortgage,
      acquisitionCostRate: acquisition.total / a.price,
      annualHoldingCostRate: propertyTax(a.price, p.propertyTax) / a.price + (a.upkeepRate ?? p.defaults.upkeepRate),
      sellingCostRate: brokerageFee(a.price, p.brokerage.sale) / a.price,
      annualGrowthRate: growth,
    };
    costs.buy = buyCost(common, buy);
    if (p.mortgage) {
      limit = mortgageLimit(a.price, p.mortgage.ltv, p.mortgage.caps);
      short = Math.max(0, costs.buy.loan - limit);
    }
  }
  if (a.jeonse) {
    costs.jeonse = jeonseCost(common, {
      deposit: a.jeonse,
      loanRate: rate.jeonse,
      brokerageRate: brokerageFee(a.jeonse, p.brokerage.lease) / a.jeonse,
      guaranteeFeeRate: p.guaranteeFeeRate,
    });
  }
  if (a.wolseMonthly != null) {
    const deposit = a.wolseDeposit ?? 0;
    costs.wolse = wolseCost(common, {
      deposit,
      monthlyRent: a.wolseMonthly,
      loanRate: rate.jeonse,
      brokerageFee: brokerageFee(wolseDealAmount(deposit, a.wolseMonthly, p.brokerage.wolse), p.brokerage.lease),
      annualTaxCredit: a.taxCreditRate ? wolseTaxCredit(a.wolseMonthly, a.taxCreditRate, p.taxCredit.maxRent) : 0,
    });
  }
  if (buy) {
    for (const k of /** @type {Tenure[]} */ (["jeonse", "wolse"])) {
      const c = costs[k];
      if (c) {
        breakEven[k] = breakEvenGrowthRate(common, buy, c.total);
        threshold[k] = thresholdMortgageRate(common, buy, c.total);
      }
    }
  }
  const ranking = /** @type {Tenure[]} */ (Object.keys(costs));
  ranking.sort((x, y) => /** @type {CostBreakdown} */ (costs[x]).total - /** @type {CostBreakdown} */ (costs[y]).total);
  return {
    costs, breakEven, threshold, ranking, best: ranking.length ? ranking[0] : null, limit, short, buy, common, acquisition,
    inputs: { years, equity: a.equity, growth, rate },
  };
}
