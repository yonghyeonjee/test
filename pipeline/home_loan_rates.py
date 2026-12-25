"""
home_loan_rates.py — 주택금융공사의 보금자리론, 주택도시기금의 디딤돌대출 금리표를 읽어 site_settings 에 넣는다.

    python pipeline/home_loan_rates.py            # 받아서 저장
    python pipeline/home_loan_rates.py --dry      # 받아서 찍기만

공공데이터포털에는 이 금리의 살아 있는 API 가 없다(u-보금자리론 API 는 키 등록이
막혀 있고 상품도 바뀌었다). 누리집 금리안내 쪽은 서버가 표를 그대로 그려 주고
robots.txt 도 막지 않으므로, 한 달에 한 번 바뀌는 표를 하루 한 번 읽는다.

  보금자리론  https://corp.hf.go.kr/ko/interest-rate-guidance.do  (상품×만기, 우대금리)
  디딤돌      https://nhuf.molit.go.kr 내집마련디딤돌대출·신혼부부전용 구입자금  (소득구간×만기)

2026-12-01 주택금융공사가 누리집을 나누면서 옛 주소(www.hf.go.kr/ko/sub01/...)가 모두 새 첫 화면으로 넘어가
한 달 가까이 11월 표가 남아 있었다. 디딤돌 표는 새 누리집에서 찾지 못해 상품을 운영하는 주택도시기금에서 읽는다.

못 읽은 표는 덮어쓰지 않는다 — 빈 표보다 지난달 표가 낫다. 한쪽만 읽히면 그쪽만 새로 저장하고
실패로 끝낸다(assemble).
"""

import html as htmlmod
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

BOGEUM = "https://corp.hf.go.kr/ko/interest-rate-guidance.do"
DIDIM = "https://nhuf.molit.go.kr/FP/FP05/FP0503/FP05030101.jsp"
NEWLYWED = "https://nhuf.molit.go.kr/FP/FP05/FP0503/FP05030601.jsp"
FUND_RATES = "https://nhuf.molit.go.kr/init/include/NewBabyGetInform.jsp"   # 두 쪽의 금리 칸을 채우는 주소
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/126.0 Safari/537.36 narajiwon-collect/1.0 (+https://jiwon.knowhow-it.com)")
KEY = "home_loan_rates"
KST = timezone(timedelta(hours=9))

# 2026-12-26 주택도시기금(nhuf.molit.go.kr)은 외국 IP 를 406 으로 돌려보내 GitHub Actions 러너에서는 못 읽는다
# (같은 표가 있는 마이홈포털은 아예 연결이 안 된다). 바로 못 읽은 누리집은 서울 서버가 대신 읽어 준다.
# 둘 다 있어야 켜진다. 없으면(이 PC 처럼 국내에서 돌릴 때) 바로 읽기만 한다.
RELAY = os.environ.get("RATES_RELAY", "").rstrip("/")
RELAY_SECRET = os.environ.get("CRON_SECRET", "")
_blocked: set[str] = set()   # 한 번 막힌 누리집은 다시 두드리지 않고 바로 서울 서버로
_waits_left = 8              # 새 서버가 올라오기를 기다리는 횟수(45초씩, 모든 주소를 합쳐 6분)


def text(html: str) -> str:
    """탐침과 같은 정리. 표 칸은 ' | ' 로, 줄은 줄바꿈으로."""
    html = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?i)</(tr|p|div|li|h\d|table)>", "\n", html)
    html = re.sub(r"(?i)</t[dh]>", " | ", html)
    html = re.sub(r"<[^>]+>", " ", html)
    html = htmlmod.unescape(html).replace("\xa0", " ")
    html = re.sub(r"[ \t]+", " ", html)
    html = re.sub(r"\n\s*\n+", "\n", html)
    return "\n".join(l.strip() for l in html.split("\n")).strip()


