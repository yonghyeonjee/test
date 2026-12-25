"""
stats.py — 실거래 줄을 단지·면적별 시세로 줄인다. DB 도 화면도 모르는 순수한 계산이다(build.py 가 쓴다).

시세를 내는 법
  - 면적은 전용면적의 소수점을 버려 묶는다(59.96, 59.99 → 전용 59㎡).
  - 최근 3개월에 3건 이상이면 그 중앙값, 아니면 6개월, 그래도 모자라면 12개월에 있는 것 전부. 몇 달·몇 건인지 같이 낸다.
  - 매매는 해제된 계약과 직거래를 뺀다. 전월세는 갱신 계약을 뺀다(갱신은 5% 상한에 묶여 시세보다 낮다).
  - 중앙값은 줄 하나를 한 번으로 센다. 건물을 통째로 넘긴 거래(units 수십 건)가 시세를 끌고 가지 않게.
    거래량은 units 를 더한다.
  - 월세는 보증금과 월세가 서로 바뀌어 중앙값을 따로 내면 어긋난다. 보증금 중앙값을 기준으로 잡고, 다른 거래의
    월세를 그 보증금으로 옮긴 뒤(전월세전환율로) 중앙값을 낸다.
"""
from __future__ import annotations

import datetime as dt
from collections import Counter, defaultdict
from statistics import median
from typing import NamedTuple

WINDOWS = ((92, 3), (183, 6), (365, 12))  # (날 수, 몇 달이라고 적을지)
MIN_N = 3
CONV_MIN, CONV_MAX = 0.01, 0.15  # 이 밖의 전환율은 잘못 적힌 거래로 본다
RECENT = 10  # 쪽에 적는 최근 거래 수(갈래마다)
MONTHS = 25


class Sale(NamedTuple):
    area: float
    floor: int | None
    day: dt.date
    price: int
    cancelled: bool
    direct: bool
    units: int


class Rent(NamedTuple):
    area: float
    floor: int | None
    day: dt.date
    deposit: int
    monthly: int
    renewal: bool
    units: int


def pick(rows: list, today: dt.date) -> tuple[list, int | None]:
    """가장 짧으면서 MIN_N 건이 되는 기간의 줄들과 그 기간(달). 12개월에도 모자라면 있는 것 전부."""
    got: list = []
    for days, months in WINDOWS:
        got = [r for r in rows if 0 <= (today - r.day).days <= days]
        if len(got) >= MIN_N:
            return got, months
    return got, (WINDOWS[-1][1] if got else None)


def _round(v: float, unit: int) -> int:
    return int(v / unit + 0.5) * unit


def price_stat(rows: list, today: dt.date, value) -> dict | None:
    got, months = pick(rows, today)
    if not got:
        return None
    vals = [value(r) for r in got]
    return {"v": _round(median(vals), 10_000), "n": len(got), "months": months, "lo": min(vals), "hi": max(vals),
            "last": max(r.day for r in got)}


def conv_rate(jeonse: float | None, wolse: list[Rent]) -> float | None:
    """전월세전환율 = 월세×12 ÷ (전세보증금 − 월세보증금)의 중앙값. 보증금이 전세에 바짝 붙은 거래는 뺀다."""
    if not jeonse:
        return None
    rates = [w.monthly * 12 / (jeonse - w.deposit) for w in wolse if jeonse - w.deposit >= jeonse * 0.2]
    rates = [r for r in rates if CONV_MIN <= r <= CONV_MAX]
    return median(rates) if len(rates) >= MIN_N else None


def wolse_stat(rows: list[Rent], today: dt.date, rate: float | None) -> dict | None:
    """보증금 중앙값과, 그 보증금으로 옮긴 월세의 중앙값. rate 가 없으면 옮기지 않고 월세 중앙값을 그대로 쓴다."""
    got, months = pick(rows, today)
    if not got:
        return None
    deposit = _round(median(w.deposit for w in got), 1_000_000)
    if rate:
        monthly = median(w.monthly + (w.deposit - deposit) * rate / 12 for w in got)
    else:
        monthly = median(w.monthly for w in got)
    return {"deposit": deposit, "monthly": max(0, _round(monthly, 10_000)), "n": len(got), "months": months,
            "moved": bool(rate), "last": max(w.day for w in got)}


def _within(rows: list, today: dt.date, days: int = 365) -> list:
    return [r for r in rows if 0 <= (today - r.day).days <= days]


def split(sales: list[Sale], rents: list[Rent]) -> dict[int, dict]:
    """면적 갈래별로 시세에 쓸 줄만 나눈다."""
    out: dict[int, dict] = defaultdict(lambda: {"s": [], "j": [], "w": [], "areas": Counter()})
    for s in sales:
        t = out[int(s.area)]
        t["areas"][s.area] += s.units
        if not s.cancelled and not s.direct:
            t["s"].append(s)
    for r in rents:
        t = out[int(r.area)]
        t["areas"][r.area] += r.units
        if not r.renewal:
            t["w" if r.monthly > 0 else "j"].append(r)
    return out


def type_conv(sales: list[Sale], rents: list[Rent], today: dt.date) -> list[float]:
    """이 단지의 면적 갈래별 전월세전환율(구 전체의 중앙값을 내려고 먼저 한 번 돈다)."""
    out = []
    for t in split(sales, rents).values():
        j = price_stat(t["j"], today, lambda r: r.deposit)
        rate = conv_rate(j and j["v"], pick(t["w"], today)[0])
        if rate:
            out.append(rate)
    return out


