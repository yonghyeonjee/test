"""
nps.py — 국민연금 가입 사업장 내역(data.go.kr 파일데이터 15083277)을 받고, 읽고, 셈한다. DB 는 모른다(load.py 가 쓴다).

  받기      files() 로 지금 파일과 지난 달 파일의 목록을 읽고 download() 로 받는다. 로그인·인증키가 필요 없다.
  읽기      read() 가 CP949 CSV 를 한 줄씩 Row 로 낸다. 등록(가입상태 1) 사업장만 쓴다.
  사업장 키  wkey(): 사업자등록번호 앞 6자리 + 이름 + 법정동코드 + 적용일자. 이름만으로는 안 된다(같은 이름이 2만 3천 가지).
            네 값이 모두 같은 사업장이 한 파일에 여럿이면 assign_keys() 가 순번을 붙인다.
  추정 월급  estimate(): 당월고지금액 ÷ 가입자수 ÷ 보험료율. 보험료율과 소득 상한은 달마다 다르다 — pick_param().
            check_rate() 는 파일 자체로 보험료율이 맞는지 본다(틀린 보험료율로 55만 곳의 숫자를 내지 않게).
  묶음 통계  group_stats(): 업종·시군구·규모·업종×시도 묶음마다 평균(단순·가입자 가중), 중앙값, 사분위, 최빈 구간.

받은 파일은 남이 만든 자료다. 스크립트와 다른 빈 폴더에 두고, 내 PC 에서는 python -I 로 돌린다.
"""
from __future__ import annotations

import csv
import hashlib
import http.client
import http.cookiejar
import json
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

DATA_PK = "15083277"
PORTAL = "https://www.data.go.kr"
PAGE_URL = f"{PORTAL}/data/{DATA_PK}/fileData.do"
UA = "Mozilla/5.0 (compatible; job-knowhow-it/1.0)"

# 급여 추정을 감추는 기준. 가입자가 이보다 적으면 평균이 한 사람의 급여와 거의 같아진다.
MIN_SUBS_FOR_PAY = 5
# 묶음의 사업장이 이보다 적으면 중앙값·최빈값을 내지 않는다.
MIN_GROUP = 30
# 1인당 추정액이 소득 상한의 이 비율을 넘으면 "이상"으로 쓴다(상한 때문에 실제보다 낮게 잡힌다).
CAP_RATIO = 0.97
# 최빈 구간의 폭(원).
MODE_BIN = 100_000
# 실제 업종이 아닌 업종명. 업종 통계에서 뺀다.
NOT_INDUSTRY = ("BIZ_NO미존재사업장", "해당없음")
# 규모 구간: (이름, 아래, 위). 위는 포함.
SIZE_BANDS = (("3-4", 0, 4), ("5-9", 5, 9), ("10-29", 10, 29), ("30-99", 30, 99), ("100-299", 100, 299),
              ("300-999", 300, 999), ("1000+", 1000, 10 ** 9))

COLUMNS = 22


@dataclass(slots=True)
class Row:
    ym: int               # 자료생성년월 yyyymm
    name: str
    bizno6: str           # 사업자등록번호 앞 6자리
    status: int           # 1 등록, 2 탈퇴
    zip: str
    addr_jibun: str
    addr_road: str
    bdong: str            # 법정동코드 10자리
    hdong: str            # 행정동코드 10자리
    sido: str             # 시도코드 2자리
    sigungu: str          # 시도 + 시군구 5자리
    emd: str              # 읍면동코드 3자리
    kind: int             # 1 법인, 2 개인
    ind_code: str
    ind_name: str
    applied: str          # 적용일자 yyyy-mm-dd
    rejoined: str         # 재등록일자. 없으면 ''
    left: str             # 탈퇴일자. 없으면 ''
    subs: int             # 가입자수
    amount: int           # 당월고지금액(원)
    joined: int           # 신규취득자수
    lost: int             # 상실가입자수
    wkey: int = 0


# ── 받기 ──────────────────────────────────────────────────────────────────

def opener() -> urllib.request.OpenerDirector:
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    op.addheaders = [("User-Agent", UA)]
    return op


TRIES = 6   # data.go.kr 은 나라 밖에서 부르면 가끔 대답이 없다. 짧게 끊고 다시 부른다.


