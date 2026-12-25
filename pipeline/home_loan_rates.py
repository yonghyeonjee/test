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

표를 하나도 못 읽으면 저장하지 않고 실패로 끝낸다 — 빈 표를 덮어쓰는 것보다
지난달 표가 낫다.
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


def fetch(url: str, data: dict | None = None) -> str:
    """data 가 있으면 POST. 잠깐의 접속 오류는 두 번까지 다시 한다."""
    for attempt in range(3):
        try:
            r = requests.request("POST" if data else "GET", url, data=data, timeout=30,
                                 headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
            r.raise_for_status()
            return r.text
        except requests.RequestException:
            if attempt == 2:
                raise
            time.sleep(5)


def fund_rates(product: str) -> str:
    return fetch(FUND_RATES, {"newBabyGetBuySelect": "newMearryHouse", "productgb": product})


def build(bog_text: str, d: dict) -> dict:
    b = parse_bogeumjari(bog_text)
    ok = bool(b["rows"]) and bool(d["general"])
    return {"ok": ok, "checked": datetime.now(KST).date().isoformat(),
            "sources": {"bogeumjari": BOGEUM, "didimdol": DIDIM},
            "bogeumjari": b, "didimdol": d}


def main():
    dry = "--dry" in sys.argv
    d = parse_didimdol(fetch(DIDIM), fund_rates("F"), fetch(NEWLYWED), fund_rates("H"))
    data = build(text(fetch(BOGEUM)), d)
    b, d = data["bogeumjari"], data["didimdol"]
    print(f"보금자리론 {b['month']} 공시 {b['notice']}: {len(b['rows'])}행 × {len(b['terms'])}만기, 우대 {len(b['prefs'])}개")
    for r in b["rows"]:
        print("  ", r["name"], r["rates"])
    print(f"디딤돌: 일반 {len((d['general'] or {}).get('rows', []))}행, 생애최초신혼 {len((d['first_newlywed'] or {}).get('rows', []))}행")
    if not data["ok"]:
        print("표를 읽지 못했다 — 저장하지 않는다")
        sys.exit(1)
    if dry:
        print(json.dumps(data, ensure_ascii=False)[:800])
        return
    from supabase import create_client
    sb = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    sb.table("site_settings").upsert({"key": KEY, "value": data, "updated_at": "now()"}, on_conflict="key").execute()
    print("저장:", KEY)


if __name__ == "__main__":
    main()
