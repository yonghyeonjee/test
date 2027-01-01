"""
jobs.py — 채용 공고를 날마다 받아 job_ads 에 쌓는다(.github/workflows/company.yml).

  python company/jobs.py                      # 키가 있는 출처를 모두
  python company/jobs.py --only saramin       # 한 출처만
  python company/jobs.py --dry                # DB 에 쓰지 않고 받은 수만

출처와 필요한 키(GitHub Secrets·환경변수에만 둔다. 없으면 그 출처는 건너뛰고 끝까지 간다):
  work24        고용24 채용정보 목록       WORK24_KEY     기업회원 전용. 한 조건에 100건 × 1000쪽까지라 지역별로 나눠 받는다
  work24_open   고용24 공채속보 목록       WORK24_KEY     공채 기업 정보(job_companies)도 함께 받는다
  saramin       사람인 채용공고 API        SARAMIN_KEY    하루 500회, 한 번에 110건. 새로 올라온 공고만 따라간다

API 는 지금 떠 있는 공고만 준다. 그래서 날마다 받아 처음 본 날·마지막으로 본 날을 적고, 목록을 끝까지 받은 날에만
보이지 않은 공고에 사라진 날을 적는다(job_ads_finish). 공고 본문은 받지도 두지도 않는다 — 제목·분류·날짜·원문 주소뿐이다.

화면에 낼 때 지킬 것(출처의 이용 조건):
  고용24   공고마다 고용24 상세로 가는 버튼과 출처 표시를 둔다. 공공누리 4유형(출처 표시·비상업·변경 금지).
  사람인   "Powered by 취업 사람인" 과 http://www.saramin.co.kr 링크를 둔다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Callable, Iterator

sys.path.insert(0, str(Path(__file__).parent))
from db import Db  # noqa: E402
from nps import name_key  # noqa: E402

KST = dt.timezone(dt.timedelta(hours=9))
UA = "company-stats/1.0"

WORK24 = "https://www.work24.go.kr/cm/openApi/call/wk/"
WORK24_PAGE = 100            # display 최댓값
WORK24_MAX_PAGES = 1000      # startPage 최댓값
WORK24_MAX_CALLS = 3000      # 하루에 이보다 많이 부르지 않는다(문서에 한도가 없어서 스스로 정한 값)
SARAMIN = "https://oapi.saramin.co.kr/job-search"
SARAMIN_PAGE = 110           # count 최댓값
SARAMIN_MAX_CALLS = 450      # 하루 500회 가운데 여유를 남긴다
SARAMIN_LOOKBACK_DAYS = 3    # 며칠 전에 올라온 것까지 다시 훑나(하루 걸러도 빠지지 않게)

SIDO_KEYS = (("서울", "서울"), ("부산", "부산"), ("대구", "대구"), ("인천", "인천"), ("대전", "대전"), ("울산", "울산"), ("세종", "세종"),
             ("경기", "경기"), ("강원", "강원"), ("충청북", "충북"), ("충북", "충북"), ("충청남", "충남"), ("충남", "충남"),
             ("전라북", "전북"), ("전북", "전북"), ("전남광주", "전남광주"), ("광주", "전남광주"), ("전라남", "전남광주"), ("전남", "전남광주"),
             ("경상북", "경북"), ("경북", "경북"), ("경상남", "경남"), ("경남", "경남"), ("제주", "제주"))


class Skip(Exception):
    """이 출처를 오늘은 받지 않는다(키가 없다 등). 실패가 아니다."""


class ApiError(Exception):
    pass


# ── 작은 도구 ─────────────────────────────────────────────────────────────

def sido_key(region: str | None) -> str | None:
    """sql/031 의 sido_key() 와 같은 규칙. 여러 지역이면 첫 지역."""
    s = (region or "").strip()
    for prefix, key in SIDO_KEYS:
        if s.startswith(prefix):
            return key
    return None


def parse_date(s: str | None, today: dt.date | None = None) -> str | None:
    """글 속의 날짜 하나를 yyyy-mm-dd 로. 2026-12-31, 20261231, 26/12/31, 26-12-31, 2026.12.31 을 읽는다. 없으면 None."""
    s = s or ""
    m = re.search(r"(?<!\d)(\d{4})[-./]?(\d{2})[-./]?(\d{2})(?!\d)", s) or re.search(r"(?<!\d)(\d{2})[-./](\d{1,2})[-./](\d{1,2})(?!\d)", s)
    if not m:
        return None
    y, mo, d = (int(x) for x in m.groups())
    if y < 100:
        y += 2000
    try:
        return dt.date(y, mo, d).isoformat()
    except ValueError:
        return None


def to_int(s) -> int | None:
    digits = re.sub(r"[^\d]", "", str(s or ""))
    return int(digits) if digits else None


def get(url: str, params: dict, headers: dict | None = None, timeout: int = 60) -> bytes:
    q = urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})
    last = ""
    for attempt in range(4):
        try:
            req = urllib.request.Request(f"{url}?{q}", headers={"User-Agent": UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            last = f"HTTP {e.code}"
            if e.code in (400, 401, 403, 404):
                break
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last = type(e).__name__
        time.sleep(3 * (attempt + 1))
    raise ApiError(f"{url.rsplit('/', 1)[-1]}: {last}")   # 주소 전체는 찍지 않는다(키가 들어 있다)


def txt(node: ET.Element, tag: str) -> str:
    return " ".join((node.findtext(tag) or "").split())


# ── 고용24 ────────────────────────────────────────────────────────────────

def work24_xml(body: bytes) -> ET.Element:
    """응답을 읽는다. 오류는 <GO24><error>…</error></GO24> 로 온다(HTTP 200)."""
    try:
        root = ET.fromstring(body)
    except ET.ParseError as e:
        raise ApiError(f"고용24 응답을 읽지 못했다: {e}") from None
    err = root.findtext("error") if root.tag != "error" else root.text
    if err or root.tag == "GO24":
        raise ApiError(f"고용24: {(err or '오류').strip()[:200]}")
    return root


def work24_wanted(w: ET.Element, today: str) -> dict:
    """채용정보 목록의 <wanted> 하나 → job_ads 줄."""
    company, region = txt(w, "company"), txt(w, "region")
    close = txt(w, "closeDt")
    lo, hi = to_int(txt(w, "minSal")), to_int(txt(w, "maxSal"))
    edu = " ~ ".join(dict.fromkeys(x for x in (txt(w, "minEdubg"), txt(w, "maxEdubg")) if x))
    return {
        "source": "work24", "source_id": txt(w, "wantedAuthNo"), "title": txt(w, "title")[:300] or None,
        "company": company or None, "company_key": name_key(company) or None, "bizno": re.sub(r"\D", "", txt(w, "busino")) or None,
        "industry": txt(w, "indTpNm") or None, "region": region or None, "sido": sido_key(region),
        "occupation": None, "occupation_code": txt(w, "jobsCd") or None,
        "employment": {"10": "기간의 정함이 없는 근로계약", "11": "기간의 정함이 없는 근로계약(시간선택제)", "20": "기간의 정함이 있는 근로계약",
                       "21": "기간의 정함이 있는 근로계약(시간선택제)", "4": "파견근로"}.get(txt(w, "empTpCd"), txt(w, "empTpCd") or None),
        "career": txt(w, "career") or None, "education": edu or None,
        "salary_type": txt(w, "salTpNm") or None, "salary": txt(w, "sal")[:100] or None,
        "salary_min": lo or None, "salary_max": hi or None, "headcount": None,
        "posted": parse_date(txt(w, "regDt")), "closes": parse_date(close), "close_note": close[:60] or None,
        "url": txt(w, "wantedInfoUrl") or None, "first_seen": today, "last_seen": today, "gone_on": None}


def work24_open(e: ET.Element, today: str) -> dict:
    """공채속보 목록의 <dhsOpenEmpInfo> 하나 → job_ads 줄."""
    company = txt(e, "empBusiNm")
    return {
        "source": "work24_open", "source_id": txt(e, "empSeqno"), "title": txt(e, "empWantedTitle")[:300] or None,
        "company": company or None, "company_key": name_key(company) or None, "bizno": None,
        "industry": txt(e, "coClcdNm") or None, "region": None, "sido": None, "occupation": None, "occupation_code": None,
        "employment": txt(e, "empWantedTypeNm") or None, "career": None, "education": None,
        "salary_type": None, "salary": None, "salary_min": None, "salary_max": None, "headcount": None,
        "posted": parse_date(txt(e, "empWantedStdt")), "closes": parse_date(txt(e, "empWantedEndt")), "close_note": None,
        "url": txt(e, "empWantedHomepgDetail") or None, "first_seen": today, "last_seen": today, "gone_on": None}


def work24_company(e: ET.Element, today: str) -> dict:
    """공채기업정보 목록의 <dhsOpenEmpHireInfo> 하나 → job_companies 줄. 회사명 요소는 문서에 coNm 과 coClcdNm 이 섞여 적혀 있다."""
    name = txt(e, "coNm")

    def num(tag: str) -> float | None:
        try:
            return float(txt(e, tag))
        except ValueError:
            return None
    return {"source": "work24_open", "source_id": txt(e, "empCoNo"), "name": name or None, "company_key": name_key(name) or None,
            "bizno": re.sub(r"\D", "", txt(e, "busino")) or None, "class": txt(e, "coClcdNm") or None,
            "homepage": txt(e, "homepg") or None, "summary": txt(e, "coIntroSummaryCont")[:300] or None,
            "lat": num("mapCoorY"), "lng": num("mapCoorX"), "first_seen": today, "last_seen": today}


class Budget:
    def __init__(self, limit: int):
        self.limit, self.used = limit, 0

    def spend(self) -> None:
        if self.used >= self.limit:
            raise ApiError(f"오늘 부를 수 있는 횟수({self.limit})를 다 썼다")
        self.used += 1


def work24_pages(fetch: Callable[[dict], bytes], item: str, extra: dict, budget: Budget) -> Iterator[tuple[ET.Element, int]]:
    """한 조건의 목록을 끝까지. (요소, 총 건수)를 낸다."""
    page = 1
    while page <= WORK24_MAX_PAGES:
        budget.spend()
        root = work24_xml(fetch({"callTp": "L", "returnType": "XML", "startPage": page, "display": WORK24_PAGE, **extra}))
        total = to_int(root.findtext("total")) or 0
        got = root.findall(item)
        for e in got:
            yield e, total
        if not got or page * WORK24_PAGE >= total:
            return
        page += 1


def collect_work24(key: str, today: str, fetch=None) -> dict:
    """채용정보 전체. 한 조건에 10만 건까지라 시도별로 나눠 받고, 그래도 넘는 시도는 시군구로 다시 나눈다."""
    def call(file: str) -> Callable[[dict], bytes]:
        return (lambda p: fetch(file, p)) if fetch else (lambda p: get(WORK24 + file, {"authKey": key, **p}))
    budget = Budget(WORK24_MAX_CALLS)
    budget.spend()
    codes = work24_xml(call("callOpenApiSvcInfo21L01.do")({"returnType": "XML", "target": "CMCD", "dtlGb": "1"}))
    regions = [(one.findtext("regionCd") or "", [t.findtext("regionCd") or "" for t in one.iter("twoDepth")]) for one in codes.iter("oneDepth")]
    regions = [(c, kids) for c, kids in regions if c]
    if not regions:
        raise ApiError("고용24 지역 코드를 받지 못했다")
    rows: dict[str, dict] = {}
    complete = True
    limit = WORK24_PAGE * WORK24_MAX_PAGES

    def walk(code: str, kids: list[str]) -> None:
        nonlocal complete
        for e, total in work24_pages(call("callOpenApiSvcInfo210L01.do"), "wanted", {"region": code}, budget):
            if total > limit and kids:
                break   # 넘친다. 아래 단계로 나눠 다시 받는다
            if total > limit:
                complete = False
            r = work24_wanted(e, today)
            if r["source_id"]:
                rows[r["source_id"]] = r
        else:
            return
        for k in kids:
            walk(k, [])

    try:
        for code, kids in regions:
            walk(code, [k for k in kids if k])
    except ApiError as e:
        if not rows:
            raise
        complete = False
        print(f"고용24 채용정보: 도중에 멈췄다({e}). 받은 데까지만 넣는다")
    return {"source": "work24", "rows": list(rows.values()), "complete": complete, "calls": budget.used}


def collect_work24_open(key: str, today: str, fetch=None) -> dict:
    def call(file: str) -> Callable[[dict], bytes]:
        return (lambda p: fetch(file, p)) if fetch else (lambda p: get(WORK24 + file, {"authKey": key, **p}))
    budget = Budget(300)
    rows = {}
    for e, _ in work24_pages(call("callOpenApiSvcInfo210L21.do"), "dhsOpenEmpInfo", {}, budget):
        r = work24_open(e, today)
        if r["source_id"]:
            rows[r["source_id"]] = r
    companies = {}
    try:
        for e, _ in work24_pages(call("callOpenApiSvcInfo210L31.do"), "dhsOpenEmpHireInfo", {}, budget):
            c = work24_company(e, today)
            if c["source_id"]:
                companies[c["source_id"]] = c
    except ApiError as e:
        print(f"고용24 공채기업정보: {e}")
    return {"source": "work24_open", "rows": list(rows.values()), "complete": True, "calls": budget.used, "companies": list(companies.values())}


# ── 사람인 ────────────────────────────────────────────────────────────────

def saramin_job(j: dict, today: str) -> dict:
    pos = j.get("position") or {}

    def name(k: str) -> str | None:
        v = pos.get(k) or {}
        return (" ".join(str(v.get("name") or "").split()) or None) if isinstance(v, dict) else None

    def day(ts) -> str | None:
        n = to_int(ts)
        return dt.datetime.fromtimestamp(n, KST).date().isoformat() if n else None
    company = " ".join(str((((j.get("company") or {}).get("detail")) or {}).get("name") or "").split())
    region = (name("location") or "").replace("&gt;", ">")
    first_region = region.split(",")[0].split(">")[0].strip()
    close = (j.get("close-type") or {}).get("name") if isinstance(j.get("close-type"), dict) else None
    code = str((j.get("close-type") or {}).get("code") or "") if isinstance(j.get("close-type"), dict) else ""
    sal = j.get("salary") if isinstance(j.get("salary"), dict) else {}
    return {
        "source": "saramin", "source_id": str(j.get("id") or ""), "title": " ".join(str(pos.get("title") or "").split())[:300] or None,
        "company": company or None, "company_key": name_key(company) or None, "bizno": None,
        "industry": name("industry"), "region": region[:200] or None, "sido": sido_key(first_region),
        "occupation": (name("job-mid-code") or "")[:100] or None, "occupation_code": str((pos.get("job-mid-code") or {}).get("code") or "")[:100] or None,
        "employment": name("job-type"), "career": name("experience-level"), "education": name("required-education-level"),
        "salary_type": None, "salary": " ".join(str(sal.get("name") or "").split()) or None, "salary_min": None, "salary_max": None,
        "headcount": None, "posted": day(j.get("posting-timestamp")),
        "closes": day(j.get("expiration-timestamp")) if code in ("", "1") else None, "close_note": close,
        "url": j.get("url") or None, "first_seen": today, "last_seen": today, "gone_on": None}


def collect_saramin(key: str, today: str, fetch=None) -> dict:
    """새로 올라온 공고를 따라간다. 떠 있는 공고 전체를 날마다 다 받을 수는 없어서(하루 500회) 사라진 날은 적지 않는다."""
    since = (dt.date.fromisoformat(today) - dt.timedelta(days=SARAMIN_LOOKBACK_DAYS)).isoformat() + " 00:00:00"
    rows: dict[str, dict] = {}
    calls, start, note = 0, 0, ""
    while calls < SARAMIN_MAX_CALLS:
        p = {"access-key": key, "published_min": since, "sort": "pd", "start": start, "count": SARAMIN_PAGE}
        body = fetch(p) if fetch else get(SARAMIN, p, {"Accept": "application/json"})
        calls += 1
        data = json.loads(body)
        if "jobs" not in data:
            code = data.get("code")
            if code == 4 and rows:
                note = "하루 요청 횟수를 다 썼다"
                break
            raise ApiError(f"사람인: {code} {str(data.get('message'))[:120]}")
        jobs = (data["jobs"] or {}).get("job") or []
        for j in jobs:
            r = saramin_job(j, today)
            if r["source_id"]:
                rows[r["source_id"]] = r
        total = to_int((data["jobs"] or {}).get("total")) or 0
        start += 1
        if not jobs or start * SARAMIN_PAGE >= total:
            break
    else:
        note = f"{SARAMIN_MAX_CALLS}회까지만 받았다"
    return {"source": "saramin", "rows": list(rows.values()), "complete": False, "calls": calls, "note": note}


# ── 넣기 ──────────────────────────────────────────────────────────────────

SOURCES = {"work24": ("WORK24_KEY", collect_work24), "work24_open": ("WORK24_KEY", collect_work24_open), "saramin": ("SARAMIN_KEY", collect_saramin)}
KEEP = ("first_seen", "wkey", "wkey_by")   # 다시 본 공고에서 그대로 두는 칸


def merge(rows: list[dict], known: dict[str, dict]) -> tuple[list[dict], int]:
    """받은 줄에, 이미 있는 공고면 처음 본 날과 이어 붙인 사업장을 옛 값으로 채운다. (넣을 줄, 새 공고 수)"""
    out, new = [], 0
    for r in rows:
        old = known.get(r["source_id"])
        if old is None:
            new += 1
            out.append({**r, "wkey": None, "wkey_by": None})
        else:
            out.append({**r, **{k: old.get(k) for k in KEEP}})
    return out, new


def read_known(db: Db, table: str, src: str, cols: str, key: str) -> dict[str, dict]:
    """이 출처의 줄을 끝까지 읽는다(한 번에 1000줄)."""
    known: dict[str, dict] = {}
    last = ""
    while True:
        after = f"&{key}=gt.{urllib.parse.quote(last)}" if last else ""
        got = db.select(table, f"select={cols}&source=eq.{src}{after}&order={key}&limit=1000")
        for g in got:
            known[g["source_id"]] = g
        if len(got) < 1000:
            return known
        last = got[-1][key]


def save(db: Db, res: dict, today: str) -> dict:
    src = res["source"]
    rows, new = merge(res["rows"], read_known(db, "job_ads", src, "source_id,first_seen,wkey,wkey_by", "source_id"))
    db.upsert("job_ads", rows, "source,source_id", chunk=500)
    if res.get("companies"):
        have = read_known(db, "job_companies", src, "source_id,first_seen", "source_id")
        db.upsert("job_companies", [{**c, "first_seen": (have.get(c["source_id"]) or c)["first_seen"]} for c in res["companies"]],
                  "source,source_id", chunk=500)
    done = db.rpc("job_ads_finish", {"p_source": src, "p_day": today, "p_complete": bool(res["complete"])}, timeout=320)
    return {"new": new, "seen_again": len(rows) - new, **(done or {})}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="쉼표로 출처를 고른다")
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    today = dt.datetime.now(KST).date().isoformat()
    db = None if a.dry else Db.from_env()
    if not a.dry and db is None:
        sys.exit("SUPABASE_URL, SUPABASE_SERVICE_KEY 가 없다")
    picked = [s for s in (a.only.split(",") if a.only else SOURCES) if s in SOURCES]
    failed = []
    for src in picked:
        env, fn = SOURCES[src]
        key = os.environ.get(env, "").strip()
        if not key:
            print(f"::notice::{src}: {env} 가 없어 건너뛴다")
            continue
        t0 = time.time()
        try:
            res = fn(key, today)
        except ApiError as e:
            failed.append(src)
            print(f"::error::{src}: {e}")
            if db:
                db.upsert("job_ad_runs", [{"source": src, "day": today, "finished_at": dt.datetime.now(KST).isoformat(), "calls": None,
                                           "fetched": 0, "complete": False, "note": str(e)[:300]}], "id")
            continue
        out = save(db, res, today) if db else {}
        if db:
            db.upsert("job_ad_runs", [{"source": src, "day": today, "finished_at": dt.datetime.now(KST).isoformat(), "calls": res["calls"],
                                       "fetched": len(res["rows"]), "complete": bool(res["complete"]), "note": res.get("note") or None}], "id")
        print(f"::notice::{src}: 받은 공고 {len(res['rows'])}건, 호출 {res['calls']}회, 끝까지 받음 {res['complete']}, {out} ({time.time() - t0:.0f}초)")
    if failed:
        sys.exit(f"실패한 출처: {failed}")


if __name__ == "__main__":
    main()
