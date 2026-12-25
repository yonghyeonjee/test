"""
jip_deals.py — 서울·경기·인천 아파트 매매·전월세 실거래가를 받아 jip_complexes·jip_sales·jip_rents 에 넣는다(2026-12-25).

국토교통부 실거래가 API(공공데이터포털, 키는 DATA_GO_KR_KEY, API 마다 활용신청 필요). 구 하나·계약월 하나씩 부른다.
  매매 상세  https://www.data.go.kr/data/15126468/openapi.do
  전월세     https://www.data.go.kr/data/15126474/openapi.do

  - 단지는 매매·전월세 응답에 함께 오는 단지 번호(aptSeq)로 묶는다. 번호가 없는 줄은 넣지 않고 몇 건인지 적는다.
  - 금액은 만원으로 와서 원으로 바꿔 넣는다. 면적은 표와 같게 소수 둘째 자리로 맞춘다.
  - 다시 돌려도 같은 거래는 한 줄이다. 뒤늦은 계약 해제는 다시 받을 때 cancelled 로 바뀐다.
  - 한 달치를 끝까지 못 받으면 그 달은 넣지 않고, 다른 달을 마저 돈 뒤 실패로 끝낸다.

알고 두는 한계: 같은 날·같은 층·같은 면적·같은 값의 거래 둘은 한 줄이 된다(API 가 동·호를 주지 않는다).
신고 내용이 고쳐져 옛 줄이 API 에서 사라져도 우리 표에는 남는다.

  python jip/jip_deals.py --gu 11110 --months 1 --dry   # DB 없이 모양만
  python jip/jip_deals.py --months 3                    # 모든 지역, 이번 달까지 석 달
  python jip/jip_deals.py --gu 경기 --months 25          # 처음 한 번, 2년치(시·도 이름이나 코드를 쉼표로 여럿)
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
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
TIMEOUT = (7, 60)   # 연결, 응답. GitHub 러너에 따라 포털에 연결이 아예 안 되는 때가 있어 연결은 짧게 기다린다
WORKERS = 4         # 한꺼번에 받는 달 수. 포털에 부담을 주지 않게 적게 둔다
MAX_AREA = 1000     # ㎡. 이 이상은 원자료의 오기로 보고 버린다(2026-12-25 용산구 전월세에 10만㎡ 넘는 줄이 있었다)
GIVE_UP = 3         # 이만큼 잇달아 못 받으면 멈춘다. 다시 돌리면 다른 러너가 잡힌다

SEOUL = {
    "11110": "종로구", "11140": "중구", "11170": "용산구", "11200": "성동구", "11215": "광진구",
    "11230": "동대문구", "11260": "중랑구", "11290": "성북구", "11305": "강북구", "11320": "도봉구",
    "11350": "노원구", "11380": "은평구", "11410": "서대문구", "11440": "마포구", "11470": "양천구",
    "11500": "강서구", "11530": "구로구", "11545": "금천구", "11560": "영등포구", "11590": "동작구",
    "11620": "관악구", "11650": "서초구", "11680": "강남구", "11710": "송파구", "11740": "강동구",
}
# 경기는 시·군, 구가 있는 시는 구 단위로 부른다. 부천(2024-01 구 부활)·화성(2026-02 구 신설)은 새 구 코드만 쓴다 —
# 2026-12-26 에 불러 보니 옛 코드(41190, 41590)는 지난 달 것도 비어 있고 새 코드에 지난 거래까지 들어 있었다.
GYEONGGI = {
    "41111": "수원시 장안구", "41113": "수원시 권선구", "41115": "수원시 팔달구", "41117": "수원시 영통구",
    "41131": "성남시 수정구", "41133": "성남시 중원구", "41135": "성남시 분당구", "41150": "의정부시",
    "41171": "안양시 만안구", "41173": "안양시 동안구",
    "41192": "부천시 원미구", "41194": "부천시 소사구", "41196": "부천시 오정구",
    "41210": "광명시", "41220": "평택시", "41250": "동두천시", "41271": "안산시 상록구", "41273": "안산시 단원구",
    "41281": "고양시 덕양구", "41285": "고양시 일산동구", "41287": "고양시 일산서구", "41290": "과천시", "41310": "구리시",
    "41360": "남양주시", "41370": "오산시", "41390": "시흥시", "41410": "군포시", "41430": "의왕시", "41450": "하남시",
    "41461": "용인시 처인구", "41463": "용인시 기흥구", "41465": "용인시 수지구", "41480": "파주시", "41500": "이천시",
    "41550": "안성시", "41570": "김포시",
    "41591": "화성시 만세구", "41593": "화성시 효행구", "41595": "화성시 병점구", "41597": "화성시 동탄구",
    "41610": "광주시", "41630": "양주시", "41650": "포천시", "41670": "여주시", "41800": "연천군", "41820": "가평군",
    "41830": "양평군",
}
# 인천은 2026-07-01 에 중구·동구가 제물포구·영종구로, 서구가 서해구·검단구로 바뀌었다. 옛 코드(28110, 28140, 28260)는
# 지난 달 것도 비어 있고 새 코드에 지난 거래까지 들어 있다(2026-12-26 확인).
INCHEON = {
    "28125": "제물포구", "28155": "영종구", "28177": "미추홀구", "28185": "연수구", "28200": "남동구", "28237": "부평구",
    "28245": "계양구", "28275": "서해구", "28290": "검단구", "28710": "강화군", "28720": "옹진군",
}
# 없어진 코드. 단지 번호(aptSeq)는 아직 이 앞자리로 오는 것이 많아, 이럴 때는 번호 대신 부른 코드를 믿는다.
RETIRED = {"28110", "28140", "28260", "41190", "41590"}
SIDOS = {"서울": SEOUL, "경기": GYEONGGI, "인천": INCHEON}
REGIONS = {code: (sido, name) for sido, codes in SIDOS.items() for code, name in codes.items()}  # 코드 → (시·도, 이름)


def label(code: str) -> str:
    return " ".join(REGIONS[code]) if code in REGIONS else code


def pick_codes(text: str, any_code: bool = False) -> list[str]:
    """--gu 값 → 코드들. 시·도 이름(서울)과 코드를 섞어 쓸 수 있다. 비면 모든 지역."""
    out: list[str] = []
    for g in (x.strip() for x in text.split(",")):
        if g in SIDOS:
            out += list(SIDOS[g])
        elif g in REGIONS or (any_code and len(g) == 5 and g.isdigit()):
            out.append(g)
        elif g:
            raise ValueError(f"모르는 지역: {g}")
    return list(dict.fromkeys(out)) or list(REGIONS)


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
    return str(v) if 0 < v < MAX_AREA else None


def day(r: dict) -> str | None:
    try:
        return dt.date(int(r["dealYear"]), int(r["dealMonth"]), int(r["dealDay"])).isoformat()
    except (KeyError, ValueError):
        return None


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
    해제했다가 같은 값으로 다시 신고한 거래가 해제로 남지 않게.
    units 는 같은 열쇠의 건수. 살아 있는 매매가 있으면 해제된 줄은 세지 않는다."""
    out: dict[tuple, dict] = {}
    n: Counter = Counter()
    for r in rows:
        k = tuple(r[c] for c in key)
        n[k, r[flag]] += 1
        if k not in out or (out[k][flag] and not r[flag]):
            out[k] = r
    return [{**r, "units": n[k, r[flag]] if flag == "cancelled" else n[k, True] + n[k, False]} for k, r in out.items()]