def month_key(day: dt.date) -> str:
    return f"{day.year}-{day.month:02d}"


def months_back(today: dt.date, n: int = MONTHS) -> list[str]:
    y, m, out = today.year, today.month, []
    for _ in range(n):
        out.append(f"{y}-{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[::-1]


def complex_stats(sales: list[Sale], rents: list[Rent], today: dt.date, fallback_rate: float | None = None) -> dict:
    """단지 하나의 시세. types 는 면적이 작은 순서, main 은 그 가운데 견줄 거리가 가장 많은 갈래(같으면 거래가 많은 갈래)."""
    types = []
    for key, t in split(sales, rents).items():
        sale = price_stat(t["s"], today, lambda r: r.price)
        jeonse = price_stat(t["j"], today, lambda r: r.deposit)
        own = conv_rate(jeonse and jeonse["v"], pick(t["w"], today)[0])
        wolse = wolse_stat(t["w"], today, own or fallback_rate)
        vol = {k: sum(r.units for r in _within(t[k], today)) for k in "sjw"}
        if not (sale or jeonse or wolse):
            continue
        types.append({
            "area": key, "exact": t["areas"].most_common(1)[0][0], "sale": sale, "jeonse": jeonse, "wolse": wolse,
            "conv": own, "ratio": jeonse["v"] / sale["v"] if sale and jeonse else None, "vol": vol,
        })
    # 견줄 수 있는 방식이 많은 갈래 먼저, 같으면 거래가 많은 갈래
    rank = lambda t: (bool(t["sale"]) + bool(t["jeonse"]) + bool(t["wolse"]) if t["sale"] else 0, sum(t["vol"].values()))
    types.sort(key=lambda t: t["area"])
    main = max(types, key=rank) if types else None

    year = _within(rents, today)
    n_j = sum(r.units for r in year if r.monthly == 0)
    n_w = sum(r.units for r in year if r.monthly > 0)
    live = [s for s in _within(sales, today) if not s.cancelled]
    new_j = sum(r.units for r in year if r.monthly == 0 and not r.renewal)

    first = months_back(today)[0]
    vol_m = {k: Counter() for k in "sjw"}
    for s in sales:
        if not s.cancelled and month_key(s.day) >= first:
            vol_m["s"][month_key(s.day)] += s.units
    for r in rents:
        if month_key(r.day) >= first:
            vol_m["w" if r.monthly > 0 else "j"][month_key(r.day)] += r.units

    trend = []
    if main:
        t = split(sales, rents)[main["area"]]
        by = {k: defaultdict(list) for k in "sj"}
        for s in t["s"]:
            by["s"][month_key(s.day)].append(s.price)
        for r in t["j"]:
            by["j"][month_key(r.day)].append(r.deposit)
        trend = [(m, _round(median(by["s"][m]), 10_000) if by["s"].get(m) else None,
                  _round(median(by["j"][m]), 10_000) if by["j"].get(m) else None) for m in months_back(today)]

    newest = lambda rows: sorted(rows, key=lambda r: (r.day, r.area), reverse=True)[:RECENT]
    return {
        "types": types, "main": main, "trend": trend, "vol_m": vol_m,
        "vol": {"s": sum(s.units for s in live), "j": n_j, "w": n_w},
        "share": n_j / (n_j + n_w) if n_j + n_w else None,
        "jeonse_rare": new_j < MIN_N,
        "recent": {"s": newest(sales), "j": newest([r for r in rents if r.monthly == 0]),
                   "w": newest([r for r in rents if r.monthly > 0])},
        "last": max([r.day for r in sales] + [r.day for r in rents], default=None),
        # 지역 시세(전용 59·84㎡)를 낼 때 쓰는 최근 1년 매매와 새로 맺은 전세
        "level": {a: [s for s in _within(sales, today) if int(s.area) == a and not s.cancelled and not s.direct] for a in (59, 84)},
        "level_j": {a: [r for r in year if int(r.area) == a and r.monthly == 0 and not r.renewal] for a in (59, 84)},
    }


def area_stats(items: list[dict], today: dt.date) -> dict:
    """여러 단지(동·구·서울)를 한 줄로. items 는 complex_stats 의 결과들."""
    ratios = [t["ratio"] for c in items for t in c["types"] if t["ratio"]]
    convs = [t["conv"] for c in items for t in c["types"] if t["conv"]]
    vol = {k: sum(c["vol"][k] for c in items) for k in "sjw"}
    vol_m = {k: Counter() for k in "sjw"}
    for c in items:
        for k in "sjw":
            vol_m[k].update(c["vol_m"][k])
    level = {a: price_stat([s for c in items for s in c["level"][a]], today, lambda r: r.price) for a in (59, 84)}
    level_j = {a: price_stat([r for c in items for r in c["level_j"][a]], today, lambda r: r.deposit) for a in (59, 84)}
    return {
        "n": len(items), "vol": vol, "vol_m": vol_m, "level": level, "level_j": level_j,
        "ratio": median(ratios) if len(ratios) >= MIN_N else None,
        "conv": median(convs) if len(convs) >= MIN_N else None,
        "share": vol["j"] / (vol["j"] + vol["w"]) if vol["j"] + vol["w"] else None,
    }
