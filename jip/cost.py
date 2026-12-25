"""
cost.py — 매매·전세·월세의 거주 기간 주거비용. site/calc.js 와 같은 계산이다.

쪽을 만들 때(build.py) 단지마다 "이런 가정이면 얼마" 를 글로 적어 두려고 파이썬에도 한 벌 둔다. 화면에서 손님이
숫자를 바꾸면 calc.js 가 다시 센다. 둘이 어긋나지 않게 cases.json 의 같은 문제를 양쪽 시험이 푼다.

단위: 금액은 원, 비율은 소수(4% = 0.04), 기간은 년. 가정은 calc.js 머리말과 같다.
"""
from __future__ import annotations

import math


def _years(years: float) -> None:
    if not math.isfinite(years) or years <= 0:
        raise ValueError("years 는 0보다 커야 한다.")


def _out(items: dict, loan: float, equity_used: float) -> dict:
    return {"total": sum(items.values()), "items": items, "loan": loan, "equityUsed": equity_used}


def buy_cost(common: dict, buy: dict) -> dict:
    _years(common["years"])
    years, equity, deposit_rate = common["years"], common["equity"], common["depositRate"]
    acquisition = buy["price"] * buy["acquisitionCostRate"]
    cash = buy["price"] + acquisition
    equity_used = min(equity, cash)
    loan = max(0, cash - equity)
    future = buy["price"] * (1 + buy["annualGrowthRate"]) ** years
    return _out({
        "acquisition": acquisition,
        "loanInterest": loan * buy["mortgageRate"] * years,
        "opportunity": equity_used * deposit_rate * years,
        "holding": buy["price"] * buy["annualHoldingCostRate"] * years,
        "selling": future * buy["sellingCostRate"],
        "priceChange": buy["price"] - future,
    }, loan, equity_used)


def jeonse_cost(common: dict, jeonse: dict) -> dict:
    _years(common["years"])
    years, equity, deposit_rate = common["years"], common["equity"], common["depositRate"]
    equity_used = min(equity, jeonse["deposit"])
    loan = max(0, jeonse["deposit"] - equity)
    return _out({
        "loanInterest": loan * jeonse["loanRate"] * years,
        "opportunity": equity_used * deposit_rate * years,
        "brokerage": jeonse["deposit"] * jeonse["brokerageRate"],
        "guaranteeFee": jeonse["deposit"] * jeonse["guaranteeFeeRate"] * years,
    }, loan, equity_used)


def wolse_cost(common: dict, wolse: dict) -> dict:
    _years(common["years"])
    years, equity, deposit_rate = common["years"], common["equity"], common["depositRate"]
    equity_used = min(equity, wolse["deposit"])
    loan = max(0, wolse["deposit"] - equity)
    return _out({
        "rent": wolse["monthlyRent"] * 12 * years,
        "loanInterest": loan * wolse["loanRate"] * years,
        "opportunity": equity_used * deposit_rate * years,
        "brokerage": wolse["brokerageFee"],
        "taxCredit": 0 - wolse["annualTaxCredit"] * years,
    }, loan, equity_used)