def tokens(seg: str):
    """줄 단위 토큰. '|' 만 있는 줄과 '체크' 는 버리고 끝의 ' |' 는 뗀다."""
    out = []
    for l in seg.split("\n"):
        l = l.strip()
        if not l or l == "|" or l == "체크":
            continue
        out.append(l[:-1].strip() if l.endswith("|") else l)
    return out


NUM = re.compile(r"^\d+(?:\.\d+)?$")
TERM = re.compile(r"^\d+년$")
PCT = re.compile(r"^([\d.]+)%p$")


def notice_date(t: str):
    m = re.search(r"공시일\s*:\s*(\d{4})년\s*(\d{2})월\s*(\d{2})일", t)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None


def parse_bogeumjari(t: str) -> dict:
    t = htmlmod.unescape(t)
    m = re.search(r"(\d{4})년\s*(\d{1,2})월\s*\n?\s*u-보금자리론", t)
    month = f"{m.group(1)}-{int(m.group(2)):02d}" if m else None
    toks = tokens(t)
    terms, rows = [], []
    i = toks.index("상품별/만기") if "상품별/만기" in toks else -1
    if i >= 0:
        j = i + 1
        while j < len(toks) and TERM.match(toks[j]):
            terms.append(toks[j]); j += 1
        while j < len(toks) and not toks[j].startswith("※"):
            name = toks[j]; j += 1
            vals = []
            while j < len(toks) and NUM.match(toks[j]):
                vals.append(float(toks[j])); j += 1
            if vals and len(vals) == len(terms):
                rows.append({"name": name, "rates": vals})
            elif not vals:
                break
    notes = [l.strip() for l in t.split("\n") if l.strip().startswith("※")][:4]

    # 우대금리: '우대금리' 표 머리 다음부터 '가산금리' 전까지, '0.3%p' 로 묶음이 끝난다
    prefs, extras = [], []
    CATS = {"저출생 해소 지원층", "사회적 배려층"}
    hi = toks.index("우대금리") + 1 if "우대금리" in toks else -1
    # 표 머리 '우대항목','우대요건','우대금리' 를 건너뛴다
    while hi >= 0 and hi < len(toks) and toks[hi] in ("우대항목", "우대요건", "우대금리"):
        hi += 1
    if hi > 0:
        group, target = [], prefs
        for tok in toks[hi:]:
            if tok.startswith("가산금리"):
                target, group = extras, []
                continue
            if tok.startswith("각 항목별") or tok.startswith("우대요건을"):
                break
            pm = PCT.match(tok)
            if pm:
                g = [x for x in group if x not in CATS]
                if g:
                    target.append({"item": g[0], "cond": " ".join(g[1:])[:300], "pct": float(pm.group(1))})
                group = []
            else:
                group.append(tok)
    return {"month": month, "notice": notice_date(t), "terms": terms, "rows": rows,
            "notes": notes, "prefs": prefs, "extras": extras}


# 주택도시기금 쪽의 금리 칸(<td id="LOANRATE7">). 표에는 자리만 있고 값은 NewBabyGetInform.jsp 가 따로 준다.
RATE_ID = re.compile(r'id="(LOANRATE\d*)"')
RATE_KV = re.compile(r'"(LOANRATE\d*)"\s*:\s*"(\d+(?:\.\d+)?)"')


def cell(html: str) -> str:
    return " ".join(text(html).replace("|", " ").split())


def parse_fund_table(page: str, answer: str):
    """금리 자리표가 든 표에서 소득 구간·만기를 읽고, 답에서 받은 값을 끼운다. 한 칸이라도 비면 None."""
    vals = {k: float(v) for k, v in RATE_KV.findall(answer)}
    table = next((t for t in re.findall(r"(?is)<table.*?</table>", page) if RATE_ID.search(t)), None)
    if not table:
        return None
    terms, rows = [], []
    for tr in re.findall(r"(?is)<tr\b.*?</tr>", table):
        ids = RATE_ID.findall(tr)
        heads = [cell(h) for h in re.findall(r"(?is)<th\b.*?</th>", tr)]
        if not ids:
            terms = [h for h in heads if TERM.match(h)] or terms
            continue
        rates = [vals.get(i) for i in ids]
        band = heads[-1].lstrip("~ ") if heads else ""
        if not band or len(rates) != len(terms) or None in rates:
            return None
        rows.append({"band": band, "rates": rates})
    return {"terms": terms, "rows": rows} if rows else None


