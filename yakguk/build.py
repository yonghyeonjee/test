"""
build.py — DB 를 읽어 문연약국(약국·병원 찾기) 사이트를 HTML·JSON 파일로 만들어 낸다. 서버에서 도는 앱은 없다.

  python yakguk/build.py                  # yakguk/out 에 만든다(SUPABASE_URL, SUPABASE_ANON_KEY)
  python yakguk/build.py --out 다른폴더

만드는 것
  /                            첫 화면(내 주변 찾기, 지역 고르기)
  /서울/                        시·도
  /서울/강남구/  /경기/수원시/     시·군·구. 구가 있는 시는 시 하나로 묶는다
  /경기/수원시/장안구/            그 시의 구
  /서울/강남구/역삼동/            동네(약국이 있는 읍·면·동)
  /about/                      자료 출처와 쓰는 법
  /data/…                      화면이 부르는 자료: 시·군·구별(area), 0.05도 칸별(p 약국, h 병의원), 응급실(e), 공휴일
  /a/<해시>/                    app.js·open.js·style.css 와 그림. 내용이 바뀌면 주소가 바뀌어 오래 캐시해도 된다

"지금 영업 중"은 만들 때가 아니라 손님 브라우저에서 센다(site/open.js). 검색에 잡혀야 하는 글(응급실, 일요일·공휴일·
밤늦게 여는 약국, 동네 약국의 영업시간)은 HTML 에 그대로 적는다 — 네이버는 자바스크립트로 그린 목록을 잘 읽지 못한다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import re
import shutil
import sys
import time
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
from urllib.parse import quote

HERE = Path(__file__).parent
SITE = "https://yakguk.knowhow-it.com"
NAME = "문연약국"
TAGLINE = "지금 문 연 약국·병원 찾기"
TILE = 0.05  # site/app.js STEP 과 같게
KST = dt.timezone(dt.timedelta(hours=9))
CODE = {"pharmacy": "p", "hospital": "h", "emergency": "e"}
# 시·도 → (주소에 쓰는 이름, 화면에 적는 이름)
SIDO = {
    "서울특별시": ("서울", "서울"), "부산광역시": ("부산", "부산"), "대구광역시": ("대구", "대구"),
    "인천광역시": ("인천", "인천"), "대전광역시": ("대전", "대전"), "울산광역시": ("울산", "울산"),
    "세종특별자치시": ("세종", "세종"), "경기도": ("경기", "경기"), "강원특별자치도": ("강원", "강원"),
    "충청북도": ("충북", "충북"), "충청남도": ("충남", "충남"), "전북특별자치도": ("전북", "전북"),
    "전남광주통합특별시": ("전남광주", "광주·전남"), "경상북도": ("경북", "경북"), "경상남도": ("경남", "경남"),
    "제주특별자치도": ("제주", "제주"),
}
# 2026년 7월 인천 행정구역 개편(중구·동구 → 제물포구·영종구, 서구 → 서해구·검단구). 자료의 주소는 옛 이름이 아직 많아
# 새 구로 옮겨 적는다: (기본, 갈라지는 구, 그 구의 동, 동을 모를 때 자리로 가르는 법).
# 자리 기준은 새 주소로 적힌 곳들에서 쟀다(2026-12-26: 영종 경도 ≤126.58·제물포 ≥126.60, 서해 위도 ≤37.567·검단은 그 북쪽).
INCHEON = {
    "남구": ("미추홀구", None, (), None),
    "동구": ("제물포구", None, (), None),
    "중구": ("제물포구", "영종구", ("운서동", "운남동", "운북동", "중산동", "을왕동", "남북동", "덕교동", "무의동"), lambda lat, lng: lng < 126.59),
    "서구": ("서해구", "검단구", ("마전동", "당하동", "원당동", "불로동", "대곡동", "금곡동", "오류동", "왕길동", "백석동"), lambda lat, lng: lat > 37.575),
}
GU_SHARE = 0.9  # 구가 있는 시: 약국의 이만큼이 구를 적었을 때만 구·동 쪽을 구별로 만든다(부천·화성은 구가 새로 생겨 섞여 있다)
LATE = 2200  # 밤늦게 여는 약국: 평일에 이 시각 뒤까지
CAP = 80  # 시·군·구 쪽에 글로 적는 목록의 길이
CAP_HOSPITAL = 100  # 동네 쪽에 글로 적는 병의원 수
SHOW = 6  # 글로 적는 목록에서 처음에 펼쳐 두는 수. 나머지는 접어 둔다(글은 HTML 에 그대로 있어 검색에는 읽힌다)
SHOW_AREAS = 12  # 지역 타일도 이만큼만 펼쳐 둔다
FAQ = [
    ("휴일 당번약국(일요일·공휴일 약국)은 어떻게 찾나요?",
     "‘내 주변에서 찾기’를 누른 뒤 ‘일요일’이나 ‘공휴일’을 고르면 그날 문 여는 약국이 가까운 순서로 나와요. 지역을 고르면 그 지역에서 일요일·공휴일에 여는 약국을 영업시간과 함께 볼 수 있어요."),
    ("심야약국은 어떻게 찾나요?",
     "‘심야’를 고르면 오늘 밤 10시 이후까지 여는 약국만 보여요. 지역 쪽에는 밤늦게 여는 약국을 따로 모아 두었어요."),
    ("설·추석 같은 명절에도 맞나요?",
     "오늘이 공휴일이면 요일 시간이 아니라 약국·병원이 알린 공휴일 영업시간으로 따져요. 공휴일 시간을 알리지 않은 곳은 ‘확인 필요’로 표시하니 가기 전에 전화로 확인해 주세요."),
    ("밤에 갑자기 아프면 어디로 가야 하나요?",
     "응급 상황이면 먼저 119에 전화하세요. ‘응급실’을 누르면 가까운 응급실과 전화번호가 나와요. 119에서는 문 연 병원과 약국도 알려 줘요."),
]


# ── 자료 ──────────────────────────────────────────────────────────────────

def read_all(url: str, key: str, table: str, order: str, cols: str) -> list[dict]:
    """1000줄씩 끝까지. 앞 묶음의 마지막 값 뒤부터 읽어 뒤쪽도 느려지지 않는다."""
    import requests
    out: list[dict] = []
    while True:
        q = {"select": cols, "order": order, "limit": "1000"}
        if out:
            q[order] = f"gt.{out[-1][order]}"
        waits = (2, 5, 15, 30, 60)   # DB 는 다른 사이트와 같이 쓴다. 저쪽이 큰 자료를 넣는 동안은 몇 분씩 느리다
        for attempt in range(len(waits) + 1):
            try:
                # 머리글 둘 다: 옛 꼴(JWT) 키와 새 꼴(sb_publishable_…) 키가 모두 이렇게 읽힌다(supabase-js 가 보내는 것과 같다).
                r = requests.get(f"{url}/rest/v1/{table}", params=q, headers={"apikey": key, "Authorization": f"Bearer {key}"}, timeout=60)
                r.raise_for_status()
                break
            except requests.RequestException:
                if attempt == len(waits):
                    raise
                time.sleep(waits[attempt])
        got = r.json()
        out += got
        if len(got) < 1000:
            return out


def locate(p: dict) -> tuple[str, str, str, str] | None:
    """기관 → (시·도, 시·군, 구, 동). 쪽을 만들 수 없는 주소면 None. 구는 '수원시 장안구' 의 뒤쪽이고 없으면 ''."""
    sido = p.get("sido")
    if sido not in SIDO:
        return None
    sgg, dong = p.get("sigungu") or "", p.get("dong") or ""
    # 동 이름이 아닌 것: '상가' 처럼 끝이 '가' 인데 '○○동3가' 꼴이 아닌 것
    if dong.endswith("가") and not re.search(r"\d가$", dong):
        dong = ""
    if sido == "세종특별자치시":
        return sido, "", "", dong
    if not sgg:
        return None
    if sido == "인천광역시" and sgg in INCHEON:
        base, other, dongs, by_xy = INCHEON[sgg]
        sgg = other if other and (dong in dongs or (not dong and p.get("lat") is not None and by_xy(p["lat"], p["lng"]))) else base
    city, _, gu = sgg.partition(" ")
    return sido, city, gu, dong


def phone(raw: str | None) -> str:
    """전화번호를 '02-555-0123' 꼴로 고르게. 걸 수 없는 것은 ''.

    자료에는 '031)915-2275', '031 915 2275', 여러 회선을 적은 '031-385-7570~3', 끊는 자리가 틀린 '050-71424-0368',
    지역번호가 없는 것이 섞여 있다. 숫자만 남겨 그대로 걸면 '~3' 의 3 이 붙어 엉뚱한 번호가 된다."""
    d = re.sub(r"\D", "", re.split(r"[~,/]", raw or "")[0])
    if re.fullmatch(r"1[5-8]\d{6}", d):  # 1588-0000 같은 전국 번호
        return f"{d[:4]}-{d[4:]}"
    if not d.startswith("0"):
        return ""
    cut = 2 if d.startswith("02") else 4 if d.startswith("050") else 3
    rest = d[cut:]
    return f"{d[:cut]}-{rest[:-4]}-{rest[-4:]}" if len(rest) in (7, 8) else ""


def hours_text(h: dict) -> str:
    return "|".join("-".join(h[str(d)]) if h.get(str(d)) else "" for d in range(1, 9))


def row(p: dict) -> list:
    """화면이 쓰는 한 줄. 칸 차례는 site/app.js 와 같다."""
    r5 = lambda v: None if v is None else round(v, 5)
    return [CODE[p["kind"]], p["name"], p["addr"] or "", p["tel"] or "", p["gu"], p["dong"], r5(p["lat"]), r5(p["lng"]), hours_text(p["hours"])]


class Node:
    """쪽 하나가 맡는 지역. path 는 주소 조각들: ('서울', '강남구', '역삼동')."""

    def __init__(self, level: str, path: tuple[str, ...], label: str, parent: "Node | None" = None):
        self.level, self.path, self.label, self.parent = level, path, label, parent
        self.rows: list[dict] = []
        self.kids: dict[str, Node] = {}

    @property
    def url(self) -> str:
        return "/" + "".join(quote(x) + "/" for x in self.path)

    @property
    def name(self) -> str:
        """목록과 현재 위치에 적는 짧은 이름: '강남구', '역삼동'. 광주의 구는 전남의 시·군과 섞여 보여 '광주 서구' 로 적는다."""
        if self.level == "sido" or (self.level == "city" and self.label.startswith("광주 ")):
            return self.label
        return self.path[-1]

    def kid(self, level: str, name: str, label: str) -> "Node":
        if name not in self.kids:
            self.kids[name] = Node(level, (*self.path, name), label, self)
        return self.kids[name]

    def of(self, kind: str) -> list[dict]:
        return [p for p in self.rows if p["kind"] == kind]

    def walk(self):
        yield self
        for k in self.kids.values():
            yield from k.walk()


def city_label(sido: str, city: str) -> str:
    """'서울 강남구', '경기 수원시'. 광주·전남은 사람들이 찾는 이름으로: '광주 서구', '전남 목포시'."""
    if sido == "전남광주통합특별시":
        return f"{'광주' if city.endswith('구') else '전남'} {city}"
    return f"{SIDO[sido][1]} {city}"


def tree(places: list[dict]) -> tuple[list[Node], int]:
    """시·도 → 시·군·구 → (구) → 동. 돌려주는 것은 시·도들과, 주소를 몰라 빠진 기관 수."""
    placed, lost = [], 0
    for p in places:
        at = locate(p)
        if not at:
            lost += 1
            continue
        placed.append((p, *at))
    # 구가 있는 시인데 구를 적지 않은 약국이 많으면(부천·화성) 구로 나누지 않는다. 반쪽짜리 구 쪽을 만들지 않으려는 것.
    seen: dict = defaultdict(lambda: [0, 0])
    for p, sido, city, gu, dong in placed:
        if p["kind"] == "pharmacy":
            seen[sido, city][0] += 1
            seen[sido, city][1] += bool(gu)
    split = {k for k, (n, with_gu) in seen.items() if with_gu and with_gu >= n * GU_SHARE}

    tops: dict[str, Node] = {}
    for p, sido, city, gu, dong in placed:
        short, shown = SIDO[sido]
        top = tops.setdefault(sido, Node("sido", (short,), shown))
        if (sido, city) not in split:
            gu = ""
        p = {**p, "gu": gu, "dong": dong, "hours": p.get("hours") or {}, "tel": phone(p.get("tel"))}
        top.rows.append(p)
        area = top
        if city:
            area = top.kid("city", city, city_label(sido, city))
            area.rows.append(p)
        if gu:
            area = area.kid("gu", gu, f"{city} {gu}")
            area.rows.append(p)
        # 구가 있는 시에서 구를 적지 않은 곳은 동 쪽을 만들지 않는다(같은 이름의 동이 다른 구에도 있다).
        if dong and not ((sido, city) in split and not gu):
            area.kid("dong", dong, f"{area.label} {dong}").rows.append(p)
    for top in tops.values():
        for n in top.walk():
            n.kids = dict(sorted(n.kids.items()))
            # 약국이 없는 동네 쪽은 만들지 않는다(내용이 얇다). 그 병의원은 시·군·구 쪽에서 찾는다.
            n.kids = {k: v for k, v in n.kids.items() if v.level != "dong" or v.of("pharmacy")}
    return [tops[s] for s in SIDO if s in tops], lost


# ── 글 ────────────────────────────────────────────────────────────────────

def clock(t: str) -> str:
    h, m = int(t[:2]), t[2:]
    return "24:00" if (h, m) == (24, "00") else f"{h % 24:02d}:{m}"


def span(v: list[str]) -> str:
    """'09:00–18:00'. 23:59 에 닫는다고 적은 곳은 자정까지로 본다(site/open.js slot 과 같게)."""
    a, b = v[0], "2400" if v[1] == "2359" else v[1]
    if (a, b) == ("0000", "2400"):
        return "24시간"
    return f"{clock(a)}–{'다음 날 ' if int(b) > 2400 or int(b) <= int(a) else ''}{clock(b)}"


def weekdays(h: dict) -> list[tuple[str, list[str] | None]]:
    """평일을 같은 시간끼리 묶는다: [('평일', ['0900', '1900'])] 또는 [('월·수', […]), ('화', […]), ('목·금', None)]."""
    wk = [h.get(str(d)) for d in range(1, 6)]
    if all(v == wk[0] for v in wk):
        return [("평일", wk[0])]
    same: dict = {}
    for d, v in zip("월화수목금", wk):
        same.setdefault(tuple(v) if v else None, []).append(d)
    return [("·".join(ds), list(v) if v else None) for v, ds in same.items()]


def week_parts(h: dict) -> list[tuple[str, bool]]:
    """요일별 영업시간을 알약 하나씩으로: [('평일 09:00–19:00', True), ('토 09:00–14:00', True), ('일 쉼', False), ('공휴일 정보 없음', False)]."""
    if not h:
        return [("영업시간 정보 없음", False)]
    days = [*((name, v, "쉼") for name, v in weekdays(h)), ("토", h.get("6"), "쉼"), ("일", h.get("7"), "쉼"), ("공휴일", h.get("8"), "정보 없음")]
    return [(f"{name} {span(v) if v else none}", bool(v)) for name, v, none in days]


def week_text(h: dict) -> str:
    """'평일 09:00–19:00 · 토 09:00–14:00 · 일 쉼 · 공휴일 정보 없음'."""
    return " · ".join(t for t, _ in week_parts(h))


def is_late(v: list[str] | None) -> bool:
    """밤 10시나 그 뒤까지 여는 시간인가(자정을 넘겨 닫는 것 포함)."""
    return bool(v) and (int(v[1]) >= LATE or int(v[1]) <= int(v[0]))


def closes_late(h: dict) -> bool:
    """평일 가운데 하루라도 밤 10시 넘어까지 여는가."""
    return any(is_late(h.get(str(d))) for d in range(1, 6))


def by_place(p: dict) -> tuple:
    return (p["dong"] or "힣", p["name"])


ICONS = ""  # site/icons.svg 의 주소. build() 가 채운다.
# 화면의 꾸밈은 이모지 대신 한 벌의 선 아이콘(site/icons.svg)으로 그린다. 예전 이모지 자리는 여기서 아이콘으로 바꾼다.
EMOJI_ICON = {"💊": "pill", "🏥": "clinic", "🚑": "siren", "🚨": "siren", "🌙": "moon", "☀️": "sun", "🗓️": "calendar", "📍": "pin",
              "🗺️": "map", "💬": "help", "🧭": "layers", "🗂️": "layers", "⏰": "clock", "☎️": "phone", "📞": "phone", "📤": "share",
              "🎁": "gift", "🏠": "house", "🔧": "shield"}


def ic(name: str, cls: str = "i") -> str:
    """선 아이콘 하나. 화면 읽어 주는 프로그램은 건너뛴다."""
    return f'<svg class="{cls}" aria-hidden="true" focusable="false"><use href="{ICONS}#{name}"/></svg>'


def em(icon: str) -> str:
    """꾸밈. 아이콘이 있는 것은 선 아이콘으로, 없는 것은 이모지로 둔다."""
    name = EMOJI_ICON.get(icon)
    return ic(name) if name else f'<span class="e" aria-hidden="true">{icon}</span>'


def h2(icon: str, text: str, anchor: str = "") -> str:
    """이모지를 앞에 단 작은 제목. anchor 는 쪽 머리의 알약이 건너뛰어 올 이름."""
    attr = f' id="{anchor}"' if anchor else ""
    return f"<h2{attr}>{em(icon)}{text}</h2>"


AD_SLOTS = ("top", "mid", "bottom")  # 광고 지면. 관리자(/admin/)가 채우기 전에는 숨겨 둔다(빈 상자를 보이지 않는다).


def ad(slot: str) -> str:
    """광고 자리. site/app.js 가 관리자가 켠 광고로 채운다."""
    return f'<aside class="ad" data-ad="{slot}" aria-label="광고" hidden></aside>'


def fold(items: list[str], show: int, cls: str) -> str:
    """처음 show 개만 펼쳐 두고 나머지는 접는다. 두세 개 남은 것은 접지 않는다."""
    head, tail = (items, []) if len(items) <= show + 3 else (items[:show], items[show:])
    out = f'<ul class="{cls}">{"".join(head)}</ul>'
    if tail:
        out += f'<details class="fold"><summary>나머지 {len(tail):,}곳 더 보기</summary><ul class="{cls}">{"".join(tail)}</ul></details>'
    return out


LD_TYPE = {"pharmacy": "Pharmacy", "hospital": "MedicalClinic", "emergency": "Hospital"}
LD_DAY = {"1": "Monday", "2": "Tuesday", "3": "Wednesday", "4": "Thursday", "5": "Friday", "6": "Saturday", "7": "Sunday", "8": "PublicHolidays"}


def place_ld(p: dict) -> dict:
    """한 곳의 schema.org 자료(Pharmacy·MedicalClinic·Hospital): 이름·전화·주소·좌표·요일별 영업시간."""
    x: dict = {"@type": LD_TYPE.get(p["kind"], "MedicalOrganization"), "name": p["name"]}
    if p.get("tel"):
        x["telephone"] = p["tel"]
    if p.get("addr"):
        x["address"] = {"@type": "PostalAddress", "streetAddress": p["addr"], "addressCountry": "KR"}
    if p.get("lat") is not None and p.get("lng") is not None:
        x["geo"] = {"@type": "GeoCoordinates", "latitude": round(p["lat"], 5), "longitude": round(p["lng"], 5)}
    same: dict = {}
    for d, v in sorted((p.get("hours") or {}).items()):
        if d in LD_DAY and v:
            same.setdefault(tuple(v), []).append(LD_DAY[d])
    spec = []
    for (a, b), days in same.items():
        b = "2400" if b == "2359" else b
        spec.append({"@type": "OpeningHoursSpecification", "dayOfWeek": days, "opens": clock(a), "closes": "23:59" if b == "2400" else clock(b)})
    if spec:
        x["openingHoursSpecification"] = spec
    if p["kind"] == "emergency":
        x["medicalSpecialty"] = "Emergency"
    return x


def list_ld(name: str, places: list[dict]) -> dict:
    """목록 쪽의 ItemList. 쪽에 글로 적은 곳만 넣는다."""
    return {"@context": "https://schema.org", "@type": "ItemList", "name": name, "numberOfItems": len(places),
            "itemListElement": [{"@type": "ListItem", "position": i, "item": place_ld(p)} for i, p in enumerate(places, 1)]}


def pid(p: dict) -> str:
    """목록의 한 곳을 가리키는 이름(검색 결과가 이 자리로 건너뛴다). 이름·주소로 만들어 자료를 다시 받아도 같다."""
    return "p" + hashlib.md5(f'{p["name"]}|{p["addr"] or ""}'.encode()).hexdigest()[:7]


def rows(places: list[dict], chips, cap: int | None = None, more: str = "", show: int = SHOW, ids: bool = False) -> str:
    """검색에 읽히라고 HTML 에 적는 목록: 이름 · 전화 · 영업시간 알약 · 주소. chips(p) 는 [(글, 여는 날인가)]."""
    cut = places if cap is None else places[:cap]
    off = ' class="off"'

    def li(p: dict) -> str:
        call = f' <a class="r-call" href="tel:{p["tel"].replace("-", "")}">{em("📞")}{p["tel"]}</a>' if p["tel"] else ""
        hrs = " ".join(f"<span{'' if on else off}>{escape(t)}</span>" for t, on in chips(p))
        return (f'<li{f' id="{pid(p)}"' if ids else ""}><div class="r-top"><h3 class="r-name">{escape(p["name"])}</h3>{call}</div>' + (f'<p class="hrs">{hrs}</p>' if hrs else "")
                + (f'<p class="r-addr">{escape(p["addr"])}</p>' if p["addr"] else "") + "</li>")

    rest = f'<p class="dim">이 밖에 {len(places) - len(cut):,}곳이 더 있어요. {more}</p>' if len(places) > len(cut) else ""
    return fold([li(p) for p in cut], show, "rows") + rest


def links(items: list[tuple[str, str, int | None]], cls: str = "areas", show: int = 10 ** 6) -> str:
    """지역 타일."""
    return fold([f'<li><a href="{url}"><b>{escape(name)}</b>{"" if n is None else f"<span>약국 {n:,}</span>"}</a></li>' for name, url, n in items], show, cls)


def n_of(node: Node, kind: str = "pharmacy") -> int:
    return sum(p["kind"] == kind for p in node.rows)


# ── 쪽 ────────────────────────────────────────────────────────────────────

ER_NOTE = '<p class="dim">응급실은 24시간 열지만, 가기 전에 전화로 진료가 되는지 확인하세요.</p>'


class Site:
    def __init__(self, assets: str, updated: str, seo: dict | None = None, db: tuple[str, str] | None = None, admin_assets: str = ""):
        self.assets, self.updated, self.seo, self.db = assets, updated, seo or {}, db
        self.admin_assets = admin_assets  # 관리자 화면 코드는 /admin/ 밑에 따로 둔다(손님 쪽은 읽지 않는다)

    def page(self, title: str, desc: str, url: str, body: str, crumbs: list[tuple[str, str]] = (), noindex: bool = False, ld: list[dict] = (), admin: bool = False) -> str:
        e, full = escape, SITE + url
        nav = ""
        if crumbs:
            trail, cur = [("홈", "/"), *crumbs], ' aria-current="page"'
            nav = '<nav class="crumbs" aria-label="현재 위치">' + "".join(
                f'<a href="{u}"{cur if i == len(trail) - 1 else ""}>{e(n)}</a>' for i, (n, u) in enumerate(trail)) + "</nav>"
        ld = list(ld)
        if url == "/":
            ld.append({"@context": "https://schema.org", "@type": "WebSite", "name": NAME, "alternateName": [f"{NAME} - {TAGLINE}", "문 연 약국"], "url": SITE + "/", "inLanguage": "ko",
                       "publisher": {"@type": "Organization", "name": NAME, "url": SITE + "/", "logo": {"@type": "ImageObject", "url": SITE + "/apple-touch-icon.png", "width": 180, "height": 180}}})
        if crumbs:
            ld.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": i, "name": n, "item": SITE + u} for i, (n, u) in enumerate([(NAME, "/"), *crumbs], 1)]})
        # 이름에 "</script>" 가 들어 있어도 스크립트가 끊기지 않게 "<" 를 바꿔 적는다.
        script = "".join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + "</script>" for x in ld)
        robots = '<meta name="robots" content="noindex">' if noindex else f'<link rel="canonical" href="{full}">'
        # 검색엔진 소유 확인(관리자 화면에서 넣는다)
        for name, k in (("naver-site-verification", "naver"), ("google-site-verification", "google")):
            if str(self.seo.get(k) or "").strip():
                robots += f'<meta name="{name}" content="{e(str(self.seo[k]).strip())}">'
        if url == "/":  # 빙 웹마스터 도구 소유확인은 첫 화면만 본다. 지우면 소유확인이 풀린다
            robots += '<meta name="msvalidate.01" content="B13EE73930773CAF8A1185B6B91E3B72">'
        # 광고 설정을 읽을 DB 주소와 공개 키(anon — 읽기만 된다)
        if self.db:
            robots += f'<meta name="yakguk-db" content="{e(self.db[0])}|{e(self.db[1])}">'
        return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}">{robots}
<meta property="og:site_name" content="{NAME}"><meta property="og:type" content="website"><meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{full}">
<meta property="og:image" content="{SITE}/og.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta property="og:image:alt" content="{NAME} — 지금 문 연 약국·병원을 지도와 영업시간으로 찾는 서비스"><meta name="twitter:card" content="summary_large_image">
<meta name="color-scheme" content="light dark"><meta name="theme-color" content="#0b7a57">
<link rel="icon" href="/favicon.ico" sizes="32x32"><link rel="icon" href="/icon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin><link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<link rel="stylesheet" href="{self.assets}/style.css">{f'<link rel="stylesheet" href="{self.admin_assets}/admin.css">' if admin else f'<script type="module" src="{self.assets}/app.js"></script>'}
<noscript><style>#finder,.quick,#near,#where,.sbox,.tabbar,.hero-search{{display:none}}</style></noscript>{script}</head>
<body class="{'adm' if admin else ''}"><a class="skip" href="#main">본문으로 건너뛰기</a>
<header class="bar"><div class="bar-in"><a class="brand" href="/" aria-label="{NAME} 첫 화면"><img src="/icon.svg" width="30" height="30" alt="{NAME} 로고"><span>{NAME}</span></a>
{'' if admin else f'<button class="sbox" type="button" data-search aria-haspopup="dialog">{ic("search")}<span>동네·약국 이름으로 찾기</span></button>'}
<span class="bar-r">{'' if admin else f'<button class="icon-btn" type="button" data-share hidden aria-label="이 쪽 공유">{ic("share")}</button>'}<a class="sos" href="tel:119">{ic("siren")}<span>119</span></a></span></div></header>
<main id="main">{nav}{body}{ad("bottom") if not noindex else ""}</main>
<footer><div class="foot-in">
<p class="tip">{ic("phone")}<span><b>가기 전에 꼭 전화해 보세요</b>실제 영업시간은 자료와 다를 수 있어요. 공휴일과 명절에는 바뀌는 곳이 많아요.</span></p>
<nav class="family" aria-label="함께 보면 좋은 곳"><a href="https://jiwon.knowhow-it.com/"><span class="fi fi-g">{ic("gift")}</span><span><b>나라지원</b><small>받을 수 있는 정부지원금 찾기</small></span>{ic("chev", "i go")}</a><a href="https://jip.knowhow-it.com/"><span class="fi fi-h">{ic("house")}</span><span><b>내집셈</b><small>매매·전세·월세 뭐가 나을까</small></span>{ic("chev", "i go")}</a></nav>
<div class="foot-meta"><a class="brand sm" href="/"><img src="/icon.svg" width="22" height="22" alt="">{NAME}</a><p>{TAGLINE} · 가입 없이 무료</p>
<p>자료: 국립중앙의료원·한국천문연구원(공공데이터포털) · {e(self.updated)} 기준</p><p><a href="/about/">자료와 쓰는 법</a> · <a href="/#regions">지역으로 찾기</a></p></div></div></footer>
{'' if admin else f'<nav class="tabbar" aria-label="빠른 이동"><a href="/" data-tab="home">{ic("home")}<span>홈</span></a><a href="/#near" data-tab="near">{ic("locate")}<span>내 주변</span></a><button type="button" data-tab="search" data-search>{ic("search")}<span>찾기</span></button><button type="button" data-tab="fav" data-fav>{ic("star")}<span>즐겨찾기</span></button></nav>'}
</body></html>
"""

    def finder(self, area: str = "", gu: str = "", dongs: list[tuple[str, str]] = (), picked: str = "", near: bool = True) -> str:
        """지금 문 연 곳 목록(site/app.js 가 그린다). dongs 는 (값, 보이는 이름).

        near: '내 주변에서 찾기' 단추를 여기 둘까(첫 화면은 위쪽 그림 칸에 있다).
        지역 자료가 있는 쪽은 받는 동안 빈 카드 셋을 보이고, 없는 쪽(첫 화면·시·도)은 위치를 받을 때까지 고르는 칸을 숨긴다(idle)."""
        dong = ""
        if dongs:
            dong = '<select id="dong" aria-label="동네 고르기" autocomplete="off"><option value="">동네 전체</option>' + "".join(
                f'<option value="{escape(v)}"{" selected" if v == picked else ""}>{escape(name)}</option>' for v, name in dongs) + "</select>"
        tab = lambda kind, icon, name, on="false": f'<button type="button" data-kind="{kind}" aria-pressed="{on}">{em(icon)}{name}</button>'
        chip = lambda when, label, on="false": f'<button type="button" data-when="{when}" aria-pressed="{on}">{label}</button>'
        btn = f'<button id="near" type="button">{ic("locate")}내 주변에서 찾기</button><p id="where" role="status"></p>' if near else ""
        idle, wait = ("", ' aria-busy="true">' + '<li class="place skel"></li>' * 3) if area else (' class="idle"', ">")
        return f"""<section id="finder"{idle} data-area="{escape(area)}" data-gu="{escape(gu)}"><h2 class="sr">지금 문 연 곳 찾기</h2>
{btn}<div class="ctrl"><div class="tabs" role="group" aria-label="찾는 곳">{tab("p", "💊", "약국", "true")}{tab("h", "🏥", "병원·의원")}{tab("e", "🚑", "응급실")}</div>
<div class="chips" id="whens" role="group" aria-label="여는 때">{chip("now", '<i class="dot"></i>지금 영업', "true")}{chip("late", em("🌙") + "심야")}{chip("sun", em("☀️") + "일요일")}{chip("hol", em("🗓️") + "공휴일")}{chip("all", "전체")}</div>
<div class="picks">{dong}<select id="sub" aria-label="병원 종류" autocomplete="off" hidden><option value="">모든 병원</option><option>병원·의원</option><option>치과</option><option>한의원</option><option>요양병원</option></select></div></div>
<p id="count" role="status"></p><div id="map" class="map" hidden></div><ul id="list"{wait}</ul><button id="more" type="button" hidden>더 보기</button></section>
<noscript><p class="dim">지금 문 연 곳을 골라 보려면 자바스크립트를 켜 주세요. 아래 목록은 그대로 볼 수 있어요.</p></noscript>"""

    @staticmethod
    def stats(items: list[tuple[str, str, int, str, str]]) -> str:
        """쪽 머리의 숫자 알약: (이모지, 이름, 수, 누르면 갈 곳, 색). 갈 곳이 있어도 수가 0 이면 누르지 못하게 글자만 적는다."""
        out = ""
        for icon, name, n, to, cls in items:
            inner = f"{em(icon)}{name} <b>{n:,}</b>"
            cell = f'<a href="{to}">{inner}</a>' if to and n else f"<span>{inner}</span>"
            out += f'<li class="{cls}">{cell}</li>' if cls else f"<li>{cell}</li>"
        return f'<ul class="stats">{out}</ul>'

    def head(self, h1: str, lead: str, stats: str = "", place: str = "") -> str:
        """쪽 머리: 오늘 날짜(app.js 가 적는다) · 제목 · 숫자 알약 · 한 줄 설명. place 가 있으면 지역 지도 그림을 곁들인다."""
        art = (f'<img class="head-art" src="{self.assets}/area.svg" width="120" height="96" alt="{escape(place)} 약국·병원 위치를 표시한 지도 그림">'
               if place else "")
        return f'<div class="phead">{art}<p id="today" class="eyebrow"></p><h1>{h1}</h1></div>{stats}<p class="lead">{lead}</p>'

    @staticmethod
    def crumbs(node: Node) -> list[tuple[str, str]]:
        out, n = [], node
        while n:
            out.append((n.name, n.url))
            n = n.parent
        return out[::-1]

    def sido_page(self, node: Node) -> str:
        """시·군·구를 고르는 쪽. 세종은 시·군·구가 없어 area_page 로 만든다."""
        name, ph, er, e = node.label, n_of(node), sorted(node.of("emergency"), key=lambda p: (p["addr"] or "", p["name"])), escape
        body = self.head(f"{e(name)} 약국·병원 찾기", f"{e(name)}에서 지금 문 연 약국·병원·응급실을 찾아보세요. 시·군·구를 고르면 일요일·공휴일·밤늦게 여는 약국이 나와요.",
                         self.stats([("💊", "약국", ph, "", ""), ("🏥", "병원·의원", n_of(node, "hospital"), "", ""), ("🚑", "응급실", len(er), "#er", "s-er")]), name)
        body += self.finder() + ad("top") + h2("🗺️", f"{e(name)} 시·군·구") + links(sorted((k.name, k.url, n_of(k)) for k in node.kids.values()))
        if er:
            body += h2("🚑", f"{e(name)} 응급실 {len(er)}곳", "er") + ER_NOTE + rows(er, lambda p: [])
        title = f"{name} 약국·병원 찾기 · 일요일·공휴일·심야 문 여는 곳 | {NAME}"
        desc = f"{name} 약국 {ph:,}곳, 병원·의원 {n_of(node, 'hospital'):,}곳, 응급실 {len(er)}곳. 지금 영업 중인 곳과 일요일·공휴일·밤늦게 여는 약국을 시·군·구별로 찾아보세요."
        return self.page(title, desc, node.url, body, self.crumbs(node), ld=[list_ld(f"{name} 응급실", er)] if er else [])

    def area_page(self, node: Node) -> str:
        """시·군·구(와 구가 있는 시의 구) 쪽."""
        label, city = node.label, node if node.level != "gu" else node.parent
        ph = sorted(node.of("pharmacy"), key=by_place)
        ho = sorted(node.of("hospital"), key=by_place)
        er = sorted(city.of("emergency"), key=lambda p: p["name"])
        sun, hol, late = ([p for p in ph if f(p["hours"])] for f in (lambda h: "7" in h, lambda h: "8" in h, closes_late))
        dong_nodes = [d for n in ([node] if node.level != "city" else [node, *(k for k in node.kids.values() if k.level == "gu")])
                      for d in n.kids.values() if d.level == "dong"]
        # 구가 있는 시는 같은 이름의 동이 구마다 있을 수 있어 값에 구를 붙인다(site/app.js dkey 와 같은 꼴).
        dongs = [(f"{d.parent.path[-1]}|{d.path[-1]}", f"{d.path[-1]} ({d.parent.path[-1]})") if d.parent.level == "gu" else (d.path[-1], d.path[-1]) for d in dong_nodes]
        if node.level == "gu":
            dongs = [(v, name.split(" (")[0]) for v, name in dongs]
        more = "동네를 고르면 그 동네 약국을 모두 볼 수 있어요."
        e = escape
        stats = self.stats([("💊", "약국", len(ph), "", ""), ("☀️", "일요일", len(sun), "#sun", "s-sun"), ("🗓️", "공휴일", len(hol), "#hol", "s-hol"),
                            *([("🌙", "심야", len(late), "#late", "s-late")] if late else []),
                            *([("🏥", "병원·의원", len(ho), "", "")] if ho else []), *([("🚑", "응급실", len(er), "#er", "s-er")] if er else [])])
        body = self.head(f"{e(label)} 약국·병원", f"{e(label)}에서 지금 문 연 약국·병원·응급실을 찾아보세요.", stats, label)
        body += self.finder("/".join(city.path), node.path[-1] if node.level == "gu" else "", sorted(dongs, key=lambda x: x[1])) + ad("top")
        if er:
            where = e(city.label) if node.level == "gu" else e(label)
            body += h2("🚑", f"{where} 응급실 {len(er)}곳", "er") + ER_NOTE + rows(er, lambda p: [])
        for icon, key, name, got, chips in (
                ("☀️", "sun", "일요일에 여는 약국", sun, lambda p: [("일 " + span(p["hours"]["7"]), True)]),
                ("🗓️", "hol", "공휴일에 여는 약국", hol, lambda p: [("공휴일 " + span(p["hours"]["8"]), True)]),
                ("🌙", "late", "밤늦게 여는 약국(밤 10시 이후)", late, lambda p: [(f"{d} {span(v)}", True) for d, v in weekdays(p["hours"]) if is_late(v)])):
            if not got and key == "late":
                continue
            body += h2(icon, f"{e(label)} {name} {len(got):,}곳", key)
            body += rows(got, chips, CAP, more) if got else '<p class="dim">자료에 알린 곳이 없어요. 가까운 다른 지역을 보거나 119에 물어보세요.</p>'
            if key == "sun":
                body += ad("mid")
        # 주말·공휴일에 진료하는 병의원. 없으면 제목도 적지 않는다(약국과 달리 없는 지역이 많다).
        for name, d, day in (("일요일에 진료하는 병원·의원", "7", "일"), ("공휴일에 진료하는 병원·의원", "8", "공휴일")):
            got = [p for p in ho if d in p["hours"]]
            if got:
                body += h2("🏥", f"{e(label)} {name} {len(got):,}곳") + rows(
                    got, lambda p, d=d, day=day: [(f"{day} {span(p['hours'][d])}", True)], CAP_HOSPITAL, "위 목록에서 ‘병원·의원’을 누르면 지금 문 연 곳을 모두 볼 수 있어요.")
        if node.level == "city" and any(k.level == "gu" for k in node.kids.values()):
            body += h2("🗺️", f"{e(label)} 구별로 보기") + links([(k.path[-1], k.url, n_of(k)) for k in node.kids.values() if k.level == "gu"])
        if dong_nodes:
            body += h2("📍", f"{e(label)} 동네별 약국") + links(sorted(((n, d.url, n_of(d)) for d, (_, n) in zip(dong_nodes, dongs)), key=lambda x: x[0]), show=SHOW_AREAS)
        sibs = [k for k in node.parent.kids.values() if k is not node and k.level == node.level] if node.parent else []
        if sibs:
            body += h2("🧭", f"{e(node.parent.label)}의 다른 지역") + links(sorted((k.name, k.url, n_of(k)) for k in sibs), show=SHOW_AREAS)
        title = f"{label} 약국 · 일요일·공휴일·심야 문 여는 약국과 병원 | {NAME}"
        desc = (f"{label} 약국 {len(ph):,}곳 가운데 일요일에 {len(sun):,}곳, 공휴일에 {len(hol):,}곳이 문을 열어요. "
                f"지금 영업 중인 약국·병원·응급실과 밤늦게 여는 약국을 전화번호·영업시간과 함께 찾아보세요.")
        ld = [list_ld(f"{label} 일요일에 여는 약국", sun[:CAP])] if sun else []
        return self.page(title, desc, node.url, body, self.crumbs(node), ld=ld)

    def dong_page(self, node: Node) -> str:
        """동네 쪽. 그 동네 약국을 모두, 병의원은 CAP_HOSPITAL 곳까지 글로 적는다."""
        label, up, e = node.label, node.parent, escape
        city = up.parent if up.level == "gu" else up
        ph = sorted(node.of("pharmacy"), key=lambda p: p["name"])
        ho = sorted(node.of("hospital"), key=lambda p: p["name"])
        sun, hol = sum("7" in p["hours"] for p in ph), sum("8" in p["hours"] for p in ph)
        gu, dong = (up.path[-1] if up.level == "gu" else ""), node.path[-1]
        sibs = [d for d in up.kids.values() if d.level == "dong"]
        opts = [(f"{gu}|{d.path[-1]}" if gu else d.path[-1], d.path[-1]) for d in sibs]
        stats = self.stats([("💊", "약국", len(ph), "#ph", ""), ("☀️", "일요일", sun, "", "s-sun"), ("🗓️", "공휴일", hol, "", "s-hol"),
                            *([("🏥", "병원·의원", len(ho), "#ho", "")] if ho else [])])
        body = self.head(f"{e(label)} 약국·병원", f"{e(label)} 약국 {len(ph):,}곳의 요일별 영업시간과 지금 문 연 곳이에요.", stats, label)
        body += self.finder("/".join(city.path), gu, opts, f"{gu}|{dong}" if gu else dong) + ad("top")
        body += h2("💊", f"{e(label)} 약국 {len(ph):,}곳 영업시간", "ph") + rows(ph, lambda p: week_parts(p["hours"]), ids=True) + ad("mid")
        if ho:
            body += h2("🏥", f"{e(label)} 병원·의원 {len(ho):,}곳", "ho") + rows(ho, lambda p: week_parts(p["hours"]), CAP_HOSPITAL, "위 목록에서 ‘병원·의원’을 누르면 모두 볼 수 있어요.")
        others = [d for d in sibs if d is not node]
        if others:
            body += h2("📍", f"{e(up.label)}의 다른 동네") + links([(d.path[-1], d.url, n_of(d)) for d in others], show=SHOW_AREAS)
        title = f"{label} 약국 {len(ph):,}곳 영업시간 · 일요일·공휴일 문 여는 곳 | {NAME}"
        desc = (f"{label} 약국 {len(ph):,}곳" + (f"과 병원·의원 {len(ho):,}곳" if ho else "") + f"의 요일별 영업시간과 전화번호. "
                f"일요일에 {sun:,}곳, 공휴일에 {hol:,}곳이 문을 열어요. 지금 영업 중인 곳을 바로 확인하세요.")
        ld = [list_ld(f"{label} 약국", ph)] + ([list_ld(f"{label} 병원·의원", ho[:CAP_HOSPITAL])] if ho else [])
        return self.page(title, desc, node.url, body, self.crumbs(node), ld=ld)

    def home(self, tops: list[Node]) -> str:
        n = {k: sum(n_of(t, k) for t in tops) for k in CODE}
        # 바로 찾기: 누르면 갈래·때를 고르고 내 주변에서 찾는다(site/app.js 의 data-go)
        tile = lambda go, cls, icon, name, sub: (f'<li><button type="button" data-go="{go}"><span class="q {cls}">{ic(icon)}</span>'
                                                 f'<span class="qt"><b>{name}</b><small>{sub}</small></span></button></li>')
        tiles = (tile("p,now", "q-now", "pill", "문 연 약국", "지금 영업 중") + tile("p,late", "q-late", "moon", "심야 약국", "밤 10시 이후")
                 + tile("p,sun", "q-sun", "sun", "일요일 약국", "휴일 당번") + tile("p,hol", "q-hol", "calendar", "공휴일 약국", "명절·연휴")
                 + tile("h,now", "q-hos", "clinic", "문 연 병원", "의원·치과·한의원") + tile("e,now", "q-er", "siren", "응급실", "24시간"))
        faq = "".join(f'<details><summary>{escape(q)}{ic("down", "i tog")}</summary><p>{escape(a)}</p></details>' for q, a in FAQ)
        steps = "".join(f'<li><span class="sn">{i}</span><b>{t}</b><small>{s}</small></li>' for i, (t, s) in enumerate((
            ("위치 허용 또는 동네 고르기", "가입·설치 없이 바로 써요"), ("지금 문 연 곳만 골라 보기", "약국·병원·응급실, 심야·휴일까지"), ("전화하고 길찾기", "카카오맵·네이버 지도·티맵으로")), 1))
        body = f"""<section class="hero" aria-labelledby="hero-t"><div class="hero-in">
<p id="today" class="eyebrow live"></p>
<h1 id="hero-t"><span class="h1-brand">{NAME}</span> <span class="nb">지금 문 연</span> <span class="nb">약국·병원 찾기</span></h1>
<p class="hero-sub">일요일·공휴일·밤늦게도, 지금 여는 곳만 골라 보여 드려요.</p>
<div class="hero-cta"><button id="near" type="button">{ic("locate")}내 주변 문 연 곳 찾기</button>
<button class="hero-search" type="button" data-search>{ic("search")}<span>동네·약국 이름</span></button></div><p id="where" role="status"></p></div>
<img class="hero-art" src="{self.assets}/hero.svg" width="220" height="170" alt="밤에도 불이 켜진 약국과 위치 핀 그림" fetchpriority="high"></section>
<section class="sec" aria-labelledby="quick-t"><h2 id="quick-t" class="sr">바로 찾기</h2><ul class="quick">{tiles}</ul></section>
<section class="mine" id="mine" hidden aria-label="내가 저장한 곳"></section>
{self.finder(near=False)}{ad("top")}
<ul class="counts" aria-label="전국 자료 수"><li><b>{n['pharmacy']:,}</b><span>전국 약국</span></li><li><b>{n['hospital']:,}</b><span>병원·의원</span></li><li><b>{n['emergency']:,}</b><span>응급실</span></li></ul>
<section class="sec" aria-labelledby="regions"><div class="sec-h"><h2 id="regions">{ic("map")}지역으로 찾기</h2><span class="dim">시·도를 고르세요</span></div>{links([(t.label, t.url, n_of(t)) for t in tops], "areas sido")}</section>{ad("mid")}
<section class="sec how" aria-labelledby="how-t"><h2 id="how-t">{ic("check")}이렇게 써요</h2><ol class="steps">{steps}</ol></section>
<section class="sec" aria-labelledby="faq-t"><h2 id="faq-t">{ic("help")}자주 묻는 것</h2><div class="faq">{faq}</div></section>"""
        ld = [{"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in FAQ]}]
        return self.page(f"{NAME} - {TAGLINE} (일요일·공휴일·심야)",
                         "지금 영업 중인 약국과 병원, 응급실을 내 주변과 동네별로 찾아보세요. 일요일·공휴일·심야에 문 여는 약국의 영업시간과 전화번호를 함께 보여 드려요.", "/", body, ld=ld)

    def about(self) -> str:
        badge = lambda cls, name, text: f'<li><span class="badge {cls}">{name}</span>{text}</li>'
        body = f"""<h1>{NAME} 자료와 쓰는 법</h1>
<p class="lead">{NAME}은 휴일이나 밤에 약국·병원을 찾을 때 <b>지금 문 연 곳</b>을 바로 볼 수 있게 만든 사이트예요. 가입이나 앱 설치 없이 쓸 수 있어요.</p>
<div class="notes">
<section>{h2("🗂️", "어떤 자료인가요")}
<p>국립중앙의료원이 공공데이터포털에 공개하는 전국 약국 정보, 전국 병·의원 찾기, 전국 응급의료기관 정보와 한국천문연구원의 특일 정보(공휴일)를 받아 보여 드려요. 지금 화면의 자료는 {escape(self.updated)}에 받은 것이에요.</p></section>
<section>{h2("⏰", "‘지금 문 연 곳’은 어떻게 정하나요")}
<p>약국과 병원이 알린 요일별 영업시간을 지금 시각(한국 시간)과 맞춰 봐요. 오늘이 공휴일이면 요일 시간이 아니라 공휴일 영업시간으로 따져요.</p>
<ul class="legend">{badge("b-open", "영업 중", "지금 영업시간 안이에요")}{badge("b-soon", "곧 닫음", "30분 안에 닫아요")}{badge("", "닫힘", "오늘 영업이 끝났거나 쉬는 날이에요")}{badge("b-soon", "확인 필요", "공휴일 시간을 알리지 않은 곳이에요")}</ul></section>
<section>{h2("☎️", "꼭 알아 두세요")}
<p>영업시간은 기관이 알린 것이라 실제와 다를 수 있어요. 임시 휴무나 명절 연휴의 변경은 바로 반영되지 않아요. <b>가기 전에 전화로 확인</b>해 주세요. 응급 상황이면 119에 전화하세요. 119에서는 문 연 병원과 약국도 알려 줘요.</p></section>
<section>{h2("📍", "내 위치")}
<p>‘내 주변에서 찾기’를 누르면 브라우저가 위치를 물어봐요. 위치는 가까운 순서로 줄 세우는 데만 쓰고, 정확한 위치는 기기 밖으로 보내거나 저장하지 않아요. 가까운 구역의 목록을 받아 와 기기 안에서 거리를 재요.</p></section>
</div><p><a class="btn" href="/">지금 문 연 곳 찾으러 가기</a></p>"""
        return self.page(f"자료와 쓰는 법 | {NAME}", f"{NAME}이 쓰는 자료(국립중앙의료원·한국천문연구원)와 ‘지금 문 연 곳’을 정하는 방법, 알아 둘 점.", "/about/", body, [("자료와 쓰는 법", "/about/")])

    def admin(self) -> str:
        """관리자 화면. 글과 단추는 site/admin/admin.js 가 그린다(손님 쪽 코드와 따로). 검색엔진에는 나오지 않는다."""
        body = f'''<h1>{em("🔧")}관리자</h1><div id="admin"><p class="dim">불러오는 중…</p></div>
<noscript><p>자바스크립트를 켜 주세요.</p></noscript><script type="module" src="{self.admin_assets}/admin.js"></script>'''
        return self.page(f"관리자 | {NAME}", "관리자 화면", "/admin/", body, noindex=True, admin=True)

    def lost(self) -> str:
        body = f"""<div class="lost"><img src="{self.assets}/empty.svg" width="160" height="120" alt=""><h1>쪽을 찾지 못했어요</h1>
<p class="dim">주소가 바뀌었거나 없는 쪽이에요.</p><p><a class="btn" href="/">첫 화면에서 다시 찾기</a></p></div>"""
        return self.page(f"쪽을 찾지 못했어요 | {NAME}", "주소를 다시 확인해 주세요.", "/404.html", body, noindex=True)


# ── 만들기 ────────────────────────────────────────────────────────────────

def build(places: list[dict], holidays: list[dict], out: Path, settings: dict | None = None, db: tuple[str, str] | None = None) -> dict:
    """settings: yakguk_settings 의 key → value(seo, ads_txt 를 쓴다). db: 관리자 화면·광고가 읽을 (주소, 공개 키)."""
    settings = settings or {}
    if out.exists():
        if not (out / ".yakguk").exists() and any(out.iterdir()):
            raise SystemExit(f"{out} 은 이 스크립트가 만든 폴더가 아니라 지우지 않았다")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / ".yakguk").touch()

    def put(path: str, text: str) -> None:
        f = out / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8", newline="\n")

    js = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    src = HERE / "site"
    code = ("app.js", "open.js", "map.js", "style.css", "hero.svg", "empty.svg", "area.svg", "icons.svg")  # 손님 쪽
    assets = "/a/" + hashlib.sha256(b"".join((src / f).read_bytes() for f in code)).hexdigest()[:12]
    for f in code:
        (out / assets[1:]).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / f, out / assets[1:] / f)
    # 관리자 쪽(site/admin/): /admin/a/<해시>/ 에만 둔다. 손님 쪽 /a/ 에는 없고, robots 가 /admin/ 을 막는다.
    admin_code = ("admin.js", "admin.css")
    admin_assets = "/admin/a/" + hashlib.sha256(b"".join((src / "admin" / f).read_bytes() for f in admin_code)).hexdigest()[:12]
    for f in admin_code:
        (out / admin_assets[1:]).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / "admin" / f, out / admin_assets[1:] / f)
    for f in (src / "static").iterdir():
        shutil.copyfile(f, out / f.name)
    global ICONS
    ICONS = f"{assets}/icons.svg"
    at = dt.datetime.fromisoformat(max(p["fetched_at"] for p in places)).astimezone(KST)
    seo = settings.get("seo") if isinstance(settings.get("seo"), dict) else {}
    site = Site(assets, f"{at.year}년 {at.month}월 {at.day}일", seo, db, admin_assets)

    tops, lost = tree(places)
    urls = ["/", "/about/"]
    find_areas: list = []
    find_places: list = []
    for top in tops:
        for node in top.walk():
            # 세종은 시·군·구가 없어 시·도 쪽이 곧 지역 쪽이다.
            is_area = node.level in ("city", "gu") or (node.level == "sido" and not any(k.level == "city" for k in node.kids.values()))
            html = site.dong_page(node) if node.level == "dong" else site.area_page(node) if is_area else site.sido_page(node)
            put("/".join(node.path) + "/index.html", html)
            urls.append(node.url)
            # 찾기 칸(site/app.js)이 쓰는 목록: 지역 이름, 그리고 동네 쪽에 적힌 약국 이름
            find_areas.append([node.label, node.url, n_of(node)])
            if node.level == "dong":
                find_places.extend([p["name"], len(find_areas) - 1, pid(p)[1:]] for p in node.rows if p["kind"] == "pharmacy")  # [이름, find-areas 의 차례, 자리 이름]
            if is_area and node.level != "gu":
                got = sorted(node.rows, key=lambda p: p["name"])
                for file, kinds in (("p", ("pharmacy", "emergency")), ("h", ("hospital",))):
                    put(f"data/area/{'/'.join(node.path)}-{file}.json", js([row(p) for p in got if p["kind"] in kinds]))

    placed = [p for top in tops for p in top.rows]
    for file, kind in (("p", "pharmacy"), ("h", "hospital")):
        tiles = defaultdict(list)
        for p in placed:
            if p["kind"] == kind and p["lat"] is not None:
                tiles[f"{math.floor(p['lat'] / TILE)}_{math.floor(p['lng'] / TILE)}"].append(row(p))
        for k, got in tiles.items():
            put(f"data/{file}/{k}.json", js(got))
        put(f"data/tiles-{file}.json", js(sorted(tiles)))
    put("data/e.json", js([row(p) for p in placed if p["kind"] == "emergency" and p["lat"] is not None]))
    put("data/holidays.json", js({h["day"]: h["name"] for h in holidays}))
    put("data/find-areas.json", js(find_areas))
    put("data/find-places.json", js(sorted(find_places)))

    put("index.html", site.home(tops))
    put("about/index.html", site.about())
    put("404.html", site.lost())
    put("admin/index.html", site.admin())
    if isinstance(settings.get("ads_txt"), str) and settings["ads_txt"].strip():
        put("ads.txt", settings["ads_txt"].strip() + "\n")
    put("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(
        f"<url><loc>{SITE}{u}</loc><lastmod>{at.date()}</lastmod></url>\n" for u in urls) + "</urlset>\n")
    put("robots.txt", f"User-agent: *\nAllow: /\nDisallow: /admin/\n\nSitemap: {SITE}/sitemap.xml\n")
    files = [f for f in out.rglob("*") if f.is_file()]
    levels = Counter(n.level for top in tops for n in top.walk())
    return {"pages": len(urls), **levels, "files": len(files), "mb": round(sum(f.stat().st_size for f in files) / 1e6, 1), "no_area": lost}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--allow-partial", action="store_true", help="약국·병의원이 덜 있어도 만든다(시험용)")
    a = ap.parse_args()
    url, key = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_ANON_KEY"]
    places = read_all(url, key, "yakguk_places", "id", "id,kind,name,addr,tel,sido,sigungu,dong,lat,lng,hours,fetched_at")
    holidays = read_all(url, key, "kr_holidays", "day", "day,name")
    n = {k: sum(p["kind"] == k for p in places) for k in CODE}
    # 관리자 설정. 표가 아직 없거나 못 읽어도 사이트는 만든다(광고·확인 토큰만 빠진다).
    try:
        settings = {r["key"]: r["value"] for r in read_all(url, key, "yakguk_settings", "key", "key,value")}
    except Exception as ex:  # noqa: BLE001
        print(f"관리자 설정을 읽지 못했다(빼고 만든다): {ex}")
        settings = {}
    print(f"읽음: {n}, 공휴일 {len(holidays)}일, 설정 {sorted(settings)}")
    # 자료가 비었거나 덜 들어왔을 때 그것으로 사이트를 덮어쓰지 않는다.
    if not a.allow_partial and (n["pharmacy"] < 20000 or n["hospital"] < 60000 or n["emergency"] < 300 or not holidays):
        sys.exit("자료가 모자라 만들지 않았다")
    print("만듦:", build(places, holidays, Path(a.out), settings, (url, key)))


if __name__ == "__main__":
    main()