def _again(fn, what: str):
    """fn 을 TRIES 번까지 다시 해 본다. 끝까지 안 되면 마지막 까닭을 그대로 올린다."""
    for i in range(TRIES):
        try:
            return fn()
        except (OSError, http.client.HTTPException) as e:   # 시간 초과·끊김·URLError 가 모두 OSError 다
            if i == TRIES - 1:
                raise
            print(f"{what}: {type(e).__name__} {str(e)[:80]} — {i + 2}번째로 다시", flush=True)
            time.sleep(5 * (i + 1))


def _get(op, url: str) -> str:
    def go():
        with op.open(url, timeout=40) as r:
            return r.read().decode("utf-8", "replace")
    return _again(go, "쪽 받기")


def _post(op, path: str, data: dict) -> str:
    req = urllib.request.Request(PORTAL + path, urllib.parse.urlencode(data).encode(),
                                 {"X-Requested-With": "XMLHttpRequest", "Referer": PAGE_URL})

    def go():
        with op.open(req, timeout=40) as r:
            return r.read().decode("utf-8", "replace")
    return _again(go, path.rsplit("/", 1)[-1])


FILE_LABEL = re.compile(r"_(\d{4})(\d{2})(\d{2})\s*$|(\d{4})년\s*(\d{1,2})월\s*$")


def label_ym(label: str, is_registered_date: bool | None = None) -> int | None:
    """목록의 이름에서 자료월을 어림한다. '…_20261222' 는 올린 날이라 그 앞 달의 자료다. '… 2016년 1월' 은 그 달이다.
    어림일 뿐이다 — 파일 안의 자료생성년월이 진짜다."""
    m = FILE_LABEL.search(label.strip())
    if not m:
        return None
    if m.group(1):
        y, mo = int(m.group(1)), int(m.group(2))
        return (y - 1) * 100 + 12 if mo == 1 else y * 100 + mo - 1
    return int(m.group(4)) * 100 + int(m.group(5))


def files(op=None) -> list[dict]:
    """지금 파일 하나와 지난 달 파일들. 새것부터. [{label, uddi, registered, ym}]"""
    op = op or opener()
    html = _get(op, PAGE_URL)
    m = re.search(r"fn_fileDataDown\('%s',\s*'(uddi:[0-9a-f-]+)'" % DATA_PK, html)
    if not m:
        raise RuntimeError("data.go.kr 쪽에서 파일 번호(uddi)를 찾지 못했다. 쪽 구조가 바뀌었는지 볼 것")
    now = m.group(1)
    t = re.search(r'"alternateName"\s*:\s*"([^"]+)"', html)
    label = t.group(1) if t else ""
    out = [{"label": label, "uddi": now, "registered": "", "ym": label_ym(label)}]
    hist = _post(op, "/tcs/dss/selectHistAndCsvData.do", {"publicDataPk": DATA_PK, "publicDataDetailPk": now})
    for u, name, day in re.findall(
            r'data-public-pk="(uddi:[0-9a-f-]+)"[^>]*>\s*([^<]+?)\s*</a>\s*</td>\s*<td>\s*(\d{4}-\d{2}-\d{2})', hist):
        out.append({"label": name, "uddi": u, "registered": day, "ym": label_ym(name)})
    return out


def download(uddi: str, dest: Path, op=None) -> Path:
    """파일 하나를 dest 로 받는다. dest 의 폴더에는 받은 자료만 둔다."""
    op = op or opener()
    _get(op, PAGE_URL)  # 쿠키
    j = json.loads(_post(op, "/tcs/dss/selectFileDataDownload.do", {
        "publicDataPk": DATA_PK, "publicDataDetailPk": uddi, "atchFileId": "", "fileDetailSn": "1",
        "publicDataTyCode": "PR0051"}))
    if not j.get("status") or not j.get("atchFileId"):
        raise RuntimeError(f"내려받기 정보를 받지 못했다: {str(j)[:200]}")
    q = urllib.parse.urlencode({"atchFileId": j["atchFileId"], "fileDetailSn": j.get("fileDetailSn", 1), "insertDataPrcus": "N"})
    req = urllib.request.Request(f"{PORTAL}/cmm/cmm/fileDownload.do?{q}", headers={"Referer": PAGE_URL})
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    def go():
        with op.open(req, timeout=120) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 20):
                f.write(chunk)
    _again(go, "파일 받기")
    if tmp.stat().st_size < 10_000_000:  # 55만 줄이면 100MB 를 넘는다. 오류 쪽(HTML)을 자료로 알지 않게.
        size = tmp.stat().st_size
        tmp.unlink()
        raise RuntimeError(f"받은 파일이 너무 작다({size}바이트)")
    tmp.replace(dest)
    return dest


