"""
collect.py — 전국 약국·병의원·응급의료기관과 공휴일을 받아 yakguk_places, kr_holidays 에 넣는다(docs/YAKGUK-JIP-PLAN.md).

공공데이터포털 API 넷. 키는 DATA_GO_KR_KEY 하나지만 활용신청은 API 마다 따로 해야 한다.
  약국      국립중앙의료원_전국 약국 정보 조회 서비스        data.go.kr/data/15000576
  병의원    국립중앙의료원_전국 병·의원 찾기 서비스          data.go.kr/data/15000736
  응급실    국립중앙의료원_전국 응급의료기관 정보 조회 서비스 data.go.kr/data/15000563
  공휴일    한국천문연구원_특일 정보                        data.go.kr/data/15012690

  python yakguk/collect.py --check              # API 넷을 한 번씩만 불러 활용신청이 됐는지 본다(DB 안 씀)
  python yakguk/collect.py --dry                # 다 받아 보고 DB 에는 쓰지 않는다
  python yakguk/collect.py                      # 다 받아 넣는다
  python yakguk/collect.py --only pharmacy,holidays

실시간 병상은 여기서 받지 않는다. 몇 분마다 바뀌는 값이라 화면이 그때그때 부른다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import sys
import time
from urllib.parse import quote
from xml.etree import ElementTree as ET

import requests

BASE = "https://apis.data.go.kr/"
PLACES = {
    "pharmacy": ("약국", "B552657/ErmctInsttInfoInqireService/getParmacyFullDown"),
    "hospital": ("병의원", "B552657/HsptlAsembySearchService/getHsptlMdcncFullDown"),
    "emergency": ("응급실", "B552657/ErmctInfoInqireService/getEgytListInfoInqire"),
}
HOLIDAYS = ("공휴일", "B090041/openapi/service/SpcdeInfoService/getRestDeInfo")
KINDS = [*PLACES, "holidays"]
PAGE = 1000
CHUNK = 500
TRIES = 10
EMPTY_TRIES = 5  # 빈 쪽을 다시 부르는 횟수
EMPTY_WAIT = 5   # 그 사이 쉬는 초(번째마다 곱해 늘린다)
DB_WAITS = (5, 20, 60, 120)  # DB 가 바빠 제때 못 답하면 이만큼씩 쉬었다 다시 한다(초)
SHORT_OK = 10    # 끝 쪽을 지났을 때 봐주는 모자란 건수(전체의 0.1% 안에서)
KST = dt.timezone(dt.timedelta(hours=9))

# web/lib/geo.ts SIDO_ALIAS 와 같게. 시·도 이름이 어긋나면 지역 쪽에서 빠진다.
SIDO = [
    (r"서울", "서울특별시"), (r"부산", "부산광역시"), (r"대구", "대구광역시"), (r"인천", "인천광역시"),
    (r"대전", "대전광역시"), (r"울산", "울산광역시"), (r"세종", "세종특별자치시"), (r"경기", "경기도"),
    (r"강원", "강원특별자치도"), (r"충청북|충북", "충청북도"), (r"충청남|충남", "충청남도"),
    (r"전라북|전북", "전북특별자치도"), (r"경상북|경북", "경상북도"), (r"경상남|경남", "경상남도"),
    (r"제주", "제주특별자치도"), (r"광주|전라남|전남", "전남광주통합특별시"),
]
_DONG = re.compile(r"[가-힣]+\d*(?:[·.]\d+)*(?:동|읍|면|가|리)")


class ApiError(RuntimeError):
    """다시 불러도 같은 답이 오는 오류(활용신청 안 됨, 키 틀림, 한도 넘김)."""


# ── 받은 글 읽기 ───────────────────────────────────────────────────────────

def parse_area(addr: str | None) -> tuple[str | None, str | None, str | None]:
    """주소 → (시·도, 시·군·구, 읍·면·동). 도로명 주소의 동은 끝 괄호에 있다: '… 테헤란로 1 (역삼동, 어느빌딩)'."""
    t = re.sub(r"\s+", " ", addr or "").strip()
    toks = re.sub(r"\([^)]*\)?", " ", t).split()
    sido = next((name for pat, name in SIDO if toks and re.match(pat, toks[0])), None)
    if not sido:
        return None, None, None
    i, sgg = 1, []
    # 세종은 시·군·구가 없다. 구가 있는 시는 '성남시 분당구' 처럼 둘을 붙인다.
    if sido != "세종특별자치시" and len(toks) > 1 and re.fullmatch(r"[가-힣]+[시군구]", toks[1]):
        sgg, i = [toks[1]], 2
        if toks[1].endswith("시") and len(toks) > 2 and re.fullmatch(r"[가-힣]+구", toks[2]):
            sgg, i = [toks[1], toks[2]], 3
    dong = None
    if len(toks) > i and re.fullmatch(_DONG, toks[i]) and not toks[i].endswith("리"):
        dong = toks[i]
    else:
        for inner in re.findall(r"\(([^)]*)\)?", t):
            first = next((x.strip() for x in re.split(r"[,\s]+", inner) if x.strip()), "")
            if re.fullmatch(_DONG, first):
                dong = first
                break
    return sido, " ".join(sgg) or None, dong


def hhmm(v: str | None, last: int) -> str | None:
    """'900' → '0900'. 자정을 넘겨 닫는 곳은 2600 처럼 온다. 말이 안 되는 값은 버린다."""
    v = (v or "").strip().replace(":", "")
    if not re.fullmatch(r"\d{3,4}", v):
        return None
    v = v.zfill(4)
    return v if int(v[2:]) < 60 and int(v) <= last else None


def parse_hours(r: dict) -> dict[str, list[str]]:
    """dutyTime1s/1c … 8s/8c → {"1": ["0900", "1800"], …}. 1~7 = 월~일, 8 = 공휴일. 모르면 넣지 않는다."""
    out = {}
    for d in range(1, 9):
        s, c = hhmm(r.get(f"dutyTime{d}s"), 2359), hhmm(r.get(f"dutyTime{d}c"), 3000)
        if s and c and s != c:
            out[str(d)] = [s, c]
    return out


def coord(v: str | None, lo: float, hi: float) -> float | None:
    try:
        f = float(v or "")
    except ValueError:
        return None
    return f if lo <= f <= hi else None


def to_place(kind: str, r: dict, now: str) -> dict | None:
    """API 한 줄 → yakguk_places 한 줄. 기관 ID 나 이름이 없으면 버린다."""
    hpid, name = (r.get("hpid") or "").strip(), (r.get("dutyName") or "").strip()
    if not hpid or not name:
        return None
    addr = (r.get("dutyAddr") or "").strip() or None
    sido, sgg, dong = parse_area(addr)
    lat, lng = coord(r.get("wgs84Lat"), 32, 39.5), coord(r.get("wgs84Lon"), 124, 132.5)
    if lat is None or lng is None:
        lat = lng = None
    # 응급실은 대표 전화보다 응급실 전화(dutyTel3)가 먼저다.
    tel = (kind == "emergency" and r.get("dutyTel3")) or r.get("dutyTel1") or None
    return {
        "kind": kind, "source_id": hpid, "name": name, "addr": addr, "tel": tel,
        "sido": sido, "sigungu": sgg, "dong": dong, "lat": lat, "lng": lng,
        "hours": parse_hours(r), "fetched_at": now,
    }


def to_holidays(rows: list[dict]) -> list[dict]:
    """쉬는 날만. 같은 날에 이름이 둘이면(어린이날·부처님오신날) 한 줄로 잇는다."""
    days: dict[str, list[str]] = {}
    for r in rows:
        d, name = r.get("locdate") or "", (r.get("dateName") or "").strip()
        if r.get("isHoliday") != "Y" or not re.fullmatch(r"\d{8}", d) or not name:
            continue
        names = days.setdefault(f"{d[:4]}-{d[4:6]}-{d[6:]}", [])
        if name not in names:
            names.append(name)
    return [{"day": d, "name": "·".join(n)} for d, n in sorted(days.items())]


def parse_xml(text: str) -> tuple[list[dict], int]:
    """응답 → (줄들, 전체 건수). 포털이 내는 오류는 ApiError 로."""
    root = ET.fromstring(text.strip())
    code = (root.findtext(".//returnReasonCode") or root.findtext(".//resultCode") or "").strip()
    if code.lstrip("0"):
        msg = root.findtext(".//returnAuthMsg") or root.findtext(".//resultMsg") or root.findtext(".//resultMag") or ""
        raise ApiError(f"오류 {code} {msg.strip()}")
    total = root.findtext(".//totalCount")
    if total is None:
        raise ApiError("전체 건수(totalCount)가 없는 응답")
    return [{c.tag: (c.text or "").strip() for c in it} for it in root.iter("item")], int(total)


# ── 부르기 ────────────────────────────────────────────────────────────────

def mask(text, key: str) -> str:
    t = re.sub(r"(?i)serviceKey=[^&\s)]+", "serviceKey=***", str(text))
    return t.replace(key, "***").replace(quote(key, safe=""), "***") if key else t


def fetch(key: str, path: str, **params) -> tuple[list[dict], int]:
    # 포털이 답 없이 연결을 끊는 일이 잦다(2026-12-25: 세 번에 한 번꼴, 한 번에 15초쯤). 다시 부르면 온다.
    last = ""
    for attempt in range(TRIES):
        if attempt:
            time.sleep(min(3 * attempt, 15))
        try:
            r = requests.get(BASE + path, params={"serviceKey": key, **params}, timeout=60)
            if r.status_code in (400, 401, 403, 404):
                why = re.findall(r"<(?:errMsg|returnAuthMsg|returnReasonCode)>\s*([^<]+)", r.text)
                raise ApiError(f"HTTP {r.status_code} {mask(' '.join(why) or r.text, key).strip()[:160]}")
            r.raise_for_status()
            return parse_xml(r.content.decode("utf-8", "replace"))
        except (requests.RequestException, ET.ParseError) as e:
            last = f"{type(e).__name__}: {mask(e, key)[:160]}"
            print(f"  다시 부른다({attempt + 1}번째 실패) — {last}")
    raise RuntimeError(f"{TRIES}번 불러도 받지 못했다 — {last}")


def fetch_all(key: str, path: str) -> list[dict]:
    """끝 쪽까지. 받은 수가 전체 건수에 못 미치면 멈춘다(덜 받은 자료로 없는 기관을 지우지 않게)."""
    rows, total, page, empty = [], 0, 1, 0
    while not total or len(rows) < total:
        t0 = time.monotonic()
        got, n = fetch(key, path, pageNo=page, numOfRows=PAGE)
        print(f"  {page}쪽 {len(got)}건 {time.monotonic() - t0:.1f}초")
        # 포털이 가끔 "0건, 전체 0건"으로 답한다(2026-12-26 병의원 12쪽: 그 값을 믿어 79,029곳 가운데 11,000곳만 넣고
        # 성공으로 끝났다). 전체 건수는 본 것 가운데 가장 큰 값으로 두고, 빈 쪽은 같은 쪽을 다시 부른다.
        total = max(total, n)
        if not got:
            empty += 1
            if empty > EMPTY_TRIES:
                break
            time.sleep(EMPTY_WAIT * empty)
            continue
        empty = 0
        rows += got
        page += 1
        time.sleep(0.1)
    short = total - len(rows)
    # 80쪽을 받는 40분 사이 포털 자료가 바뀌어 첫 쪽의 전체 건수보다 한두 건 적게 오는 일이 있다
    # (2026-12-31 병의원: 79,045건 가운데 79,044건). 여기 오면 빈 쪽이 이어진 것이고, 중간 쪽이 빠졌다면 한 쪽(1,000건)
    # 넘게 모자라다. 모자란 게 아주 적으면 받은 대로 쓴다. 한꺼번에 많이 사라지는 것은 save_places 가 따로 막는다.
    if rows and 0 < short <= min(SHORT_OK, total // 1000):
        print(f"  전체 {total}건 가운데 {short}건 모자라지만 끝 쪽을 지났다 — 받은 {len(rows)}건으로 간다")
        return rows
    if short > 0 or not rows:
        raise RuntimeError(f"전체 {total}건 가운데 {len(rows)}건만 받았다")
    return rows


def fetch_holidays(key: str, today: dt.date) -> list[dict]:
    """올해와 내년. 달마다 부른다(solMonth 가 필수 칸이다). 내년 것은 아직 없을 수 있다."""
    rows = []
    for y in (today.year, today.year + 1):
        for m in range(1, 13):
            rows += fetch(key, HOLIDAYS[1], solYear=y, solMonth=f"{m:02d}", numOfRows=50)[0]
    out = to_holidays(rows)
    if not any(h["day"].startswith(str(today.year)) for h in out):
        raise RuntimeError("올해 공휴일이 하나도 없다")
    return out


# ── 넣기 ──────────────────────────────────────────────────────────────────

def busy(e: Exception) -> bool:
    """잠깐 뒤에 다시 하면 되는 DB 탈인가: 시간 초과(57014)·연결 모자람(53…)·5xx·끊긴 연결. 열쇠가 틀린 것 같은 탈은 아니다."""
    code = str(getattr(e, "code", None) or "")
    return code.startswith(("5", "08", "40P01", "PGRST00")) or type(e).__module__.split(".")[0] in ("httpx", "httpcore")


def db_call(make):
    """make() 가 만든 요청을 DB 에 시킨다. DB 는 다른 사이트와 같이 쓴다 — 저쪽이 큰 자료를 넣는 동안 시간 초과가 난다
    (2027-01-01). 40분 받은 자료를 버리지 않게 쉬었다 다시 한다. 여기서 시키는 일은 되풀이해도 결과가 같다."""
    for wait in (*DB_WAITS, None):
        try:
            return make().execute()
        except Exception as e:
            if wait is None or not busy(e):
                raise
            print(f"  DB 가 바쁘다({str(getattr(e, 'code', None) or type(e).__name__)}). {wait}초 쉬었다 다시 한다", flush=True)
            time.sleep(wait)


def save_places(sb, kind: str, rows: list[dict], now: str) -> None:
    for i in range(0, len(rows), CHUNK):
        db_call(lambda: sb.table("yakguk_places").upsert(rows[i:i + CHUNK], on_conflict="kind,source_id"))
    # 이번에 오지 않은 기관은 문을 닫은 곳이다. 한꺼번에 많이 사라졌으면 자료 쪽 탈로 보고 지우지 않는다.
    old = db_call(lambda: sb.table("yakguk_places").select("id", count="exact").eq("kind", kind).lt("fetched_at", now).limit(1)).count or 0
    if old > max(20, len(rows) // 10):
        raise RuntimeError(f"사라진 곳이 {old}곳이라 지우지 않았다 — 자료를 확인할 것")
    if old:
        db_call(lambda: sb.table("yakguk_places").delete().eq("kind", kind).lt("fetched_at", now))
    print(f"  저장 {len(rows)}곳, 없어져 지운 곳 {old}")


def check(key: str) -> list[str]:
    bad = []
    today = dt.datetime.now(KST).date()
    for kind in KINDS:
        label, path = PLACES.get(kind, HOLIDAYS)
        params = {"solYear": today.year, "solMonth": "01"} if kind == "holidays" else {"pageNo": 1, "numOfRows": 1}
        try:
            rows, total = fetch(key, path, **params)
            print(f"{label}: 됨. 전체 {total}건. 칸: {', '.join(sorted(rows[0])) if rows else '없음'}")
        except RuntimeError as e:
            bad.append(kind)
            print(f"{label}: 안 됨 — {e}")
    return bad


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="API 넷이 열려 있는지만 본다")
    ap.add_argument("--dry", action="store_true", help="DB 에 쓰지 않는다")
    ap.add_argument("--only", default=",".join(KINDS), help="쉼표로: " + ",".join(KINDS))
    # probe.yml 은 인자를 한 덩어리로 넘긴다("--dry --only pharmacy").
    a = ap.parse_args(" ".join(sys.argv[1:]).split())
    only = a.only.split(",")
    if set(only) - set(KINDS):
        ap.error(f"--only 는 {','.join(KINDS)} 가운데서")
    key = os.environ.get("DATA_GO_KR_KEY", "").strip()
    if not key:
        sys.exit("DATA_GO_KR_KEY 가 없다")
    if a.check:
        sys.exit(1 if check(key) else 0)

    sb = None
    if not a.dry:
        from supabase import create_client
        sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    bad = []
    # 하나가 안 돼도 나머지는 받는다. 끝에 실패로 끝내 알림이 가게 한다.
    for kind in only:
        label, path = PLACES.get(kind, HOLIDAYS)
        print(label)
        try:
            if kind == "holidays":
                days = fetch_holidays(key, dt.datetime.now(KST).date())
                print(f"  {len(days)}일: {days[0]['day']} ~ {days[-1]['day']}")
                if sb:
                    db_call(lambda: sb.table("kr_holidays").upsert(days, on_conflict="day"))
                continue
            got = [p for p in (to_place(kind, r, now) for r in fetch_all(key, path)) if p]
            # 같은 기관이 두 번 오면 upsert 한 묶음이 통째로 실패한다. 뒤엣것만 둔다.
            rows = list({p["source_id"]: p for p in got}.values())
            print(f"  {len(rows)}곳. 좌표 없음 {sum(p['lat'] is None for p in rows)}, 시·군·구 모름 "
                  f"{sum(p['sigungu'] is None for p in rows)}, 동 모름 {sum(p['dong'] is None for p in rows)}, "
                  f"영업시간 없음 {sum(not p['hours'] for p in rows)}, 공휴일 여는 곳 {sum('8' in p['hours'] for p in rows)}")
            if sb:
                save_places(sb, kind, rows, now)
        except Exception as e:  # noqa: BLE001
            bad.append(label)
            print(f"  실패: {type(e).__name__}: {mask(e, key)[:300]}")
    if bad:
        sys.exit("못 받은 것: " + ", ".join(bad))


if __name__ == "__main__":
    main()