def parse_didimdol(page: str, answer: str, newlywed_page: str = "", newlywed_answer: str = "") -> dict:
    lines = [" ".join(l.split()) for l in text(page).split("\n")]
    find = lambda *keys: next((l for l in lines if all(k in l for k in keys)), None)  # noqa: E731
    notes = [n for n in [find("지방 소재인 경우", "인하")] if n]
    prefs = [p[:400] for p in [find("한부모가구 연", "다자녀가구 연")] if p]
    # 청약저축 우대는 가입 기간별 세 줄로 흩어져 있다. 한 줄로 모은다.
    saving = re.findall(r"(\d+)년 이상이고 (\d+)회차 이상 납입한 경우\s*:\s*연 ([\d.]+%p)", "\n".join(lines))
    if saving:
        prefs.append("청약(종합)저축 가입자 추가 우대: " + ", ".join(f"{y}년·{n}회 이상 {r}" for y, n, r in saving[:3]))
    # 이 쪽에는 공시일이 없다. 없는 날짜를 지어내지 않고 비워 두면 화면이 읽은 날을 대신 적는다.
    return {"month": None, "notice": None,
            "general": parse_fund_table(page, answer),
            "first_newlywed": parse_fund_table(newlywed_page, newlywed_answer),
            "notes": notes, "prefs": prefs, "floor": find("최종금리가", "미만인 경우")}