# ── 읽기 ──────────────────────────────────────────────────────────────────

def _int(s: str) -> int:
    s = s.strip()
    return int(float(s)) if s else 0


def _date(s: str) -> str:
    s = re.sub(r"\D", "", s)
    return f"{s[:4]}-{s[4:6]}-{s[6:8]}" if len(s) == 8 and s != "00000000" else ""


def _ym(s: str) -> int:
    d = re.sub(r"\D", "", s)
    return int(d[:6]) if len(d) >= 6 else 0


# 이름이 바뀌며 코드가 바뀐 시도. 옛 코드로 남은 줄을 새 코드로 모은다(시군구 뒤 세 자리는 그대로다).
SIDO_RENAMED = {"42": "51", "45": "52"}   # 강원도 → 강원특별자치도, 전라북도 → 전북특별자치도


def parse(c: list[str]) -> Row:
    sido = c[9].strip().zfill(2)
    sido = SIDO_RENAMED.get(sido, sido)
    return Row(ym=_ym(c[0]), name=" ".join(c[1].split()), bizno6=c[2].strip(), status=_int(c[3]), zip=c[4].strip(),
               addr_jibun=" ".join(c[5].split()), addr_road=" ".join(c[6].split()), bdong=c[7].strip(), hdong=c[8].strip(),
               sido=sido, sigungu=sido + c[10].strip().zfill(3), emd=c[11].strip(), kind=_int(c[12]),
               ind_code=c[13].strip(), ind_name=" ".join(c[14].split()), applied=_date(c[15]), rejoined=_date(c[16]),
               left=_date(c[17]), subs=_int(c[18]), amount=_int(c[19]), joined=_int(c[20]), lost=_int(c[21]))


def read(path: Path, registered_only: bool = True) -> Iterator[Row]:
    """CSV 를 한 줄씩. 첫 줄은 머리글이다. 칸 수가 다른 줄은 건너뛴다(센 수는 read.skipped 에 남긴다)."""
    read.skipped = 0
    with open(path, encoding="cp949", errors="replace", newline="") as f:
        rows = csv.reader(f)
        next(rows, None)
        for c in rows:
            if len(c) < COLUMNS:
                read.skipped += 1
                continue
            try:
                r = parse(c)
            except ValueError:
                read.skipped += 1
                continue
            if registered_only and r.status != 1:
                continue
            yield r


read.skipped = 0


# ── 사업장 키 ─────────────────────────────────────────────────────────────

def base_key(r: Row) -> str:
    return "|".join((r.bizno6, r.name, r.applied))


def _hash(s: str) -> int:
    """63비트 양수(bigint 에 들어간다)."""
    return int.from_bytes(hashlib.sha1(s.encode("utf-8")).digest()[:8], "big") >> 1


def assign_keys(rows: list[Row]) -> dict:
    """줄마다 wkey 를 붙인다.

    바탕은 사업자등록번호 앞 6자리 + 이름 + 적용일자다. 이 셋이 같은 사업장이 한 파일에 여럿일 때만(55만 곳 중 130곳쯤)
    법정동코드를 더하고, 그래도 같으면 주소·업종·가입자 수 순으로 줄 세워 순번을 붙인다.
    법정동코드를 늘 넣지 않는 까닭: 2026-10 과 2026-11 두 달을 대 보니 법정동코드만 바뀐 사업장이 2,336곳이었다
    (이사, 행정구역 개편). 넣으면 두 달 사이 키 유지율이 96.65%, 빼면 97.07%(가입자 100명 이상은 99.76%)다.
    남은 차이는 거의 공개 문턱(법인 3명, 개인 10명)을 넘나든 사업장이다."""
    groups: dict[str, list[Row]] = defaultdict(list)
    for r in rows:
        groups[base_key(r)].append(r)
    dup = 0
    for k, g in groups.items():
        if len(g) == 1:
            g[0].wkey = _hash(k)
            continue
        dup += len(g)
        by_dong: dict[str, list[Row]] = defaultdict(list)
        for r in g:
            by_dong[r.bdong].append(r)
        for dong, same in by_dong.items():
            same.sort(key=lambda r: (r.addr_road, r.addr_jibun, r.zip, r.ind_code, r.rejoined, -r.subs))
            for i, r in enumerate(same):
                r.wkey = _hash(f"{k}|{dong}" if i == 0 else f"{k}|{dong}|{i + 1}")
    return {"rows": len(rows), "keys": len(groups), "dup_rows": dup}


