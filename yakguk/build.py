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
  /a/<해시>/                    app.js·open.js·style.css. 내용이 바뀌면 주소가 바뀌어 오래 캐시해도 된다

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


# ── 자료 ──────────────────────────────────────────────────────────────────

def read_all(url: str, key: str, table: str, order: str, cols: str) -> list[dict]:
    """1000줄씩 끝까지. 앞 묶음의 마지막 값 뒤부터 읽어 뒤쪽도 느려지지 않는다."""
    import requests
    out: list[dict] = []
    while True:
        q = {"select": cols, "order": order, "limit": "1000"}
        if out:
            q[order] = f"gt.{out[-1][order]}"
        for attempt in range(4):
            try:
                # 머리글 둘 다: 옛 꼴(JWT) 키와 새 꼴(sb_publishable_…) 키가 모두 이렇게 읽힌다(supabase-js 가 보내는 것과 같다).
                r = requests.get(f"{url}/rest/v1/{table}", params=q, headers={"apikey": key, "Authorization": f"Bearer {key}"}, timeout=60)
                r.raise_for_status()
                break
            except requests.RequestException:
                if attempt == 3:
                    raise
                time.sleep(2 * (attempt + 1))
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
        p = {**p, "gu": gu, "dong": dong, "hours": p.get("hours") or {}}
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


def week_text(h: dict) -> str:
    """'평일 09:00–19:00 · 토 09:00–14:00 · 일 쉼 · 공휴일 정보 없음'. 평일이 날마다 다르면 같은 시간끼리 묶는다."""
    if not h:
        return "영업시간 정보 없음"
    wk = [h.get(str(d)) for d in range(1, 6)]
    if all(v == wk[0] for v in wk):
        out = ["평일 " + (span(wk[0]) if wk[0] else "쉼")]
    else:
        same: dict = {}
        for d, v in zip("월화수목금", wk):
            same.setdefault(tuple(v) if v else None, []).append(d)
        out = [", ".join(f"{'·'.join(ds)} {span(list(v)) if v else '쉼'}" for v, ds in same.items())]
    out += [f"{name} {span(h[d]) if h.get(d) else none}" for name, d, none in (("토", "6", "쉼"), ("일", "7", "쉼"), ("공휴일", "8", "정보 없음"))]
    return " · ".join(out)


def closes_late(h: dict) -> bool:
    """평일 가운데 하루라도 밤 10시 넘어까지 여는가(자정을 넘겨 닫는 곳 포함)."""
    return any(h.get(str(d)) and (int(h[str(d)][1]) >= LATE or int(h[str(d)][1]) <= int(h[str(d)][0])) for d in range(1, 6))


def tel(p: dict) -> str:
    t = p.get("tel")
    return f' · <a href="tel:{escape(re.sub(r"[^0-9+]", "", t))}">{escape(t)}</a>' if t else ""


def by_place(p: dict) -> tuple:
    return (p["dong"] or "힣", p["name"])


def plain(places: list[dict], text, cap: int | None = None, more: str = "") -> str:
    """검색에 읽히라고 글로 적는 목록. text(p) 는 이름 옆에 적을 말."""
    cut = places if cap is None else places[:cap]
    li = "".join(
        f"<li><b>{escape(p['name'])}</b>{' <span>' + escape(t) + '</span>' if (t := text(p)) else ''}"
        f"<p>{escape(p['addr'] or '')}{tel(p)}</p></li>" for p in cut)
    rest = f'<p class="dim">이 밖에 {len(places) - len(cut):,}곳이 더 있어요. {more}</p>' if len(places) > len(cut) else ""
    return f'<ul class="plain">{li}</ul>{rest}'


def links(items: list[tuple[str, str, int | None]]) -> str:
    return '<ul class="areas">' + "".join(
        f'<li><a href="{url}">{escape(name)}{"" if n is None else f"<span>약국 {n:,}</span>"}</a></li>' for name, url, n in items) + "</ul>"


def n_of(node: Node, kind: str = "pharmacy") -> int:
    return sum(p["kind"] == kind for p in node.rows)


# ── 쪽 ────────────────────────────────────────────────────────────────────