# ── 단지 ──────────────────────────────────────────────────────────────────

def seq_of(r: dict) -> str | None:
    """단지 번호. 이름이 없으면 단지로 만들 수 없으므로 함께 본다."""
    return (r.get("aptSeq") or "").strip() or None if (r.get("aptNm") or "").strip() else None


def gu_of(seq: str, gu: str) -> str:
    """단지가 있는 구. 옆 구 자료에 섞여 오는 단지가 있어(신당동 단지가 성동구 자료에) 번호 앞자리를 믿는다."""
    head = seq.split("-")[0]
    return head if len(head) == 5 and head.isdigit() and head not in RETIRED else gu


def plan_complexes(rows: list[dict], known: list[dict], gu: str) -> list[dict]:
    """새로 넣거나 고칠 단지. 이름이 여럿이면 가장 최근 거래의 것을 쓴다."""
    book = {c["apt_seq"]: c for c in known}
    latest: dict[str, dict] = {}
    for r in sorted(rows, key=lambda r: day(r) or ""):
        seq = seq_of(r)
        if seq:
            # 빈 값으로 있던 값을 지우지 않는다.
            old = latest.get(seq) or book.get(seq, {})
            latest[seq] = {"apt_seq": seq, **{k: (v if v is not None else old.get(k)) for k, v in place(r, gu_of(seq, gu)).items()}}
    return [c for seq, c in latest.items() if any(book.get(seq, {}).get(k) != v for k, v in c.items())]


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
                                                "pageNo": page, "numOfRows": ROWS}, timeout=TIMEOUT)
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


def attach(rows: list[dict], conv, ids: dict[str, int]) -> list[dict]:
    out = []
    for r in rows:
        d, seq = conv(r), seq_of(r)
        if d and seq in ids:
            out.append({"complex_id": ids[seq], **d})
    return out