# ── 추정 월급 ─────────────────────────────────────────────────────────────

def pick_param(params: list[dict], key: str, ym: int) -> float:
    """params: [{key, effective_from 'yyyy-mm-dd', value}]. 그 달 1일에 시행 중인 값."""
    day = f"{ym // 100:04d}-{ym % 100:02d}-01"
    best = None
    for p in params:
        if p["key"] == key and p["effective_from"] <= day and (best is None or p["effective_from"] > best["effective_from"]):
            best = p
    if best is None:
        raise KeyError(f"{key} 의 {day} 값이 없다(nps_params 를 볼 것)")
    return float(best["value"])


def estimate(amount: int, subs: int, rate: float) -> int | None:
    """1인당 추정 월급(세전, 원). 가입자나 고지액이 없으면 None."""
    if subs <= 0 or amount <= 0:
        return None
    return round(amount / subs / rate)


def check_rate(rows: Iterable[Row], rate: float, cap: float, tol: float = 0.005) -> dict:
    """파일로 보험료율·상한을 확인한다. 10인 이상 사업장의 1인당 고지액 최댓값은 상한 × 보험료율이어야 한다
    (전원이 상한인 사업장이 늘 있다). 벗어나면 보험료율이나 상한이 바뀐 것이다."""
    top = 0.0
    for r in rows:
        if r.subs >= 10 and r.amount > 0:
            top = max(top, r.amount / r.subs)
    want = rate * cap
    return {"observed": round(top), "expected": round(want), "ok": bool(top) and abs(top - want) / want <= tol}


# ── 묶음 통계 ─────────────────────────────────────────────────────────────

def size_band(subs: int) -> str:
    for name, lo, hi in SIZE_BANDS:
        if lo <= subs <= hi:
            return name
    return SIZE_BANDS[-1][0]


def quantile(sorted_vals: list[int], q: float) -> int:
    """선형 보간 분위수(엑셀 PERCENTILE.INC, numpy 기본과 같다)."""
    n = len(sorted_vals)
    if n == 1:
        return sorted_vals[0]
    pos = (n - 1) * q
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    return round(sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (pos - lo))


def weighted_median(pairs: list[tuple[int, int]]) -> int:
    """pairs: (값, 무게) 를 값 순으로. 무게의 절반을 처음 넘는 값."""
    half = sum(w for _, w in pairs) / 2
    acc = 0
    for v, w in pairs:
        acc += w
        if acc >= half:
            return v
    return pairs[-1][0]