class Site:
    def __init__(self, assets: str, updated: str):
        self.assets, self.updated = assets, updated

    def page(self, title: str, desc: str, url: str, body: str, crumbs: list[tuple[str, str]] = (), noindex: bool = False) -> str:
        e, full = escape, SITE + url
        nav = "".join(f' › <a href="{u}">{e(n)}</a>' for n, u in crumbs)
        nav = f'<nav aria-label="현재 위치">{nav}</nav>' if nav else ""
        ld = []
        if url == "/":
            ld.append({"@context": "https://schema.org", "@type": "WebSite", "name": NAME, "alternateName": [f"{NAME} - {TAGLINE}", "문 연 약국"], "url": SITE + "/", "inLanguage": "ko"})
        if crumbs:
            ld.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": i, "name": n, "item": SITE + u} for i, (n, u) in enumerate([(NAME, "/"), *crumbs], 1)]})
        # 이름에 "</script>" 가 들어 있어도 스크립트가 끊기지 않게 "<" 를 바꿔 적는다.
        script = "".join('<script type="application/ld+json">' + json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c") + "</script>" for x in ld)
        robots = '<meta name="robots" content="noindex">' if noindex else f'<link rel="canonical" href="{full}">'
        return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}">{robots}
<meta property="og:site_name" content="{NAME}"><meta property="og:type" content="website"><meta property="og:locale" content="ko_KR">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{full}">
<meta property="og:image" content="{SITE}/og.png"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630"><meta name="twitter:card" content="summary_large_image">
<meta name="color-scheme" content="light dark"><meta name="theme-color" content="#0b6b4f">
<link rel="icon" href="/favicon.ico" sizes="32x32"><link rel="icon" href="/icon.svg" type="image/svg+xml"><link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="stylesheet" href="{self.assets}/style.css"><script type="module" src="{self.assets}/app.js"></script>{script}</head>
<body><header><a class="brand" href="/">{NAME}</a>{nav}</header>
<main>{body}</main>
<footer><p><b>가기 전에 꼭 전화해 보세요.</b> 실제 영업시간은 자료와 다를 수 있어요. 공휴일과 명절에는 바뀌는 곳이 많아요.</p>
<p>자료: 국립중앙의료원·한국천문연구원(공공데이터포털), {e(self.updated)} 기준. <a href="/about/">자료와 쓰는 법</a></p></footer></body></html>
"""

    def finder(self, area: str = "", gu: str = "", dongs: list[tuple[str, str]] = (), picked: str = "") -> str:
        """지금 문 연 곳 목록(site/app.js 가 그린다). dongs 는 (값, 보이는 이름)."""
        dong = ""
        if dongs:
            dong = '<select id="dong" aria-label="동네 고르기" autocomplete="off"><option value="">동네 전체</option>' + "".join(
                f'<option value="{escape(v)}"{" selected" if v == picked else ""}>{escape(name)}</option>' for v, name in dongs) + "</select>"
        return f"""<p id="today"></p>