def break_even_growth_rate(common: dict, buy: dict, target: float, lo: float = -0.3, hi: float = 0.3) -> float | None:
    """매매 비용이 target(전세나 월세 비용)과 같아지는 한 해 집값 상승률. 범위 안에 답이 없으면 None."""
    diff = lambda g: buy_cost(common, {**buy, "annualGrowthRate": g})["total"] - target
    if diff(lo) < 0 or diff(hi) > 0:
        return None
    for _ in range(60):
        mid = (lo + hi) / 2
        if diff(mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def threshold_mortgage_rate(common: dict, buy: dict, target: float) -> float | None:
    """매매 비용이 target 과 같아지는 주택담보대출 금리. 대출이 없거나 금리 0 에도 매매가 비싸면 None."""
    base = buy_cost(common, {**buy, "mortgageRate": 0})
    if base["loan"] <= 0:
        return None
    rate = (target - base["total"]) / (base["loan"] * common["years"])
    return rate if rate >= 0 else None


def jeonse_ratio(deposit: float, price: float) -> float | None:
    return deposit / price if price > 0 else None


def conversion_rate(jeonse_deposit: float, wolse_deposit: float, monthly: float) -> float | None:
    gap = jeonse_deposit - wolse_deposit
    return monthly * 12 / gap if gap > 0 else None


# ── 법이 정한 비용. 요율과 문턱은 인수로 받는다(jip_params) ──────────────────

def acquisition_tax_rate(price: float, t: dict) -> float:
    if price <= t["lowUpTo"]:
        return t["low"]
    if price > t["highOver"]:
        return t["high"]
    return math.floor((price / 1e8 * 2 / 3 - 3) * 100 + 0.5) / 10000  # calc.js 의 Math.round 와 같게


def brokerage_fee(amount: float, rows: list) -> float:
    for under, rate, cap in rows:
        if under is None or amount < under:
            fee = amount * rate
            return fee if cap is None else min(fee, cap)
    return 0


def acquisition_costs(price: float, area_m2: float, a: dict, sale_fees: list) -> dict:
    rate = acquisition_tax_rate(price, a["tax"])
    out = {
        "tax": price * rate,
        "edu": price * rate * a["eduShare"],
        "rural": price * a["ruralRate"] if area_m2 > a["ruralAreaOver"] else 0,
        "registration": price * a["registrationRate"],
        "brokerage": brokerage_fee(price, sale_fees),
    }
    out["total"] = sum(out.values())
    return out


def wolse_deal_amount(deposit: float, monthly: float, w: dict) -> float:
    amount = deposit + monthly * w["multiplier"]
    return deposit + monthly * w["smallMultiplier"] if amount < w["smallUnder"] else amount


def property_tax(price: float, t: dict) -> float:
    official = price * t["realization"]
    ratio = t["fairRatio"][-1][1]
    for up_to, r in t["fairRatio"]:
        if up_to is None or official <= up_to:
            ratio = r
            break
    base = official * ratio
    rows = t["special"] if official <= t["specialUpTo"] else t["standard"]
    tax, start = 0.0, 0.0
    for up_to, rate in rows:
        end = base if up_to is None else min(base, up_to)
        if end > start:
            tax += (end - start) * rate
        if up_to is None or base <= up_to:
            break
        start = up_to
    return tax + base * t["urbanRate"] + tax * t["eduShare"]


def wolse_tax_credit(monthly: float, rate: float, max_rent: float) -> float:
    return min(monthly * 12, max_rent) * rate


def mortgage_limit(price: float, ltv: float, caps: list) -> float:
    limit = price * ltv
    for up_to, cap in caps:
        if up_to is None or price <= up_to:
            if cap is not None:
                limit = min(limit, cap)
            break
    return limit


def monthly_payment(loan: float, annual_rate: float, years: int = 30) -> float:
    n, r = years * 12, annual_rate / 12
    if loan <= 0:
        return 0
    if r == 0:
        return loan / n
    return loan * r / (1 - (1 + r) ** -n)


# ── 한 묶음으로: 시세와 기준값(params)으로 세 방식을 견준다 ──────────────────

def scenario(p: dict, price: float | None, area_m2: float, jeonse: float | None, wolse: tuple[float, float] | None,
             equity: float, years: float | None = None, growth: float | None = None) -> dict:
    """site/app.js 의 scenario() 와 같은 순서로 센다. 없는 방식(전세가 없는 단지 등)은 건너뛴다.

    돌려주는 것: costs(방식별 비용), best, breakEven(방식별 손익분기 상승률), threshold(방식별 임계 금리),
    limit(빌릴 수 있는 한도), short(모자라는 돈), inputs(쓴 값).
    """
    years = p["defaults"]["years"] if years is None else years
    growth = p["defaults"]["growth"] if growth is None else growth
    r = p["rates"]
    common = {"years": years, "equity": equity, "depositRate": r["depositNet"]}
    out: dict = {"costs": {}, "breakEven": {}, "threshold": {}, "inputs": {"years": years, "equity": equity, "growth": growth}}
    buy = None
    if price:
        acq = acquisition_costs(price, area_m2, p["acquisition"], p["brokerage"]["sale"])
        buy = {
            "price": price, "mortgageRate": r["mortgage"], "acquisitionCostRate": acq["total"] / price,
            "annualHoldingCostRate": property_tax(price, p["propertyTax"]) / price + p["defaults"]["upkeepRate"],
            "sellingCostRate": brokerage_fee(price, p["brokerage"]["sale"]) / price, "annualGrowthRate": growth,
        }
        out["costs"]["buy"] = buy_cost(common, buy)
        m = p.get("mortgage")
        out["limit"] = mortgage_limit(price, m["ltv"], m["caps"]) if m else None
        out["short"] = max(0, out["costs"]["buy"]["loan"] - out["limit"]) if m else 0
    if jeonse:
        out["costs"]["jeonse"] = jeonse_cost(common, {
            "deposit": jeonse, "loanRate": r["jeonse"],
            "brokerageRate": brokerage_fee(jeonse, p["brokerage"]["lease"]) / jeonse, "guaranteeFeeRate": p["guaranteeFeeRate"],
        })
    if wolse:
        deposit, monthly = wolse
        out["costs"]["wolse"] = wolse_cost(common, {
            "deposit": deposit, "monthlyRent": monthly, "loanRate": r["jeonse"],
            "brokerageFee": brokerage_fee(wolse_deal_amount(deposit, monthly, p["brokerage"]["wolse"]), p["brokerage"]["lease"]),
            "annualTaxCredit": 0,
        })
    if buy:
        for k in ("jeonse", "wolse"):
            if k in out["costs"]:
                out["breakEven"][k] = break_even_growth_rate(common, buy, out["costs"][k]["total"])
                out["threshold"][k] = threshold_mortgage_rate(common, buy, out["costs"][k]["total"])
    out["ranking"] = sorted(out["costs"], key=lambda k: out["costs"][k]["total"])
    out["best"] = out["ranking"][0] if out["ranking"] else None
    return out