def mode_bin(vals: Iterable[int], weights: Iterable[int] | None = None) -> int:
    """가장 많이 몰린 구간의 아래 끝(원). 같으면 낮은 구간."""
    c: Counter = Counter()
    if weights is None:
        for v in vals:
            c[v // MODE_BIN] += 1
    else:
        for v, w in zip(vals, weights):
            c[v // MODE_BIN] += w
    top = max(c.values())
    return min(b for b, n in c.items() if n == top) * MODE_BIN


def summarize(items: list[tuple[int, int, int, int]]) -> dict:
    """items: (추정 월급, 가입자수, 취득, 상실). 사업장이 MIN_GROUP 보다 적으면 수만 낸다."""
    n = len(items)
    subs = sum(s for _, s, _, _ in items)
    out = {"n": n, "subs": subs, "joined": sum(j for _, _, j, _ in items), "lost": sum(l for _, _, _, l in items),
           "mean": None, "mean_w": None, "median": None, "median_w": None, "q1": None, "q3": None, "mode": None, "mode_w": None}
    if n < MIN_GROUP:
        return out
    items = sorted(items)
    pays = [p for p, _, _, _ in items]
    ws = [s for _, s, _, _ in items]
    out.update(mean=round(sum(pays) / n), mean_w=round(sum(p * s for p, s in zip(pays, ws)) / subs),
               median=quantile(pays, 0.5), q1=quantile(pays, 0.25), q3=quantile(pays, 0.75),
               median_w=weighted_median(list(zip(pays, ws))), mode=mode_bin(pays), mode_w=mode_bin(pays, ws))
    return out


def is_industry(r: Row) -> bool:
    """업종 묶음에 드는가. 묶음은 업종명으로 만든다 — 코드는 1,578가지인데 이름은 1,234가지다(한 이름에 코드가 여럿)."""
    return bool(r.ind_name) and r.ind_name not in NOT_INDUSTRY


def area_names(rows: Iterable[Row]) -> tuple[dict[str, str], dict[str, str]]:
    """시도코드 → 이름, 시군구 5자리 → 이름('수원시 영통구'). 파일에는 코드만 있어서 주소의 앞머리에서 가장 흔한 것을 고른다.
    세종처럼 시군구가 없는 곳은 시군구 이름이 ''."""
    sido: dict[str, Counter] = defaultdict(Counter)
    sgg: dict[str, Counter] = defaultdict(Counter)
    for r in rows:
        t = (r.addr_road or r.addr_jibun).split()
        if not t:
            continue
        sido[r.sido][t[0]] += 1
        name = ""
        if len(t) > 1 and t[1][-1:] in "시군구":
            name = t[1]
            if t[1].endswith("시") and len(t) > 2 and t[2].endswith("구"):
                name += " " + t[2]
        sgg[r.sigungu][name] += 1
    return ({k: c.most_common(1)[0][0] for k, c in sido.items()},
            {k: c.most_common(1)[0][0] for k, c in sgg.items()})


CORP_WORDS = re.compile(
    r"\((?:주|유|합|사|재|의|학|복|농|영|자)\)|주식회사|유한책임회사|유한회사|합자회사|합명회사|사단법인|재단법인|의료법인|학교법인"
    r"|사회복지법인|농업회사법인|영농조합법인|어업회사법인")


def name_key(name: str) -> str:
    """법인 표기·공백·기호를 뗀 이름. 공고의 회사명과 사업장을 잇는 데 쓴다(같은 함수를 양쪽에 쓴다).
    '（주）한빛'·'㈜ 한빛'·'주식회사 한빛' 이 모두 '한빛'이 된다. 괄호 안의 다른 말('닉스(Nix)')은 남긴다."""
    s = CORP_WORDS.sub("", unicodedata.normalize("NFKC", name))
    return "".join(ch for ch in s.lower() if ch.isalnum())


def group_stats(rows: list[Row], rate: float) -> tuple[list[dict], dict[int, int]]:
    """묶음 통계 줄과, 사업장마다 같은 업종 안의 위치(상위 몇 %: 1 이 가장 높다).

    줄: {kind, code, sido, name, n, subs, …}. kind 는 all·sido·sigungu·industry·size·industry_sido.
    급여 통계에는 가입자와 고지액이 모두 양수인 사업장만 든다. 수(n_all, subs_all)는 모든 등록 사업장을 센다."""
    buckets: dict[tuple[str, str, str], list] = defaultdict(list)
    counts: dict[tuple[str, str, str], list[int]] = defaultdict(lambda: [0, 0])
    names: dict[tuple[str, str, str], str] = {}
    by_ind: dict[str, list[tuple[int, int]]] = defaultdict(list)
    sido_names, sgg_names = area_names(rows)
    for code, name in sido_names.items():
        names[("sido", code, "")] = name
    for code, name in sgg_names.items():
        names[("sigungu", code, "")] = (sido_names.get(code[:2], "") + " " + name).strip()

    for r in rows:
        keys = [("all", "", ""), ("sido", r.sido, ""), ("sigungu", r.sigungu, ""), ("size", size_band(r.subs), "")]
        if is_industry(r):
            keys += [("industry", r.ind_name, ""), ("industry_sido", r.ind_name, r.sido)]
            names[("industry", r.ind_name, "")] = names[("industry_sido", r.ind_name, r.sido)] = r.ind_name
        pay = estimate(r.amount, r.subs, rate)
        for k in keys:
            counts[k][0] += 1
            counts[k][1] += r.subs
            if pay is not None:
                buckets[k].append((pay, r.subs, r.joined, r.lost))
        if pay is not None and is_industry(r):
            by_ind[r.ind_name].append((pay, r.wkey))

    out = []
    for k, (n_all, subs_all) in counts.items():
        s = summarize(buckets.get(k, []))
        out.append({"kind": k[0], "code": k[1], "sido": k[2], "name": names.get(k, ""), "n_all": n_all, "subs_all": subs_all, **s})

    # 같은 업종 안의 위치. 업종에 사업장이 MIN_GROUP 곳은 있어야 낸다.
    top_pct: dict[int, int] = {}
    for code, items in by_ind.items():
        if len(items) < MIN_GROUP:
            continue
        pays = sorted(p for p, _ in items)
        n = len(pays)
        for p, wkey in items:
            higher = n - bisect_left(pays, p + 1)        # 나보다 많이 받는 사업장 수
            top_pct[wkey] = max(1, min(100, -(-(higher + 1) * 100 // n)))
    return out, top_pct