<a class="sos" href="tel:119"><b>응급 상황이면 119</b> · 문 연 병원·약국도 물어볼 수 있어요</a>
<section id="finder" data-area="{escape(area)}" data-gu="{escape(gu)}" hidden><h2 class="sr">지금 문 연 곳 찾기</h2>
<button id="near" type="button">내 주변 찾기</button><p id="where" role="status"></p>
<div class="tabs"><button type="button" data-kind="p" aria-pressed="true">약국</button><button type="button" data-kind="h" aria-pressed="false">병원·의원</button><button type="button" data-kind="e" aria-pressed="false">응급실</button></div>
<div class="opts"><label id="open-wrap"><input type="checkbox" id="open-only" checked autocomplete="off">지금 문 연 곳만</label>{dong}
<span id="subs" hidden><select id="sub" aria-label="병원 종류" autocomplete="off"><option value="">모든 병원</option><option>병원·의원</option><option>치과</option><option>한의원</option><option>요양병원</option></select></span></div>
<p id="count" role="status"></p><ul id="list"></ul><button id="more" type="button" hidden>더 보기</button></section>
<noscript><p>지금 문 연 곳만 골라 보려면 자바스크립트를 켜 주세요. 아래 목록은 그대로 볼 수 있어요.</p></noscript>"""

    @staticmethod
    def crumbs(node: Node) -> list[tuple[str, str]]:
        out, n = [], node
        while n:
            out.append((n.name, n.url))
            n = n.parent
        return out[::-1]

    def sido_page(self, node: Node) -> str:
        """시·군·구를 고르는 쪽. 세종은 시·군·구가 없어 area_page 로 만든다."""
        name, ph, er = node.label, n_of(node), sorted(node.of("emergency"), key=lambda p: (p["addr"] or "", p["name"]))
        body = f"<h1>{escape(name)} 약국·병원 찾기</h1><p class=\"lead\">{escape(name)}에서 지금 문 연 약국·병원·응급실을 찾아보세요. 일요일·공휴일·밤늦게 여는 약국은 시·군·구를 고르면 나와요.</p>"
        body += self.finder() + f"<h2>{escape(name)} 시·군·구</h2>" + links(sorted((k.name, k.url, n_of(k)) for k in node.kids.values()))
        if er:
            body += f"<h2>{escape(name)} 응급실 {len(er)}곳</h2><p class=\"dim\">응급실은 24시간 열지만, 가기 전에 전화로 진료가 되는지 확인하세요.</p>" + plain(er, lambda p: "")
        title = f"{name} 약국·병원 찾기 · 일요일·공휴일·심야 문 여는 곳 | {NAME}"
        desc = f"{name} 약국 {ph:,}곳, 병원·의원 {n_of(node, 'hospital'):,}곳, 응급실 {len(er)}곳. 지금 영업 중인 곳과 일요일·공휴일·밤늦게 여는 약국을 시·군·구별로 찾아보세요."
        return self.page(title, desc, node.url, body, self.crumbs(node))

    def area_page(self, node: Node) -> str:
        """시·군·구(와 구가 있는 시의 구) 쪽."""
        label, city = node.label, node if node.level != "gu" else node.parent
        ph = sorted(node.of("pharmacy"), key=by_place)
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
        body = f"<h1>{e(label)} 약국·병원</h1><p class=\"lead\">{e(label)}에서 지금 문 연 약국·병원·응급실이에요. 약국 {len(ph):,}곳 가운데 일요일에 {len(sun):,}곳, 공휴일에 {len(hol):,}곳이 문을 열어요.</p>"
        body += self.finder("/".join(city.path), node.path[-1] if node.level == "gu" else "", sorted(dongs, key=lambda x: x[1]))
        if er:
            where = e(city.label) if node.level == "gu" else e(label)
            body += f"<h2>{where} 응급실 {len(er)}곳</h2><p class=\"dim\">응급실은 24시간 열지만, 가기 전에 전화로 진료가 되는지 확인하세요.</p>" + plain(er, lambda p: "")
        for name, got, text in (("일요일에 여는 약국", sun, lambda p: "일 " + span(p["hours"]["7"])),
                                ("공휴일에 여는 약국", hol, lambda p: "공휴일 " + span(p["hours"]["8"])),
                                ("밤늦게 여는 약국(밤 10시 이후)", late, lambda p: week_text(p["hours"]).split(" · ")[0])):
            if not got and name.startswith("밤늦게"):
                continue
            body += f"<h2>{e(label)} {name} {len(got):,}곳</h2>"
            body += plain(got, text, CAP, more) if got else "<p class=\"dim\">자료에 알린 곳이 없어요. 가까운 다른 지역을 보거나 119에 물어보세요.</p>"
        # 주말·공휴일에 진료하는 병의원. 없으면 제목도 적지 않는다(약국과 달리 없는 지역이 많다).
        ho = sorted(node.of("hospital"), key=by_place)
        for name, d in (("일요일에 진료하는 병원·의원", "7"), ("공휴일에 진료하는 병원·의원", "8")):
            got = [p for p in ho if d in p["hours"]]
            if got:
                body += f"<h2>{e(label)} {name} {len(got):,}곳</h2>" + plain(
                    got, lambda p: span(p["hours"][d]), CAP_HOSPITAL, "위 목록에서 ‘병원·의원’을 누르면 지금 문 연 곳을 모두 볼 수 있어요.")
        if node.level == "city" and any(k.level == "gu" for k in node.kids.values()):
            body += f"<h2>{e(label)} 구별로 보기</h2>" + links([(k.path[-1], k.url, n_of(k)) for k in node.kids.values() if k.level == "gu"])
        if dong_nodes:
            body += f"<h2>{e(label)} 동네별 약국</h2>" + links(sorted(((n, d.url, n_of(d)) for d, (_, n) in zip(dong_nodes, dongs)), key=lambda x: x[0]))
        sibs = [k for k in node.parent.kids.values() if k is not node and k.level == node.level] if node.parent else []
        if sibs:
            body += f"<h2>{e(node.parent.label)}의 다른 지역</h2>" + links(sorted((k.name, k.url, n_of(k)) for k in sibs))
        title = f"{label} 약국 · 일요일·공휴일·심야 문 여는 약국과 병원 | {NAME}"
        desc = (f"{label} 약국 {len(ph):,}곳 가운데 일요일에 {len(sun):,}곳, 공휴일에 {len(hol):,}곳이 문을 열어요. "
                f"지금 영업 중인 약국·병원·응급실과 밤늦게 여는 약국을 전화번호·영업시간과 함께 찾아보세요.")
        return self.page(title, desc, node.url, body, self.crumbs(node))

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
        body = f"<h1>{e(label)} 약국·병원</h1><p class=\"lead\">{e(label)} 약국 {len(ph):,}곳의 영업시간이에요. 일요일에 {sun:,}곳, 공휴일에 {hol:,}곳이 문을 열어요.</p>"
        body += self.finder("/".join(city.path), gu, opts, f"{gu}|{dong}" if gu else dong)
        body += f"<h2>{e(label)} 약국 {len(ph):,}곳 영업시간</h2>" + self.detail(ph)
        if ho:
            body += f"<h2>{e(label)} 병원·의원 {len(ho):,}곳</h2>" + self.detail(ho[:CAP_HOSPITAL])
            if len(ho) > CAP_HOSPITAL:
                body += f'<p class="dim">이 밖에 {len(ho) - CAP_HOSPITAL:,}곳이 더 있어요. 위 목록에서 ‘병원·의원’을 누르면 모두 볼 수 있어요.</p>'
        others = [d for d in sibs if d is not node]
        if others:
            body += f"<h2>{e(up.label)}의 다른 동네</h2>" + links([(d.path[-1], d.url, n_of(d)) for d in others])
        title = f"{label} 약국 {len(ph):,}곳 영업시간 · 일요일·공휴일 문 여는 곳 | {NAME}"
        desc = (f"{label} 약국 {len(ph):,}곳" + (f"과 병원·의원 {len(ho):,}곳" if ho else "") + f"의 요일별 영업시간과 전화번호. "
                f"일요일에 {sun:,}곳, 공휴일에 {hol:,}곳이 문을 열어요. 지금 영업 중인 곳을 바로 확인하세요.")
        return self.page(title, desc, node.url, body, self.crumbs(node))

    @staticmethod
    def detail(places: list[dict]) -> str:
        """이름 · 주소 · 전화 · 요일별 영업시간."""
        return '<ul class="plain">' + "".join(
            f"<li><b>{escape(p['name'])}</b><p>{escape(p['addr'] or '')}{tel(p)}</p><p>{escape(week_text(p['hours']))}</p></li>" for p in places) + "</ul>"

    def home(self, tops: list[Node]) -> str:
        n = {k: sum(n_of(t, k) for t in tops) for k in CODE}
        body = f"""<h1>{NAME} <small>{TAGLINE}</small></h1>