def save(sb, gu: str, sales: list[dict], rents: list[dict]) -> tuple[int, int, int]:
    gus = sorted({gu} | {gu_of(seq, gu) for r in sales + rents if (seq := seq_of(r))})
    comps = plan_complexes(sales + rents, [c for g in gus for c in load_complexes(sb, g)], gu)
    upsert(sb, "jip_complexes", comps, "apt_seq")
    ids = {c["apt_seq"]: c["id"] for g in gus for c in load_complexes(sb, g)}
    s = dedupe(attach(sales, to_sale, ids), SALE_KEY, "cancelled")
    r = dedupe(attach(rents, to_rent, ids), RENT_KEY, "renewal")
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
    both = {seq_of(r) for r in sales} & {seq_of(r) for r in rents} - {None}
    print("  단지 번호 앞자리", dict(Counter((seq_of(r) or "-").split("-")[0] for r in sales + rents).most_common(4)),
          "동", ", ".join(d for d, _ in Counter(r.get("umdNm") for r in sales + rents).most_common(5)))
    print(f"  단지 {len(plan_complexes(sales + rents, [], gu))}곳(매매·전월세가 다 있는 곳 {len(both)})")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gu", default="", help="시군구 코드나 시·도 이름(쉼표로 여럿). 비우면 서울·경기·인천 모두")
    ap.add_argument("--any", action="store_true", help="표에 없는 코드도 받아 본다(--dry 와 함께. 새 행정구역 코드를 알아볼 때)")
    ap.add_argument("--months", type=int, default=3, help="이번 달부터 거꾸로 몇 달")
    ap.add_argument("--dry", action="store_true", help="DB 를 건드리지 않고 받은 모양만 본다")
    # probe.yml(script=../jip/jip_deals.py)은 인자를 한 덩어리로 넘긴다("--gu 11110 --months 1 --dry"). 그럴 때는 나눠 읽는다.
    argv = sys.argv[1].split() if len(sys.argv) == 2 and " " in sys.argv[1] else sys.argv[1:]
    a = ap.parse_args(argv)
    if a.any and not a.dry:
        sys.exit("--any 는 --dry 와 함께만 쓴다")
    try:
        gus = pick_codes(a.gu, a.any)
    except ValueError as e:
        sys.exit(str(e))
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
    session, failed, pool = requests.Session(), [], ThreadPoolExecutor(WORKERS)
    n_sale = n_rent = streak = 0
    for gu in gus:
        got: dict[str, list[dict]] = {"sale": [], "rent": []}
        jobs = {(kind, ym): pool.submit(fetch, session, key, kind, gu, ym) for kind in got for ym in yms}
        for kind in got:
            for ym in yms:
                try:
                    rows = jobs[kind, ym].result()
                    conv = to_sale if kind == "sale" else to_rent
                    if rows and not any(conv(r) for r in rows):
                        raise Broken(f"{len(rows)}건이 왔지만 한 줄도 읽지 못했다(칸 이름이 바뀌었나)")
                    got[kind] += rows
                    streak = 0
                except Denied as e:
                    pool.shutdown(wait=False, cancel_futures=True)
                    sys.exit(f"멈춤: {kind} {e} — {label(gu)}({gu})부터 다시 돌릴 것(앞의 지역은 저장됐다)")
                except Broken as e:
                    failed.append(f"{label(gu)} {ym} {kind}")
                    print(f"  {failed[-1]} 실패: {e}", flush=True)
                    streak += 1
                    if streak >= GIVE_UP:
                        pool.shutdown(wait=False, cancel_futures=True)
                        sys.exit(f"멈춤: {streak}번 잇달아 받지 못했다. {label(gu)}({gu})부터 다시 돌릴 것(앞의 지역은 저장됐다)")
        n_sale += len(got["sale"])
        n_rent += len(got["rent"])
        print(f"{label(gu)}({gu}) {yms[-1]}~{yms[0]}: 매매 {len(got['sale'])}, 전월세 {len(got['rent'])}, "
              f"단지 번호 없음 {sum(1 for r in got['sale'] + got['rent'] if not seq_of(r))}", flush=True)
        odd = [r for kind, conv in (("sale", to_sale), ("rent", to_rent)) for r in got[kind] if not conv(r)]
        if odd:
            print(f"  버린 줄 {len(odd)}, 예: " + ", ".join(
                f"{k}={odd[0].get(k)}" for k in ("aptNm", "excluUseAr", "dealAmount", "deposit", "monthlyRent")), flush=True)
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
