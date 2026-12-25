/**
 * 매매·전세·월세의 거주 기간 주거비용을 견준다.
 *
 * 단위: 금액은 원, 비율은 소수(4% = 0.04), 기간은 년.
 *
 * 세율·수수료율은 법이 자주 바뀌어 여기 박지 않고 입력으로 받는다. 실제 값은 jip_params 표에서
 * 시행일로 골라 넘긴다(sql/027).
 *
 * 계산 가정(v0)
 *  - 대출은 만기일시상환으로 보고 이자를 단리로 센다. 원리금 분할상환은 아직 넣지 않았다.
 *  - 자기자금의 기회비용도 단리.
 *  - 넣지 않고 남은 자기자금은 어느 방식에서나 같은 예금이자를 받으므로 비교에서 뺀다.
 *  - 양도소득세는 넣지 않는다(1주택 비과세로 본다).
 *
 * 집값은 맞힐 수 없다. 그래서 "얼마나 오를까" 대신 "얼마 이상 오르면 매매가 낫나"(breakEvenGrowthRate)와
 * "금리가 얼마 이하면 매매가 낫나"(thresholdMortgageRate)를 답으로 낸다.
 */

/** 세 방식에 함께 쓰는 입력 */
export type CommonInput = {
  /** 거주 기간 */
  years: number;
  /** 자기자금 */
  equity: number;
  /** 자기자금의 기회비용으로 쓰는 예금금리 */
  depositRate: number;
};

export type BuyInput = {
  /** 매매가 */
  price: number;
  /** 주택담보대출 금리 */
  mortgageRate: number;
  /** 취득세·중개보수·등기비를 합친 취득 부대비용률(매매가 대비) */
  acquisitionCostRate: number;
  /** 재산세·수선비 같은 한 해 보유비용률(매매가 대비) */
  annualHoldingCostRate: number;
  /** 팔 때 드는 비용률(파는 값 대비) */
  sellingCostRate: number;
  /** 가정하는 한 해 집값 상승률. 음수면 하락 */
  annualGrowthRate: number;
};

export type JeonseInput = {
  /** 전세보증금 */
  deposit: number;
  /** 전세자금대출 금리. 매매 금리와 따로 받는다 — 일반 전세대출은 주담대보다 높은 일이 많다 */
  loanRate: number;
  /** 중개보수율(보증금 대비, 한 번) */
  brokerageRate: number;
  /** 전세보증보험 한 해 보증료율(보증금 대비) */
  guaranteeFeeRate: number;
};

export type WolseInput = {
  /** 월세보증금 */
  deposit: number;
  /** 월세 */
  monthlyRent: number;
  /** 보증금을 대출로 채울 때의 금리 */
  loanRate: number;
  /** 중개보수(금액, 한 번) */
  brokerageFee: number;
  /** 한 해 월세 세액공제 금액. 자격이 없으면 0 */
  annualTaxCredit: number;
};

export type CostBreakdown = {
  /** 거주 기간 전체의 순비용. 음수면 이익 */
  total: number;
  /** 항목별 금액. 비용은 양수, 빼는 항목은 음수 */
  items: Record<string, number>;
  /** 필요한 대출금 */
  loan: number;
  /** 넣은 자기자금 */
  equityUsed: number;
};

export type Tenure = "buy" | "jeonse" | "wolse";

export type Comparison = {
  costs: Record<Tenure, CostBreakdown>;
  /** 비용이 낮은 순서 */
  ranking: Tenure[];
  best: Tenure;
};

function assertYears(years: number): void {
  if (!Number.isFinite(years) || years <= 0) throw new RangeError("years 는 0보다 커야 한다.");
}

function sum(items: Record<string, number>): number {
  return Object.values(items).reduce((acc, v) => acc + v, 0);
}

/** 매매의 거주 기간 순비용 */
export function buyCost(common: CommonInput, buy: BuyInput): CostBreakdown {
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

/** 전세의 거주 기간 순비용 */
export function jeonseCost(common: CommonInput, jeonse: JeonseInput): CostBreakdown {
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

/** 월세의 거주 기간 순비용 */
export function wolseCost(common: CommonInput, wolse: WolseInput): CostBreakdown {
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

/** 세 방식의 비용을 세고 낮은 순서로 줄 세운다. */
export function compareTenures(common: CommonInput, buy: BuyInput, jeonse: JeonseInput, wolse: WolseInput): Comparison {
  const costs: Record<Tenure, CostBreakdown> = {
    buy: buyCost(common, buy),
    jeonse: jeonseCost(common, jeonse),
    wolse: wolseCost(common, wolse),
  };
  const ranking = (Object.keys(costs) as Tenure[]).sort((a, b) => costs[a].total - costs[b].total);
  return { costs, ranking, best: ranking[0] };
}

/**
 * 손익분기 상승률: 매매 비용이 targetCost(전세나 월세 비용)와 같아지는 한 해 집값 상승률.
 * 집값이 이보다 더 오르면 매매가 낫다. 찾는 범위 안에 답이 없으면 null.
 */
export function breakEvenGrowthRate(
  common: CommonInput,
  buy: BuyInput,
  targetCost: number,
  range: { min: number; max: number } = { min: -0.3, max: 0.3 },
): number | null {
  const diff = (g: number) => buyCost(common, { ...buy, annualGrowthRate: g }).total - targetCost;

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
 */
export function thresholdMortgageRate(common: CommonInput, buy: BuyInput, targetCost: number): number | null {
  const base = buyCost(common, { ...buy, mortgageRate: 0 });
  if (base.loan <= 0) return null;
  const rate = (targetCost - base.total) / (base.loan * common.years);
  return rate >= 0 ? rate : null;
}

/** 전세가율 = 전세가 ÷ 매매가. 높을수록 깡통전세 위험이 크다. */
export function jeonseRatio(jeonseDeposit: number, price: number): number | null {
  return price > 0 ? jeonseDeposit / price : null;
}

/**
 * 전월세전환율 = 월세 × 12 ÷ (전세보증금 − 월세보증금).
 * 전세대출 금리보다 높으면 전세가, 낮으면 월세가 낫다는 신호다.
 */
export function conversionRate(jeonseDeposit: number, wolseDeposit: number, monthlyRent: number): number | null {
  const gap = jeonseDeposit - wolseDeposit;
  return gap > 0 ? (monthlyRent * 12) / gap : null;
}

/**
 * 전세 비중 = 전세 거래 수 ÷ 전체 전월세 거래 수. 낮아질수록 전세를 구하기 어렵다는 뜻이다.
 * 거래가 없으면 null.
 */
export function jeonseShare(jeonseCount: number, wolseCount: number): number | null {
  const n = jeonseCount + wolseCount;
  return n > 0 ? jeonseCount / n : null;
}