<p class="lead">일요일·공휴일·밤늦게도 문 연 약국과 병원, 응급실을 바로 찾아보세요. 전국 약국 {n['pharmacy']:,}곳, 병원·의원 {n['hospital']:,}곳의 영업시간을 지금 시각에 맞춰 보여 드려요.</p>
{self.finder()}
<h2>지역으로 찾기</h2>{links([(t.label, t.url, n_of(t)) for t in tops])}
<section class="text"><h2>이렇게 쓰세요</h2>
<p><b>지금 문 연 약국 찾기</b> — ‘내 주변 찾기’를 누르면 가까운 순서로, 지역을 고르면 그 동네에서 지금 영업 중인 약국만 보여요. 곧 닫는 곳은 따로 표시해요.</p>
<p><b>일요일·공휴일 약국(휴일 당번약국)</b> — 지역 쪽마다 일요일과 공휴일에 여는 약국을 영업시간과 함께 적어 두었어요. 설·추석 같은 연휴에는 그날이 공휴일인지까지 따져 보여 드려요.</p>
<p><b>심야약국</b> — 밤 10시 넘어까지 여는 약국을 지역별로 모았어요.</p>
<p><b>병원·응급실</b> — 주말과 밤에 진료하는 병원·의원·치과·한의원, 그리고 응급실 전화번호를 찾을 수 있어요. 응급 상황이면 먼저 119에 전화하세요.</p></section>"""
        return self.page(f"{NAME} - {TAGLINE} (일요일·공휴일·심야)",
                         "지금 영업 중인 약국과 병원, 응급실을 내 주변과 동네별로 찾아보세요. 일요일·공휴일·심야에 문 여는 약국의 영업시간과 전화번호를 함께 보여 드려요.", "/", body)

    def about(self) -> str:
        body = f"""<h1>{NAME} 자료와 쓰는 법</h1><section class="text">
