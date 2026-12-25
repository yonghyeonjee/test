"""
jip_deals.py — 서울 아파트 매매·전월세 실거래가를 받아 jip_complexes·jip_sales·jip_rents 에 넣는다(2026-12-25).

국토교통부 실거래가 API(공공데이터포털, 키는 DATA_GO_KR_KEY, API 마다 활용신청 필요). 구 하나·계약월 하나씩 부른다.
  매매 상세  https://www.data.go.kr/data/15126468/openapi.do
  전월세     https://www.data.go.kr/data/15126474/openapi.do

  - 전월세 응답에는 단지 번호(aptSeq)가 없다. 구·동·지번과 이름으로 매매 쪽 단지에 맞춘다(match).
    맞는 단지가 없으면 'r:구:동:지번:이름' 을 번호 삼아 새로 두고, 나중에 매매가 나오면 진짜 번호로 바꾼다.
  - 금액은 만원으로 와서 원으로 바꿔 넣는다. 면적은 표와 같게 소수 둘째 자리로 맞춘다.
  - 다시 돌려도 같은 거래는 한 줄이다. 뒤늦은 계약 해제는 다시 받을 때 cancelled 로 바뀐다.
  - 한 달치를 끝까지 못 받으면 그 달은 넣지 않고, 다른 달을 마저 돈 뒤 실패로 끝낸다.

알고 두는 한계: 같은 날·같은 층·같은 면적·같은 값의 거래 둘은 한 줄이 된다(API 가 동·호를 주지 않는다).
신고 내용이 고쳐져 옛 줄이 API 에서 사라져도 우리 표에는 남는다.

  python pipeline/jip_deals.py --gu 11110 --months 1 --dry   # DB 없이 모양만
  python pipeline/jip_deals.py --months 3                    # 서울 전체, 이번 달까지 석 달
  python pipeline/jip_deals.py --months 25                   # 처음 한 번, 2년치
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
import time
from collections import Counter
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from xml.etree import ElementTree as ET

import requests

BASE = "https://apis.data.go.kr/1613000"
URLS = {
    "sale": f"{BASE}/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev",
    "rent": f"{BASE}/RTMSDataSvcAptRent/getRTMSDataSvcAptRent",
}
ROWS = 1000
SLEEP = 0.12
CHUNK = 500

SEOUL = {
    "11110": "종로구", "11140": "중구", "11170": "용산구", "11200": "성동구", "11215": "광진구",
    "11230": "동대문구", "11260": "중랑구", "11290": "성북구", "11305": "강북구", "11320": "도봉구",
    "11350": "노원구", "11380": "은평구", "11410": "서대문구", "11440": "마포구", "11470": "양천구",
    "11500": "강서구", "11530": "구로구", "11545": "금천구", "11560": "영등포구", "11590": "동작구",
    "11620": "관악구", "11650": "서초구", "11680": "강남구", "11710": "송파구", "11740": "강동구",
}


class Denied(Exception):
    """키나 활용신청 문제, 하루 한도 초과. 더 불러도 소용없으므로 바로 멈춘다."""


class Broken(Exception):
    """이 달은 못 받았다. 다른 달은 계속한다."""


# ── 값 읽기 ────────────────────────────────────────────────────────────────

def won(s: str | None) -> int | None:
    """'325,000'(만원) → 3250000000(원)"""
    t = (s or "").replace(",", "").strip()
    return int(t) * 10_000 if re.fullmatch(r"\d+", t) else None


def whole(s: str | None) -> int | None:
    t = (s or "").strip()
    return int(t) if re.fullmatch(r"-?\d+", t) else None


def area(s: str | None) -> str | None:
    """표의 numeric(7,2) 와 같게 반올림한 글자. 겹치는 거래를 가리는 열쇠라 DB 와 어긋나면 안 된다."""
    try:
        v = Decimal((s or "").strip()).quantize(Decimal("0.01"), ROUND_HALF_UP)
    except InvalidOperation:
        return None
    return str(v) if v > 0 else None


def day(r: dict) -> str | None:
    try:
        return dt.date(int(r["dealYear"]), int(r["dealMonth"]), int(r["dealDay"])).isoformat()
    except (KeyError, ValueError):
        return None


def norm(name: str | None) -> str:
    """단지 이름 견주기용. 괄호·띄어쓰기·끝의 '아파트' 를 뗀다."""
    t = re.sub(r"[\s()\[\]·.,\-]", "", name or "").lower()
    return re.sub(r"아파트$", "", t) or t


def months_back(n: int, today: dt.date) -> list[str]:
    """이번 달부터 거꾸로 n 달. ['202612', '202611', …]"""
    k = today.year * 12 + today.month - 1
    return [f"{(k - i) // 12}{(k - i) % 12 + 1:02d}" for i in range(n)]


def place(r: dict, gu: str) -> dict:
    return {"name": (r.get("aptNm") or "").strip(), "sigungu_code": gu, "dong": (r.get("umdNm") or "").strip() or None,
            "jibun": (r.get("jibun") or "").strip() or None, "build_year": whole(r.get("buildYear"))}


def to_sale(r: dict) -> dict | None:
    d = {"area_m2": area(r.get("excluUseAr")), "floor": whole(r.get("floor")), "deal_date": day(r),
         "price": won(r.get("dealAmount")), "cancelled": bool((r.get("cdealType") or "").strip()),
         "direct": (r.get("dealingGbn") or "").strip() == "직거래"}
    return d if d["area_m2"] and d["deal_date"] and d["price"] else None


def to_rent(r: dict) -> dict | None:
    # 월세가 비어 있으면 전세로 넘겨짚지 않고 버린다(전세는 '0' 으로 온다).
    d = {"area_m2": area(r.get("excluUseAr")), "floor": whole(r.get("floor")), "deal_date": day(r),
         "deposit": won(r.get("deposit")), "monthly": won(r.get("monthlyRent")),
         "renewal": (r.get("contractType") or "").strip() == "갱신"}
    return d if d["area_m2"] and d["deal_date"] and d["deposit"] is not None and d["monthly"] is not None else None


SALE_KEY = ("complex_id", "area_m2", "floor", "deal_date", "price")
RENT_KEY = ("complex_id", "area_m2", "floor", "deal_date", "deposit", "monthly")


def dedupe(rows: list[dict], key: tuple, flag: str) -> list[dict]:
    """한 번에 넣는 묶음에 같은 열쇠가 둘이면 Postgres 가 거절한다. 하나로 줄이되, flag(해제·갱신)가 꺼진 쪽을 남긴다.
    해제했다가 같은 값으로 다시 신고한 거래가 해제로 남지 않게."""
    out: dict[tuple, dict] = {}
    for r in rows:
        k = tuple(r[c] for c in key)
        if k not in out or (out[k][flag] and not r[flag]):
            out[k] = r
    return list(out.values())


# ── 단지 맞추기 ────────────────────────────────────────────────────────────

def rent_seq(p: dict) -> str:
    return f"r:{p['sigungu_code']}:{p['dong'] or ''}:{p['jibun'] or ''}:{norm(p['name'])}"


def match(p: dict, known: list[dict]) -> dict | None:
    """known(같은 구의 단지들)에서 p 와 같은 단지. 확실하지 않으면 None."""
    if p["jibun"]:
        near = [c for c in known if c["dong"] == p["dong"] and c["jibun"] == p["jibun"]]
        same = [c for c in near if norm(c["name"]) == norm(p["name"])]
        if len(same) == 1:
            return same[0]
        if same:
            # 지번·이름이 같은데 번호가 둘 이상이면 지은 해로 가른다.
            by_year = [c for c in same if c["build_year"] == p["build_year"]]
            return by_year[0] if len(by_year) == 1 else None
        # 지번이 같고 이름만 조금 다르다('은마' / '은마 1차'). 후보가 하나이고 지은 해가 같을 때만 믿는다.
        if len(near) == 1 and p["build_year"] and near[0]["build_year"] == p["build_year"]:
            return near[0]
        return None
    same = [c for c in known if c["dong"] == p["dong"] and norm(c["name"]) == norm(p["name"])]
    return same[0] if len(same) == 1 else None


def plan_complexes(sales: list[dict], rents: list[dict], known: list[dict], gu: str):
    """받은 줄을 단지에 맞춘다. (바꿀 번호 {id: 진짜 번호}, 넣거나 고칠 단지, 매매 줄의 번호, 전월세 줄의 번호)"""
    book = {c["apt_seq"]: dict(c) for c in known}
    promote: dict[int, str] = {}
    write: dict[str, dict] = {}
    sale_seq, rents_seq = [], []

    def put(seq: str, p: dict):
        old = book.get(seq, {})
        # 빈 값으로 있던 값을 지우지 않는다.
        new = {"apt_seq": seq, **{k: (v if v is not None else old.get(k)) for k, v in p.items()}}
        if any(old.get(k) != v for k, v in new.items()):
            book[seq] = {**old, **new}
            write[seq] = new

    for r in sorted(range(len(sales)), key=lambda i: day(sales[i]) or ""):  # 가장 최근 거래의 이름이 남게
        p, seq = place(sales[r], gu), (sales[r].get("aptSeq") or "").strip()
        if not seq or not p["name"]:
            sale_seq.append((r, None))
            continue
        if seq not in book:
            tmp = match(p, [c for c in book.values() if c["apt_seq"].startswith("r:") and c.get("id")])
            if tmp:
                promote[tmp["id"]] = seq
                del book[tmp["apt_seq"]]
                book[seq] = {**tmp, "apt_seq": seq}
        put(seq, p)
        sale_seq.append((r, seq))

    cache: dict[tuple, str] = {}
    for r in rents:
        p = place(r, gu)
        if not p["name"]:
            rents_seq.append(None)
            continue
        k = tuple(p.values())
        if k not in cache:
            real = [c for c in book.values() if not c["apt_seq"].startswith("r:")]
            hit = match(p, real)
            cache[k] = hit["apt_seq"] if hit else rent_seq(p)
            if not hit:
                put(cache[k], p)
        rents_seq.append(cache[k])
    return promote, list(write.values()), [s for _, s in sorted(sale_seq, key=lambda x: x[0])], rents_seq


# ── 받기 ───────────────────────────────────────────────────────────────────

DENIED = {"20": "활용신청이 안 됐거나 아직 승인 전", "22": "하루 호출 한도 초과", "30": "등록되지 않은 키(활용신청 확인)",
          "31": "기한이 지난 키"}


def read(body: str) -> tuple[list[dict], int]:
    """응답 글 → (줄들, 전체 건수)"""
    try:
        root = ET.fromstring(body.strip())
    except ET.ParseError:
        raise Broken(f"XML 이 아니다: {re.sub(r'<[^>]+>', ' ', body)[:80].strip()!r}") from None
    code = (root.findtext(".//returnReasonCode") or root.findtext(".//resultCode") or "").strip()
    msg = (root.findtext(".//returnAuthMsg") or root.findtext(".//resultMsg") or "").strip()
    if code in DENIED:
        raise Denied(f"{DENIED[code]} ({code} {msg})")
    if code not in ("00", "000"):
        raise Broken(f"오류 {code or '코드 없음'} {msg}")
    rows = [{c.tag: (c.text or "").strip() for c in it} for it in root.iter("item")]
    total = whole(root.findtext(".//totalCount"))
    if total is None:
        raise Broken("totalCount 가 없다")
    return rows, total


def call(session, key: str, kind: str, gu: str, ym: str, page: int) -> tuple[list[dict], int]:
    last = ""
    for attempt in range(3):
        if attempt:
            time.sleep(3 * attempt)
        try:
            r = session.get(URLS[kind], params={"serviceKey": key, "LAWD_CD": gu, "DEAL_YMD": ym,
                                                "pageNo": page, "numOfRows": ROWS}, timeout=30)
        except requests.RequestException as e:
            last = type(e).__name__  # 메시지에는 키가 든 주소가 섞여 나오므로 이름만 적는다
            continue
        time.sleep(SLEEP)
        if r.status_code in (401, 403):
            raise Denied(f"HTTP {r.status_code} — 활용신청이 안 됐거나 키가 맞지 않는다")
        if r.status_code != 200:
            last = f"HTTP {r.status_code}"
            continue
        try:
            return read(r.content.decode("utf-8", "replace"))
        except Broken as e:
            last = str(e)
    raise Broken(last)


def fetch(session, key: str, kind: str, gu: str, ym: str) -> list[dict]:
    rows, page = [], 1
    while True:
        got, total = call(session, key, kind, gu, ym, page)
        rows += got
        if len(rows) >= total:
            return rows
        if not got:
            raise Broken(f"{total}건 가운데 {len(rows)}건만 왔다")
        page += 1


# ── 넣기 ───────────────────────────────────────────────────────────────────

COLS = "id,apt_seq,name,sigungu_code,dong,jibun,build_year"


def load_complexes(sb, gu: str) -> list[dict]:
    out: list[dict] = []
    while True:  # 한 번에 1000줄까지만 온다
        got = (sb.table("jip_complexes").select(COLS).eq("sigungu_code", gu).order("id")
               .range(len(out), len(out) + 999).execute().data or [])
        out += got
        if len(got) < 1000:
            return out


def upsert(sb, table: str, rows: list[dict], conflict: str) -> None:
    for i in range(0, len(rows), CHUNK):
        sb.table(table).upsert(rows[i:i + CHUNK], on_conflict=conflict, returning="minimal").execute()


def attach(rows: list[dict], seqs: list[str | None], conv, ids: dict[str, int]) -> list[dict]:
    out = []
    for r, seq in zip(rows, seqs):
        d = conv(r)
        if d and seq in ids:
            out.append({"complex_id": ids[seq], **d})
    return out


def save(sb, gu: str, sales: list[dict], rents: list[dict]) -> tuple[int, int, int]:
    promote, comps, s_seq, r_seq = plan_complexes(sales, rents, load_complexes(sb, gu), gu)
    for cid, seq in promote.items():
        sb.table("jip_complexes").update({"apt_seq": seq}).eq("id", cid).execute()
    upsert(sb, "jip_complexes", comps, "apt_seq")
    ids = {c["apt_seq"]: c["id"] for c in load_complexes(sb, gu)}
    s = dedupe(attach(sales, s_seq, to_sale, ids), SALE_KEY, "cancelled")
    r = dedupe(attach(rents, r_seq, to_rent, ids), RENT_KEY, "renewal")
    upsert(sb, "jip_sales", s, ",".join(SALE_KEY))
    upsert(sb, "jip_rents", r, ",".join(RENT_KEY))
    return len(comps), len(s), len(r)


def show(sales: list[dict], rents: list[dict], gu: str) -> None:
    """--dry 에서 응답 모양이 짐작과 맞는지 본다."""
    for label, rows, conv in (("매매", sales, to_sale), ("전월세", rents, to_rent)):
        if not rows:
            continue
        print(f"  {label} 칸: {', '.join(sorted(set().union(*rows)))}")
        print(f"  {label} 읽은 줄 {sum(1 for r in rows if conv(r))}/{len(rows)}, 예: {conv(rows[0])}")
    print("  거래유형", dict(Counter(r.get("dealingGbn") for r in sales)),
          "해제", dict(Counter(r.get("cdealType") for r in sales)),
          "계약구분", dict(Counter(r.get("contractType") for r in rents)))
    _, comps, _, seqs = plan_complexes(sales, rents, [], gu)
    print(f"  단지 {len(comps)}곳, 전월세 가운데 매매 단지에 맞은 줄 {sum(1 for s in seqs if s and not s.startswith('r:'))}/{len(seqs)}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gu", default="", help="시군구 코드(쉼표로 여럿). 비우면 서울 25개 구")
    ap.add_argument("--months", type=int, default=3, help="이번 달부터 거꾸로 몇 달")
    ap.add_argument("--dry", action="store_true", help="DB 를 건드리지 않고 받은 모양만 본다")
    # probe.yml 은 인자를 한 덩어리로 넘긴다("--gu 11110 --months 1 --dry"). 그럴 때는 나눠 읽는다.
    argv = sys.argv[1].split() if len(sys.argv) == 2 and " " in sys.argv[1] else sys.argv[1:]
    a = ap.parse_args(argv)
    gus = [g.strip() for g in a.gu.split(",") if g.strip()] or list(SEOUL)
    bad = [g for g in gus if g not in SEOUL]
    if bad:
        sys.exit(f"서울 구 코드가 아니다: {bad}")
    if a.months < 1:
        sys.exit("--months 는 1 이상")
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    if not key:
        sys.exit("DATA_GO_KR_KEY 가 없다")

    sb = None
    if not a.dry:
        from supabase import create_client
        sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])

    yms = months_back(a.months, dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date())
    session, failed = requests.Session(), []
    n_sale = n_rent = 0
    for gu in gus:
        got: dict[str, list[dict]] = {"sale": [], "rent": []}
        for kind in got:
            for ym in yms:
                try:
                    rows = fetch(session, key, kind, gu, ym)
                    conv = to_sale if kind == "sale" else to_rent
                    if rows and not any(conv(r) for r in rows):
                        raise Broken(f"{len(rows)}건이 왔지만 한 줄도 읽지 못했다(칸 이름이 바뀌었나)")
                    got[kind] += rows
                except Denied as e:
                    sys.exit(f"멈춤: {kind} {e}")
                except Broken as e:
                    failed.append(f"{SEOUL[gu]} {ym} {kind}")
                    print(f"  {failed[-1]} 실패: {e}", flush=True)
        n_sale += len(got["sale"])
        n_rent += len(got["rent"])
        print(f"{SEOUL[gu]} {yms[-1]}~{yms[0]}: 매매 {len(got['sale'])}, 전월세 {len(got['rent'])}", flush=True)
        if a.dry:
            show(got["sale"], got["rent"], gu)
        else:
            c, s, r = save(sb, gu, got["sale"], got["rent"])
            print(f"  저장: 단지 {c}(새로 넣거나 고침), 매매 {s}, 전월세 {r}", flush=True)
    print(f"끝: 매매 {n_sale}건, 전월세 {n_rent}건, 실패 {len(failed)}")
    if failed:
        sys.exit("받지 못한 달이 있다: " + ", ".join(failed))


if __name__ == "__main__":
    main()