def direct(url: str) -> str:
    """잠깐의 접속 오류는 두 번까지 다시 한다. 거절(4xx)은 다시 해도 같으므로 바로 끝낸다."""
    for attempt in range(3):
        try:
            r = requests.get(url, timeout=(10, 30), headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
            r.raise_for_status()
            return r.text
        except requests.RequestException as e:
            refused = isinstance(e, requests.HTTPError) and e.response is not None and e.response.status_code < 500
            if refused or attempt == 2:
                raise
            time.sleep(5)


def relay(url: str) -> str:
    """서울 서버(/api/cron/probe?full=1)가 대신 읽은 본문.
    고친 코드가 main 에 들어온 직후에는 새 서버가 아직 안 올라와(배포 3~4분) 답에 body 가 없다. 그때는 기다렸다 다시 묻는다."""
    global _waits_left
    last = "답 없음"
    for n in range(10):
        old_server = True
        try:
            r = requests.get(f"{RELAY}/api/cron/probe", params={"url": url, "full": "1"},
                             headers={"Authorization": f"Bearer {RELAY_SECRET}"}, timeout=90)
            if r.status_code == 401:
                raise RuntimeError("서울 서버가 인증을 거절했다(CRON_SECRET 을 확인한다)")
            o = ((r.json().get("out") or [{}])[0]) if r.ok else {}
            if o.get("status") == 200 and o.get("body"):
                return o["body"]
            old_server = "body" not in o
            last = f"서버 {r.status_code}, 누리집 {o.get('status')}"
        except (requests.RequestException, ValueError) as e:
            last = type(e).__name__
        if old_server:
            if _waits_left <= 0:
                break
            _waits_left -= 1
            time.sleep(45)
        elif n >= 2:   # 서버는 새것인데 누리집이 안 열린다 — 더 기다려도 같다
            break
        else:
            time.sleep(10)
    raise RuntimeError(f"서울 서버로도 못 읽었다({last}): {url}")


def fetch(url: str) -> str:
    host = url.split("/")[2]
    if host not in _blocked:
        try:
            return direct(url)
        except requests.RequestException as e:
            if not (RELAY and RELAY_SECRET):
                raise
            _blocked.add(host)
            print(f"  {host}: 바로 읽지 못했다({type(e).__name__}) — 서울 서버를 거쳐 읽는다")
    return relay(url)


def fund_rates(product: str) -> str:
    # 화면은 POST 로 묻지만 GET 으로도 같은 답을 준다(2026-12-26 확인). 서울 서버는 GET 만 대신 읽어 준다.
    return fetch(f"{FUND_RATES}?newBabyGetBuySelect=newMearryHouse&productgb={product}")


def read_bogeumjari():
    b = parse_bogeumjari(text(fetch(BOGEUM)))
    return b if b["rows"] else None


def read_didimdol():
    d = parse_didimdol(fetch(DIDIM), fund_rates("F"), fetch(NEWLYWED), fund_rates("H"))
    return d if d["general"] else None


def try_read(name: str, read):
    try:
        v = read()
        if v is None:
            print(f"{name}: 표를 읽지 못했다")
        return v
    except Exception as e:  # noqa: BLE001 — 한쪽이 죽어도 다른 쪽은 읽는다
        print(f"{name}: 읽기 실패 — {type(e).__name__}: {e}")
        return None


def assemble(b, d, prev, today: str):
    """새로 읽은 표(b, d)와 지난 저장분(prev)으로 저장할 값을 만든다. (값 또는 None, 못 읽은 쪽 이름들)

    2026-12-25 디딤돌 누리집이 막히자 멀쩡히 읽힌 보금자리론까지 저장되지 않았다. 한쪽을 못 읽으면
    그쪽만 지난 표를 그대로 두고, 그 표를 읽은 날은 쪽마다 checked 에 따로 적는다(화면의 '기준' 날짜).
    둘 다 못 읽었거나, 못 읽은 쪽의 지난 표가 없으면 저장하지 않는다."""
    prev = prev or {}
    out, stale = {}, []
    for key, name, new, must in (("bogeumjari", "보금자리론", b, "rows"), ("didimdol", "디딤돌", d, "general")):
        if new:
            out[key] = {**new, "checked": today}
            continue
        stale.append(name)
        old = prev.get(key) or {}
        if not old.get(must):
            return None, stale
        out[key] = {"checked": prev.get("checked"), **old}   # 예전 저장분에는 쪽별 날짜가 없다
    if len(stale) == 2:
        return None, stale
    return {"ok": True, "checked": today, "sources": {"bogeumjari": BOGEUM, "didimdol": DIDIM}, **out}, stale


def main():
    dry = "--dry" in sys.argv
    today = datetime.now(KST).date().isoformat()
    b = try_read("보금자리론", read_bogeumjari)
    d = try_read("디딤돌", read_didimdol)
    if b:
        print(f"보금자리론 {b['month']} 공시 {b['notice']}: {len(b['rows'])}행 × {len(b['terms'])}만기, 우대 {len(b['prefs'])}개")
        for r in b["rows"]:
            print("  ", r["name"], r["rates"])
    if d:
        print(f"디딤돌: 일반 {len(d['general']['rows'])}행, 생애최초신혼 {len((d['first_newlywed'] or {}).get('rows', []))}행")
    sb = prev = None
    if not dry:
        from supabase import create_client
        sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
        if bool(b) != bool(d):   # 한쪽만 읽혔다 — 못 읽은 쪽은 지난 표를 가져온다
            got = sb.table("site_settings").select("value").eq("key", KEY).limit(1).execute().data
            prev = got[0]["value"] if got else None
    data, stale = assemble(b, d, prev, today)
    if not data:
        print("저장하지 않는다 — 못 읽은 표: " + ", ".join(stale))
        sys.exit(1)
    if dry:
        print(json.dumps(data, ensure_ascii=False)[:800])
        return
    sb.table("site_settings").upsert({"key": KEY, "value": data, "updated_at": "now()"}, on_conflict="key").execute()
    print("저장:", KEY)
    if stale:
        # 읽힌 쪽은 저장했다. 못 읽은 쪽이 있다는 것은 실패로 남겨 상태 점검에 보이게 한다.
        print(f"::error::{', '.join(stale)} 표를 못 읽어 지난 표를 그대로 뒀다")
        sys.exit(1)


if __name__ == "__main__":
    main()