<p>{NAME}은 휴일이나 밤에 약국·병원을 찾을 때 <b>지금 문 연 곳</b>을 바로 볼 수 있게 만든 사이트예요. 가입이나 앱 설치 없이 쓸 수 있어요.</p>
<h2>어떤 자료인가요</h2>
<p>국립중앙의료원이 공공데이터포털에 공개하는 전국 약국 정보, 전국 병·의원 찾기, 전국 응급의료기관 정보와 한국천문연구원의 특일 정보(공휴일)를 받아 보여 드려요. 지금 화면의 자료는 {escape(self.updated)}에 받은 것이에요.</p>
<h2>‘지금 문 연 곳’은 어떻게 정하나요</h2>
<p>약국과 병원이 알린 요일별 영업시간을 지금 시각(한국 시간)과 맞춰 봐요. 오늘이 공휴일이면 요일 시간이 아니라 공휴일 영업시간으로 따져요. 공휴일 시간을 알리지 않은 곳은 ‘확인 필요’로 표시해요. 30분 안에 닫는 곳은 ‘곧 닫음’으로 보여요.</p>
<h2>꼭 알아 두세요</h2>
<p>영업시간은 기관이 알린 것이라 실제와 다를 수 있어요. 임시 휴무나 명절 연휴의 변경은 바로 반영되지 않아요. <b>가기 전에 전화로 확인</b>해 주세요. 응급 상황이면 119에 전화하세요. 119에서는 문 연 병원과 약국도 알려 줘요.</p>
<h2>내 위치</h2>
<p>‘내 주변 찾기’를 누르면 브라우저가 위치를 물어봐요. 위치는 가까운 순서로 줄 세우는 데만 쓰고, 정확한 위치는 기기 밖으로 보내거나 저장하지 않아요. 가까운 구역의 목록을 받아 와 기기 안에서 거리를 재요.</p></section>"""
        return self.page(f"자료와 쓰는 법 | {NAME}", f"{NAME}이 쓰는 자료(국립중앙의료원·한국천문연구원)와 ‘지금 문 연 곳’을 정하는 방법, 알아 둘 점.", "/about/", body, [("자료와 쓰는 법", "/about/")])


# ── 만들기 ────────────────────────────────────────────────────────────────

def build(places: list[dict], holidays: list[dict], out: Path) -> dict:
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
    code = ("app.js", "open.js", "style.css")
    assets = "/a/" + hashlib.sha256(b"".join((src / f).read_bytes() for f in code)).hexdigest()[:12]
    for f in code:
        (out / assets[1:]).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src / f, out / assets[1:] / f)
    for f in (src / "static").iterdir():
        shutil.copyfile(f, out / f.name)
    at = dt.datetime.fromisoformat(max(p["fetched_at"] for p in places)).astimezone(KST)
    site = Site(assets, f"{at.year}년 {at.month}월 {at.day}일")

    tops, lost = tree(places)
    urls = ["/", "/about/"]
    for top in tops:
        for node in top.walk():
            # 세종은 시·군·구가 없어 시·도 쪽이 곧 지역 쪽이다.
            is_area = node.level in ("city", "gu") or (node.level == "sido" and not any(k.level == "city" for k in node.kids.values()))
            html = site.dong_page(node) if node.level == "dong" else site.area_page(node) if is_area else site.sido_page(node)
            put("/".join(node.path) + "/index.html", html)
            urls.append(node.url)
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

    put("index.html", site.home(tops))
    put("about/index.html", site.about())
    put("404.html", site.page(f"쪽을 찾지 못했어요 | {NAME}", "주소를 다시 확인해 주세요.", "/404.html",
                              '<h1>쪽을 찾지 못했어요</h1><p>주소가 바뀌었거나 없는 쪽이에요. <a href="/">첫 화면에서 다시 찾기</a></p>', noindex=True))
    put("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "".join(
        f"<url><loc>{SITE}{u}</loc><lastmod>{at.date()}</lastmod></url>\n" for u in urls) + "</urlset>\n")
    put("robots.txt", f"User-agent: *\nAllow: /\n\nSitemap: {SITE}/sitemap.xml\n")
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
    print(f"읽음: {n}, 공휴일 {len(holidays)}일")
    # 자료가 비었거나 덜 들어왔을 때 그것으로 사이트를 덮어쓰지 않는다.
    if not a.allow_partial and (n["pharmacy"] < 20000 or n["hospital"] < 60000 or n["emergency"] < 300 or not holidays):
        sys.exit("자료가 모자라 만들지 않았다")
    print("만듦:", build(places, holidays, Path(a.out)))


if __name__ == "__main__":
    main()
