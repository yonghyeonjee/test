"""
pages.py — 회사별 인원·입퇴사·추정 급여와 채용 동향을 HTML 쪽으로 찍는다. 파일도 DB 도 모른다(build.py 가 부른다).

쪽
  /                       첫 화면: 회사 찾기, 전체 숫자, 규모별 급여, 업종·지역 들머리
  /c/<번호>/              회사: 직원 수, 입사·퇴사, 추정 월급, 같은 업종 안의 위치, 열두 달 추이
                          (가입자 300명 이상(INDEX_MIN_SUBS)은 미리 만든 쪽. 나머지는 /c/view.html 이 같은 주소에서 그때 그린다 — 검색에는 내놓지 않는다)
  /업종/  /업종/<이름>/    업종: 평균·중앙값·최빈 구간·사분위, 시도별 중앙값, 직원이 많은 회사
  /지역/  /지역/<시도>/  /지역/<시도>/<시군구>/
  /채용-동향/             공공 채용 공고 수: 해·달·날, 기관 유형·지역·분야별
  /계산-방법/             숫자를 어떻게 셈했는지

검색에 잡혀야 하는 글과 숫자는 모두 여기서 HTML 로 적는다. 손님이 찾기 칸에 적은 이름을 찾는 일과
미리 만들지 않은 회사를 그리는 일만 site/app.js 가 한다.

화면은 결론 숫자 → 그림 → 표 차례다. 급여는 늘 "추정·세전·국민연금 가입 기준"이라고 밝힌다.
가입자가 nps.MIN_SUBS_FOR_PAY 명 미만이면 급여를 감추고, 소득 상한에 걸린 곳은 "이상"이라고 쓴다.
그림의 색은 style.css 의 --series-N. 글자는 계열색을 입지 않는다. 값은 "표로 보기"에도 있다.
"""
from __future__ import annotations

import datetime as dt
import json
import statistics
from html import escape as e
from typing import Iterator
from urllib.parse import quote

from nps import MIN_GROUP, MIN_SUBS_FOR_PAY, MODE_BIN, SIZE_BANDS

SITE = "https://job.knowhow-it.com"
NAME = "연봉셈"
TAGLINE = "회사별 직원 수·입퇴사·추정 연봉"
# 가입자가 이만큼 되는 회사만 미리 만들고 검색에 내놓는다. 2026-11 자료로 1,000명 이상 768곳, 300명 이상 3,387곳, 100명 이상 12,882곳.
# 300 에서 시작한다: 한꺼번에 많이 내면 구글이 거의 색인하지 않았다(내집셈은 사이트맵 16,100쪽에 색인 27쪽, 문연약국은 3,000쪽에 1,040쪽).
# 서치콘솔에서 색인이 따라오는 것을 보고 100 으로 넓힌다. 그 아래 회사는 같은 주소에서 화면이 그려 주고 noindex 다.
INDEX_MIN_SUBS = 300
TOP = 30               # 묶음 쪽에 적는 회사 수
SISTERS = (
    ("https://jiwon.knowhow-it.com", "🎁", "나라지원", "정부지원금·공공 채용 찾기"),
    ("https://jip.knowhow-it.com", "🏠", "내집셈", "매매·전세·월세 비교"),
    ("https://yakguk.knowhow-it.com", "💊", "문연약국", "지금 문 연 약국·병원"),
)
MENU = (("", "🔎", "회사 찾기"), ("업종", "🏭", "업종별"), ("지역", "📍", "지역별"), ("채용-동향", "📈", "채용 동향"), ("계산-방법", "🧮", "계산 방법"))
SIZE_NAME = {"3-4": "4명 이하", "5-9": "5~9명", "10-29": "10~29명", "30-99": "30~99명", "100-299": "100~299명",
             "300-999": "300~999명", "1000+": "1,000명 이상"}
DIM_NAME = {"hire": "기관 유형", "region": "지역", "sector": "분야", "recruit": "채용 구분", "notice_type": "공고 종류"}
SOURCE_NAME = {"gojobs": "나라일터", "alio": "잡알리오", "worldjob": "월드잡플러스"}
FONT = "https://cdn.jsdelivr.net/gh/wanteddev/wanted-sans@v1.0.3/packages/wanted-sans/fonts/webfonts/variable/split/WantedSansVariable.min.css"
LOGO = ('<svg viewBox="0 0 32 32" width="28" height="28" aria-hidden="true"><rect width="32" height="32" rx="8" fill="#257de0"/>'
        '<path d="M8 23V14h4v9zm6 0V9h4v14zm6 0v-6h4v6z" fill="#fff"/></svg>')
ROBOTS = f"User-agent: *\nAllow: /\nDisallow: /c/view.html\nSitemap: {SITE}/sitemap.xml\n"


# ── 글자 ──────────────────────────────────────────────────────────────────

def b36(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n, 36)
        s = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + s
    return s or "0"


def href(path: str) -> str:
    return "/" + quote(path.strip("/")) + ("/" if path.strip("/") else "")


def c_path(wkey: int) -> str:
    return f"c/{b36(int(wkey))}"


def num(v) -> str:
    return f"{int(v):,}"


def man(v: float | None) -> str:
    """원 → '324만 원'. 없으면 '-'."""
    return "-" if v is None else f"{round(v / 10000):,}만 원"


def ym_text(ym: int) -> str:
    return f"{ym // 100}년 {ym % 100}월"


def ym_short(ym: int) -> str:
    return f"{ym // 100 % 100}.{ym % 100:02d}"


def js(v) -> str:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def pay_text(pay: int | None, capped: bool, subs: int) -> str:
    """화면에 내는 급여 한마디. 감출 때는 ''."""
    if pay is None or subs < MIN_SUBS_FOR_PAY:
        return ""
    return f"월 {round(pay / 10000):,}만 원" + (" 이상" if capped else "")


def slug(name: str) -> str:
    """주소에 쓰는 이름. 빗금과 공백만 바꾼다."""
    return "-".join(name.replace("/", "·").split())


def ind_path(name: str) -> str:
    return f"업종/{slug(name)}"


def sido_path(name: str) -> str:
    return f"지역/{slug(name)}"


def sgg_path(sido_name: str, full: str) -> str:
    rest = full[len(sido_name):].strip() or full
    return f"지역/{slug(sido_name)}/{slug(rest)}"


# ── 조각 ──────────────────────────────────────────────────────────────────

def emo(ch: str) -> str:
    return f'<span class="emo" aria-hidden="true">{ch}</span>'


def card(inner: str, cls: str = "") -> str:
    return f'<section class="card{" " + cls if cls else ""}">{inner}</section>'


def h2(icon: str, text: str) -> str:
    return f"<h2>{emo(icon)}{e(text)}</h2>"


def tiles(items: list[tuple[str, str, str]]) -> str:
    """(이름, 값, 덧말). 큰 숫자 카드."""
    return '<div class="tiles">' + "".join(
        f'<div class="tile"><span class="k">{e(k)}</span><b class="v">{v}</b>{f"<span class=s>{s}</span>" if s else ""}</div>'
        for k, v, s in items) + "</div>"


def chips(items: list[tuple[str, str]]) -> str:
    return '<p class="chips">' + "".join(f'<a href="{href(p)}">{e(n)}</a>' if p else f"<span>{e(n)}</span>" for n, p in items) + "</p>"


def note(text: str) -> str:
    return f'<p class="note">{text}</p>'


ESTIMATE_NOTE = ("급여는 국민연금 보험료로 거꾸로 셈한 <b>추정값</b>이에요. 세전이고, 국민연금에 가입한 직원만 들어가요. "
                 "국민연금은 소득 상한까지만 보험료를 매겨서 급여가 높은 회사는 실제보다 낮게 나와요.")


def table(head: list[str], rows: list[list[str]], cls: str = "") -> str:
    th = "".join(f"<th>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def as_table(head: list[str], rows: list[list[str]]) -> str:
    return f'<details class="tv"><summary>표로 보기</summary>{table(head, rows)}</details>'


def company_rows(items: list[dict], with_ind: bool = True) -> str:
    rows = []
    for i, c in enumerate(items, 1):
        pay = pay_text(c.get("pay"), c.get("pay_capped", False), c["subs"])
        rows.append([str(i), f'<a href="{href(c_path(c["wkey"]))}">{e(c["name"])}</a>',
                     e(c.get("ind_name") or "-") if with_ind else e(c.get("area") or "-"), f'{num(c["subs"])}명', pay[2:] or "-"])
    return table(["", "회사", "업종" if with_ind else "지역", "직원 수", "추정 월급"], rows, "rank")


# ── 그림 ──────────────────────────────────────────────────────────────────
# 너비 640 으로 그려 화면에 맞춰 줄어든다. 선 2px, 끝점 지름 8px 에 바탕색 테 2px, 눈금선은 가는 실선,
# 기둥은 24px 까지·값 쪽 끝만 둥글게. 점과 기둥에는 <title> 이 있어 올려 보면 값이 뜬다.

W, H, L, R, T, B = 640, 240, 64, 20, 30, 28
MIN_SPAN = 0.2


def ticks(lo: float, hi: float, n: int = 4) -> list[float]:
    if hi <= lo:
        hi = lo + 1
    raw = (hi - lo) / n
    mag = 10 ** len(str(int(raw))) / 10 if raw >= 1 else 1
    step = next(s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw)
    start = int(lo // step) * step
    out, v = [], start
    while v <= hi + step * 0.999:
        out.append(v)
        v += step
    return out


def short(v: float) -> str:
    """눈금에 적는 짧은 수: 12,600 → '1.26만', 4,200,000 → '420만'."""
    if abs(v) >= 10000:
        return f"{v / 10000:,.2f}".rstrip("0").rstrip(".") + "만"
    return f"{v:,.0f}" if v == int(v) else f"{v:,.1f}"


def line_chart(labels: list[str], vals: list[float | None], fmt, title: str, zero: bool = False) -> str:
    """한 줄 꺾은선. 없는 달은 건너뛴다(선을 잇지 않는다)."""
    have = [v for v in vals if v is not None]
    if len(have) < 2:
        return ""
    lo, hi = (0 if zero else min(have)), max(have)
    if hi - lo < hi * MIN_SPAN:   # 조금 움직인 것이 크게 출렁인 것처럼 보이지 않게, 세로 폭을 값의 MIN_SPAN 만큼은 잡는다
        mid = (hi + lo) / 2
        lo, hi = max(0, mid - hi * MIN_SPAN / 2), mid + hi * MIN_SPAN / 2
    tk = ticks(lo, hi)
    lo, hi = tk[0], tk[-1]
    x = lambda i: L + (W - L - R) * i / max(1, len(vals) - 1)  # noqa: E731
    y = lambda v: T + (H - T - B) * (1 - (v - lo) / (hi - lo))  # noqa: E731
    grid = "".join(f'<line class="grid" x1="{L}" x2="{W - R}" y1="{y(t):.1f}" y2="{y(t):.1f}"/>'
                   f'<text class="tick" x="{L - 8}" y="{y(t) + 4:.1f}" text-anchor="end">{short(t)}</text>' for t in tk)
    segs, cur = [], []
    for i, v in enumerate(vals):
        if v is None:
            if cur:
                segs.append(cur)
            cur = []
        else:
            cur.append(f"{x(i):.1f},{y(v):.1f}")
    if cur:
        segs.append(cur)
    paths = "".join(f'<polyline class="ln" points="{" ".join(s)}"/>' for s in segs)
    dots = "".join(f'<circle class="pt{" end" if i == len(vals) - 1 else ""}" cx="{x(i):.1f}" cy="{y(v):.1f}" r="4"><title>{e(labels[i])} {e(fmt(v))}</title></circle>'
                   for i, v in enumerate(vals) if v is not None)
    marks = sorted({0, len(vals) // 2, len(vals) - 1})
    xl = "".join(f'<text class="tick" x="{x(i):.1f}" y="{H - 8}" text-anchor="{"start" if i == 0 else "end" if i == len(vals) - 1 else "middle"}">{e(labels[i])}</text>' for i in marks)
    end = ""
    if vals[-1] is not None:
        end = f'<text class="val" x="{x(len(vals) - 1) + 4:.1f}" y="{y(vals[-1]) - 12:.1f}" text-anchor="end">{e(fmt(vals[-1]))}</text>'
    rows = [[e(a), e(fmt(v)) if v is not None else "-"] for a, v in zip(labels, vals)]
    return (f'<figure class="chart"><svg viewBox="0 0 {W} {H}" role="img" aria-label="{e(title)}">{grid}{paths}{dots}{xl}{end}</svg>'
            f'{as_table(["달", e(title)], rows)}</figure>')


def column_chart(labels: list[str], series: list[tuple[str, list[int]]], title: str, unit: str = "") -> str:
    """기둥 그림. 계열이 둘이면 나란히 세우고 범례를 단다(첫 계열 1번 색, 둘째 2번 색)."""
    top = max([v for _, vs in series for v in vs] + [1])
    tk = ticks(0, top)
    hi = tk[-1]
    n, k = len(labels), len(series)
    slot = (W - L - 16) / max(1, n)
    bw = min(24, max(3, (slot - 6) / k - 2))
    y = lambda v: T + (H - T - B) * (1 - v / hi)  # noqa: E731
    grid = "".join(f'<line class="grid" x1="{L}" x2="{W - 16}" y1="{y(t):.1f}" y2="{y(t):.1f}"/>'
                   f'<text class="tick" x="{L - 8}" y="{y(t) + 4:.1f}" text-anchor="end">{short(t)}</text>' for t in tk)
    bars = ""
    for si, (name, vs) in enumerate(series):
        for i, v in enumerate(vs):
            cx = L + slot * i + slot / 2 + (si - (k - 1) / 2) * (bw + 2)
            h = max(0.0, y(0) - y(v))
            r = min(4, bw / 2, h)
            x0, y0 = cx - bw / 2, y(v)
            d = f"M{x0:.1f},{y(0):.1f}V{y0 + r:.1f}q0,-{r:.1f} {r:.1f},-{r:.1f}h{bw - 2 * r:.1f}q{r:.1f},0 {r:.1f},{r:.1f}V{y(0):.1f}z"
            bars += f'<path class="bar s{si + 1}" d="{d}"><title>{e(labels[i])} {e(name)} {num(v)}{e(unit)}</title></path>'
    every = max(1, -(-n // 7))
    xl = "".join(f'<text class="tick" x="{L + slot * i + slot / 2:.1f}" y="{H - 8}" text-anchor="middle">{e(labels[i])}</text>'
                 for i in range(n) if (n - 1 - i) % every == 0)
    legend = ""
    if k > 1:
        legend = '<figcaption class="legend">' + "".join(f'<span><i class="sw s{i + 1}"></i>{e(nm)}</span>' for i, (nm, _) in enumerate(series)) + "</figcaption>"
    rows = [[e(labels[i])] + [f"{num(vs[i])}{e(unit)}" for _, vs in series] for i in range(n)]
    return (f'<figure class="chart">{legend}<svg viewBox="0 0 {W} {H}" role="img" aria-label="{e(title)}">{grid}'
            f'<line class="axis" x1="{L}" x2="{W - 16}" y1="{y(0):.1f}" y2="{y(0):.1f}"/>{bars}{xl}</svg>'
            f'{as_table(["때"] + [e(nm) for nm, _ in series], rows)}</figure>')


def hbars(rows: list[tuple[str, float | None, str, bool]], link: dict[str, str] | None = None) -> str:
    """가로 막대. (이름, 값, 값 글자, 강조). 값이 없으면 막대 없이 글자만."""
    top = max([v for _, v, _, _ in rows if v] + [1])
    out = ""
    for name, v, text, strong in rows:
        label = f'<a href="{href(link[name])}">{e(name)}</a>' if link and name in link else e(name)
        bar = f'<i style="width:{max(1.5, v / top * 100):.1f}%"></i>' if v else ""
        out += f'<li{" class=on" if strong else ""}><span class="n">{label}</span><span class="b">{bar}</span><span class="v">{e(text)}</span></li>'
    return f'<ul class="hbars">{out}</ul>'


def spread(g: dict, top: float) -> str:
    """사분위 띠: 아래 25% ~ 위 25% 사이를 칠하고 중앙값에 금을 긋는다."""
    if not g.get("median"):
        return ""
    p = lambda v: max(0.0, min(100.0, v / top * 100))  # noqa: E731
    return (f'<div class="spread" role="img" aria-label="가운데 절반의 회사는 {man(g["q1"])}에서 {man(g["q3"])} 사이, 중앙값 {man(g["median"])}">'
            f'<i style="left:{p(g["q1"]):.1f}%;width:{p(g["q3"]) - p(g["q1"]):.1f}%"></i><b style="left:{p(g["median"]):.1f}%"></b></div>'
            f'<p class="spread-k"><span>아래 25% {man(g["q1"])}</span><span>중앙값 {man(g["median"])}</span><span>위 25% {man(g["q3"])}</span></p>')


def stat_tiles(g: dict) -> str:
    """묶음 하나의 평균·중앙값·최빈 구간."""
    if not g.get("median"):
        return note(f"회사가 {MIN_GROUP}곳보다 적어서 급여 통계를 내지 않았어요.")
    lo = g["mode"]
    return tiles([
        ("중앙값", man(g["median"]), "회사를 줄 세웠을 때 한가운데"),
        ("평균", man(g["mean"]), f'직원 수로 무게를 주면 {man(g["mean_w"])}'),
        ("가장 흔한 구간", f"{lo // 10000:,}만 원대", f"{MODE_BIN // 10000}만 원 단위로 가장 많은 회사가 몰린 곳"),
        ("회사 수", f'{num(g["n_all"])}곳', f'직원 {num(g["subs_all"])}명'),
    ])


# ── 틀 ────────────────────────────────────────────────────────────────────

def graph(title: str, desc: str, path: str, crumbs: list[tuple[str, str]], day: dt.date, about: dict | None) -> str:
    url = SITE + href(path)
    site = {"@type": "WebSite", "@id": SITE + "/#site", "name": NAME, "alternateName": TAGLINE, "url": SITE + "/", "inLanguage": "ko"}
    me = {"@type": "WebPage", "@id": url + "#page", "url": url, "name": title.rsplit(" | ", 1)[0], "description": desc, "inLanguage": "ko",
          "isPartOf": {"@id": SITE + "/#site"}, "dateModified": day.isoformat()}
    if about:
        me["about"] = about
    nodes: list[dict] = [site, me]
    if crumbs:
        me["breadcrumb"] = {"@id": url + "#path"}
        nodes.append({"@type": "BreadcrumbList", "@id": url + "#path", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": n, "item": SITE + href(p)} for i, (n, p) in enumerate(crumbs, 1)]})
    return f'<script type="application/ld+json">{js({"@context": "https://schema.org", "@graph": nodes})}</script>'


def page(title: str, desc: str, path: str, body: str, crumbs: list[tuple[str, str]] | None = None, noindex: bool = False,
         day: dt.date | None = None, tab: str = "", about: dict | None = None, cls: str = "", basis: str = "") -> str:
    """day 가 없으면(404·그때 그리는 쪽) 자기 주소와 스키마를 적지 않는다. basis 는 꼬리말의 '몇 월 자료' 글."""
    url = SITE + href(path)
    full = [(NAME, "")] + crumbs if crumbs else []
    trail = ""
    if full:
        last = len(full) - 1
        trail = '<nav class="crumbs" aria-label="위치"><ol>' + "".join(
            f'<li><a href="{href(p)}">{e(n)}</a></li>' if i < last else f'<li aria-current="page">{e(n)}</li>' for i, (n, p) in enumerate(full)) + "</ol></nav>"
    robots = f'<meta name="robots" content="{"noindex,follow" if noindex else "index,follow,max-image-preview:large,max-snippet:-1"}">'
    on = ' aria-current="page"'
    top = "".join(f'<a href="{href(p)}"{on if p == tab else ""}>{e(n)}</a>' for p, _, n in MENU[1:])
    bottom = "".join(f'<a href="{href(p)}"{on if p == tab else ""}>{emo(i)}{e(n)}</a>' for p, i, n in MENU)
    sis = "".join(f'<a href="{u}/">{emo(i)}<span><b>{e(n)}</b>{e(w)}</span></a>' for u, i, n, w in SISTERS)
    canon = f'<link rel="canonical" href="{url}">' if day else ""
    ld = graph(title, desc, path, full, day, about) if day else ""
    return f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{e(title)}</title><meta name="description" content="{e(desc)}">{canon}{robots}
<meta property="og:type" content="website"><meta property="og:site_name" content="{NAME}"><meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{url}"><meta property="og:locale" content="ko_KR"><meta property="og:image" content="{SITE}/og.png"><meta name="twitter:card" content="summary_large_image">
<meta name="color-scheme" content="light dark"><meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)"><meta name="theme-color" content="#141b26" media="(prefers-color-scheme: dark)"><link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin><link rel="stylesheet" href="/style.css"><link rel="stylesheet" href="{FONT}" media="print" onload="this.media='all'"><noscript><link rel="stylesheet" href="{FONT}"></noscript>
<script type="module" src="/app.js"></script>{ld}</head>
<body{' class="' + cls + '"' if cls else ""}><a class="skip" href="#main">본문 바로 가기</a><header class="top"><div class="in"><a class="logo" href="/">{LOGO}{NAME}</a><nav class="menu" aria-label="주요 메뉴">{top}</nav></div></header>
<main id="main">{trail}{body}</main>
<footer><div class="in"><p class="gos"><button type="button" class="act share" hidden>이 페이지 공유하기</button></p><nav class="sis" aria-label="함께 보면 좋은 사이트">{sis}</nav>
<p>직원 수와 급여는 국민연금공단이 공개하는 「국민연금 가입 사업장 내역」으로 셈했어요. {basis}법인은 가입자 3명 이상, 개인 사업장은 10명 이상인 곳만 공개돼요.</p>
<p>{ESTIMATE_NOTE} <a href="{href("계산-방법")}">계산 방법 보기</a></p></div></footer>
<nav class="tabbar" aria-label="아래 메뉴">{bottom}</nav></body></html>
"""


def find_box(big: bool = False) -> str:
    return (f'<form class="find{" big" if big else ""}" role="search" autocomplete="off"><label class="sr" for="q">회사 이름</label>'
            '<input id="q" name="q" type="search" placeholder="회사 이름을 적어 보세요" enterkeyhint="search">'
            '<button type="submit">찾기</button><ul class="found" hidden></ul></form>')


# ── 회사 ──────────────────────────────────────────────────────────────────

def company_facts(c: dict, hist: list[dict], months: dict[int, dict]) -> dict:
    """회사 쪽에 쓰는 숫자. hist: [{ym, subs, amount, joined, lost}] 오래된 달부터. months: ym → {rate, income_cap}."""
    pays = []
    for h in hist:
        m = months.get(h["ym"])
        pays.append(round(h["amount"] / h["subs"] / float(m["rate"])) if m and h["subs"] > 0 and h["amount"] > 0 else None)
    last12 = hist[-12:]
    joined, lost = sum(h["joined"] for h in last12), sum(h["lost"] for h in last12)
    avg = sum(h["subs"] for h in last12) / len(last12) if last12 else 0
    have = [p for p in pays[-12:] if p is not None]
    prev = hist[-2]["subs"] if len(hist) > 1 else None
    year_ago = next((h["subs"] for h in hist if h["ym"] == c["ym"] - 100), None)
    return {"pays": pays, "joined12": joined, "lost12": lost, "n12": len(last12),
            "leave_rate": lost / avg if avg and len(last12) >= 6 else None, "join_rate": joined / avg if avg and len(last12) >= 6 else None,
            "pay_median12": round(statistics.median(have)) if len(have) >= 6 else None, "prev": prev, "year_ago": year_ago}


def delta(now: int, before: int | None, word: str) -> str:
    if before is None:
        return ""
    d = now - before
    return f"{word} 그대로" if d == 0 else f'{word}보다 {num(abs(d))}명 {"늘었어요" if d > 0 else "줄었어요"}'


def company_page(c: dict, hist: list[dict], months: dict[int, dict], groups: dict, names: dict, peers: list[dict], day: dt.date) -> str:
    f = company_facts(c, hist, months)
    show = c["subs"] >= MIN_SUBS_FOR_PAY and c.get("pay") is not None
    pay = pay_text(c.get("pay"), c["pay_capped"], c["subs"])
    ind = groups.get(("industry", c.get("ind_name") or "", ""))
    area = groups.get(("sigungu", c["sigungu"], ""))
    allg = groups[("all", "", "")]
    sido_name, area_name = names["sido"].get(c["sido"], ""), names["sigungu"].get(c["sigungu"], "")
    where = area_name or sido_name
    ymt = ym_text(c["ym"])

    items = [("직원 수", f'{num(c["subs"])}명', delta(c["subs"], f["year_ago"], "1년 전") or delta(c["subs"], f["prev"], "지난달")),
             ("이번 달 입사 · 퇴사", f'+{num(c["joined"])} · −{num(c["lost"])}', "국민연금 자격을 얻은 사람과 잃은 사람")]
    if show:
        items.append(("추정 평균 월급", pay[2:], f'세전 · 연 {round(c["pay"] * 12 / 10000):,}만 원{" 이상" if c["pay_capped"] else ""}'))
        if c.get("ind_top_pct") and ind and ind.get("median"):
            items.append(("같은 업종에서", f'상위 {c["ind_top_pct"]}%', f'{e(c["ind_name"])} {num(ind["n"])}곳 가운데'))
    else:
        items.append(("추정 평균 월급", "비공개", f"직원이 {MIN_SUBS_FOR_PAY}명보다 적으면 한 사람의 급여가 드러날 수 있어서 보여 드리지 않아요"))
    head = (f'<section class="hero"><h1>{e(c["name"])}</h1>'
            + chips([(c.get("ind_name") or "", ind_path(c["ind_name"]) if ind and ind.get("median") else ""),
                     (where, sgg_path(sido_name, area_name) if area_name and area else sido_path(sido_name) if sido_name else ""),
                     ("법인" if c["kind"] == 1 else "개인 사업장", ""),
                     (f'국민연금 가입 {c["applied"][:4]}년' if c.get("applied") else "", "")][:4])
            + f'<p class="lead">{ymt} 기준 직원은 <b>{num(c["subs"])}명</b>'
            + (f', 추정 평균 월급은 <b>{pay[2:]}</b>(세전)이에요.' if show else "이에요.") + "</p>" + tiles(items) + "</section>")

    labels = [ym_short(h["ym"]) for h in hist]
    body = head
    if len(hist) >= 2:
        body += card(h2("👥", "직원 수는 어떻게 바뀌었나요") + line_chart(labels, [h["subs"] for h in hist], lambda v: f"{num(v)}명", "직원 수")
                     + note("국민연금에 가입한 직원 수예요. 만 60세가 넘었거나 한 달 근로시간이 짧은 직원은 빠져 있을 수 있어요."))
        extra = ""
        if f["leave_rate"] is not None:
            extra = tiles([(f'최근 {f["n12"]}개월 입사', f'{num(f["joined12"])}명', f'평균 직원 수의 {f["join_rate"]:.0%}'),
                           (f'최근 {f["n12"]}개월 퇴사', f'{num(f["lost12"])}명', f'평균 직원 수의 {f["leave_rate"]:.0%}')])
        body += card(h2("🚪", "입사와 퇴사") + extra
                     + column_chart(labels, [("입사", [h["joined"] for h in hist]), ("퇴사", [h["lost"] for h in hist])], "달마다의 입사·퇴사", "명"))
    if show:
        comp = [(c["name"], c["pay"], pay[2:], True)]
        link = {}
        if ind and ind.get("median"):
            comp.append((f'{c["ind_name"]} 중앙값', ind["median"], man(ind["median"]), False))
            link[f'{c["ind_name"]} 중앙값'] = ind_path(c["ind_name"])
        if area and area.get("median") and area_name:
            comp.append((f"{area_name} 중앙값", area["median"], man(area["median"]), False))
            link[f"{area_name} 중앙값"] = sgg_path(sido_name, area_name)
        comp.append(("전체 회사 중앙값", allg["median"], man(allg["median"]), False))
        trend = ""
        if sum(p is not None for p in f["pays"]) >= 2:
            trend = line_chart(labels, f["pays"], lambda v: f"{round(v / 10000):,}만", "추정 평균 월급(원)")
        med = f'<p class="lead">최근 열두 달의 중앙값은 <b>{man(f["pay_median12"])}</b>이에요.</p>' if f["pay_median12"] else ""
        cap = note("이 회사는 국민연금 소득 상한에 걸려 있어요. 실제 평균 급여는 이보다 높아요.") if c["pay_capped"] else ""
        body += card(h2("💰", "추정 월급은 어느 정도인가요") + hbars(comp, link) + cap + med + trend + note(ESTIMATE_NOTE))
    addr = c.get("addr_road") or c.get("addr_jibun") or ""
    if addr:
        q = quote(f'{addr} {c["name"]}')
        body += card(h2("📍", "어디에 있나요") + f"<p>{e(addr)}</p>" + '<p class="maps">'
                     f'<a href="https://map.kakao.com/?q={q}" rel="nofollow noopener" target="_blank">카카오맵</a>'
                     f'<a href="https://map.naver.com/p/search/{q}" rel="nofollow noopener" target="_blank">네이버 지도</a>'
                     f'<a href="https://www.tmap.co.kr/tmap2/mobile/route.jsp?name={quote(c["name"])}" rel="nofollow noopener" target="_blank">티맵</a></p>')
    if peers:
        body += card(h2("🏢", f'{c.get("ind_name") or "같은 업종"}의 다른 회사') + company_rows(peers, with_ind=False))
    title = f'{c["name"]} 직원 수·입퇴사·추정 연봉 | {NAME}'
    desc = (f'{c["name"]}의 {ymt} 직원 수는 {num(c["subs"])}명, 이번 달 입사 {num(c["joined"])}명·퇴사 {num(c["lost"])}명'
            + (f', 추정 평균 월급은 세전 {pay[2:]}이에요.' if show else "이에요.") + " 국민연금 가입 사업장 내역으로 셈했어요.")
    crumbs = ([(c["ind_name"], ind_path(c["ind_name"]))] if ind and ind.get("median") else []) + [(c["name"], c_path(c["wkey"]))]
    about = {"@type": "Organization", "name": c["name"], **({"address": addr} if addr else {}), "numberOfEmployees": {"@type": "QuantitativeValue", "value": c["subs"]}}
    return page(title, desc, c_path(c["wkey"]), body, crumbs, noindex=c["subs"] < INDEX_MIN_SUBS, day=day, about=about, basis=f"이 쪽은 {ymt} 자료예요. ")


def view_page() -> str:
    """미리 만들지 않은 회사를 그때 그리는 틀. 주소는 /c/<번호>/ 그대로이고 app.js 가 채운다."""
    body = ('<div id="view" data-min="%d"><section class="hero"><h1>회사 정보를 불러오고 있어요</h1>'
            '<p class="lead">잠깐만 기다려 주세요.</p></section></div>' % MIN_SUBS_FOR_PAY) + card(h2("🔎", "다른 회사 찾기") + find_box())
    return page(f"회사 정보 | {NAME}", "회사별 직원 수, 입사·퇴사, 추정 월급을 보여 드려요.", "c/view.html", body, noindex=True)


# ── 묶음(업종·지역) ───────────────────────────────────────────────────────

def trend_card(series: list[tuple[int, dict]], what: str) -> str:
    """달마다의 중앙값과 직원 수."""
    labels = [ym_short(ym) for ym, _ in series]
    med = line_chart(labels, [g.get("median") for _, g in series], lambda v: f"{round(v / 10000):,}만", f"{what} 중앙값(원)")
    emp = line_chart(labels, [g["subs_all"] for _, g in series], lambda v: f"{num(v)}명", f"{what} 직원 수")
    out = ""
    if med:
        out += card(h2("📈", "추정 월급 중앙값은 어떻게 바뀌었나요") + med)
    if emp:
        out += card(h2("👥", "직원 수는 어떻게 바뀌었나요") + emp)
    return out


def flow_card(g: dict, ymt: str) -> str:
    return card(h2("🚪", f"{ymt} 입사와 퇴사") + tiles([
        ("입사", f'{num(g["joined"])}명', "국민연금 자격을 새로 얻은 사람"), ("퇴사", f'{num(g["lost"])}명', "자격을 잃은 사람"),
        ("차이", f'{g["joined"] - g["lost"]:+,}명', "입사에서 퇴사를 뺀 수")]))


def industry_page(name: str, series: list[tuple[int, dict]], by_sido: list[tuple[str, dict]], top: list[dict], allg: dict, day: dt.date) -> str:
    ym, g = series[-1]
    ymt = ym_text(ym)
    scale = max(g["q3"] * 1.25, allg["q3"] * 1.25)
    body = (f'<section class="hero"><h1>{e(name)} 연봉과 직원 수</h1><p class="lead">{ymt} 기준 {e(name)} 회사 <b>{num(g["n_all"])}곳</b>의 '
            f'추정 월급 중앙값은 <b>{man(g["median"])}</b>(세전)이에요. 전체 회사 중앙값 {man(allg["median"])}보다 '
            f'{"높아요" if g["median"] > allg["median"] else "낮아요" if g["median"] < allg["median"] else "같아요"}.</p>{stat_tiles(g)}</section>')
    body += card(h2("📊", "회사마다 얼마나 차이 나나요") + spread(g, scale)
                 + hbars([(name, g["median"], man(g["median"]), True), ("전체 회사", allg["median"], man(allg["median"]), False)])
                 + note("가운데 절반의 회사가 색칠한 구간 안에 있어요. " + ESTIMATE_NOTE))
    body += flow_card(g, ymt) + trend_card(series, name)
    rows = [(n, s["median"], man(s["median"]), False) for n, s in sorted(by_sido, key=lambda x: -(x[1]["median"] or 0)) if s.get("median")]
    if rows:
        body += card(h2("📍", "지역별 중앙값") + hbars(rows) + note(f"회사가 {MIN_GROUP}곳 이상인 시도만 적었어요."))
    if top:
        body += card(h2("🏢", "직원이 많은 회사") + company_rows(top, with_ind=False))
    title = f"{name} 평균 연봉·중앙값·직원 수 | {NAME}"
    desc = (f"{ymt} 기준 {name} {num(g['n_all'])}곳의 추정 월급 중앙값 {man(g['median'])}, 평균 {man(g['mean'])}, "
            f"가장 흔한 구간 {g['mode'] // 10000:,}만 원대. 직원이 많은 회사와 지역별 차이도 볼 수 있어요.")
    return page(title, desc, ind_path(name), body, [("업종별", "업종"), (name, ind_path(name))], day=day, tab="업종", basis=f"이 쪽은 {ymt} 자료예요. ")


def industry_index(inds: list[dict], ym: int, day: dt.date) -> str:
    ymt = ym_text(ym)
    big = sorted(inds, key=lambda g: -g["subs_all"])
    top = sorted(inds, key=lambda g: -g["median"])[:20]
    link = {g["code"]: ind_path(g["code"]) for g in inds}
    rows = [[f'<a href="{href(ind_path(g["code"]))}">{e(g["code"])}</a>', f'{num(g["n_all"])}곳', f'{num(g["subs_all"])}명', man(g["median"]), man(g["mean"])] for g in big]
    body = (f'<section class="hero"><h1>업종별 연봉과 직원 수</h1><p class="lead">{ymt} 기준 회사가 {MIN_GROUP}곳 이상인 업종 <b>{num(len(inds))}개</b>의 '
            "추정 월급 중앙값과 직원 수예요.</p></section>"
            + card(h2("🏆", "중앙값이 높은 업종") + hbars([(g["code"], g["median"], man(g["median"]), False) for g in top], link) + note(ESTIMATE_NOTE))
            + card(h2("🏭", "모든 업종") + '<p><input class="filter" type="search" placeholder="업종 이름으로 줄이기" aria-label="업종 이름으로 줄이기" data-filter="#inds"></p>'
                   + table(["업종", "회사", "직원", "중앙값", "평균"], rows, "list").replace("<table", '<table id="inds"', 1)))
    return page(f"업종별 평균 연봉·중앙값 순위 | {NAME}", f"{ymt} 기준 {len(inds)}개 업종의 추정 월급 중앙값·평균과 직원 수를 한눈에 견줘 보세요.",
                "업종", body, [("업종별", "업종")], day=day, tab="업종", basis=f"이 쪽은 {ymt} 자료예요. ")


def area_page(kind: str, name: str, path: str, series: list[tuple[int, dict]], children: list[tuple[str, str, dict]], top: list[dict],
              allg: dict, crumbs: list[tuple[str, str]], day: dt.date) -> str:
    ym, g = series[-1]
    ymt = ym_text(ym)
    body = (f'<section class="hero"><h1>{e(name)} 회사 연봉과 직원 수</h1><p class="lead">{ymt} 기준 {e(name)}에는 국민연금 가입 회사가 '
            f'<b>{num(g["n_all"])}곳</b>, 직원이 <b>{num(g["subs_all"])}명</b> 있어요.'
            + (f' 추정 월급 중앙값은 <b>{man(g["median"])}</b>(세전)이에요.' if g.get("median") else "") + f"</p>{stat_tiles(g)}</section>")
    if g.get("median"):
        body += card(h2("📊", "회사마다 얼마나 차이 나나요") + spread(g, max(g["q3"], allg["q3"]) * 1.25)
                     + hbars([(name, g["median"], man(g["median"]), True), ("전체 회사", allg["median"], man(allg["median"]), False)]) + note(ESTIMATE_NOTE))
    body += flow_card(g, ymt) + trend_card(series, name)
    if children:
        ch = sorted(children, key=lambda x: -(x[2].get("median") or 0))
        body += card(h2("🗺️", f"{name}의 시·군·구") + hbars([(n, s.get("median"), man(s.get("median")) if s.get("median") else f'{num(s["n_all"])}곳', False) for n, _, s in ch],
                                                           {n: p for n, p, _ in ch}))
    if top:
        body += card(h2("🏢", "직원이 많은 회사") + company_rows(top))
    title = f"{name} 회사 평균 연봉·직원 수 | {NAME}"
    desc = (f"{ymt} 기준 {name}의 국민연금 가입 회사 {num(g['n_all'])}곳, 직원 {num(g['subs_all'])}명"
            + (f", 추정 월급 중앙값 {man(g['median'])}." if g.get("median") else ".") + " 직원이 많은 회사도 볼 수 있어요.")
    return page(title, desc, path, body, crumbs, day=day, tab="지역", basis=f"이 쪽은 {ymt} 자료예요. ")


def area_index(sidos: list[tuple[str, dict]], ym: int, allg: dict, day: dt.date) -> str:
    ymt = ym_text(ym)
    rows = sorted(sidos, key=lambda x: -(x[1].get("median") or 0))
    body = (f'<section class="hero"><h1>지역별 회사 연봉과 직원 수</h1><p class="lead">{ymt} 기준 시도별 추정 월급 중앙값이에요. '
            f'전체 회사의 중앙값은 <b>{man(allg["median"])}</b>이에요.</p></section>'
            + card(h2("📍", "시도별 중앙값") + hbars([(n, s.get("median"), man(s.get("median")), False) for n, s in rows], {n: sido_path(n) for n, _ in rows}) + note(ESTIMATE_NOTE))
            + card(h2("👥", "시도별 회사와 직원") + table(["시도", "회사", "직원", "중앙값", "평균"], [
                [f'<a href="{href(sido_path(n))}">{e(n)}</a>', f'{num(s["n_all"])}곳', f'{num(s["subs_all"])}명', man(s.get("median")), man(s.get("mean"))]
                for n, s in sorted(sidos, key=lambda x: -x[1]["subs_all"])], "list")))
    return page(f"지역별 회사 평균 연봉·직원 수 | {NAME}", f"{ymt} 기준 시도·시군구별 국민연금 가입 회사 수, 직원 수, 추정 월급 중앙값을 견줘 보세요.",
                "지역", body, [("지역별", "지역")], day=day, tab="지역", basis=f"이 쪽은 {ymt} 자료예요. ")


# ── 채용 동향 ─────────────────────────────────────────────────────────────

FOLD_SHARE = 0.01   # 전체의 1%가 안 되는 값은 "기타"로 묶는다
FOLD_KEEP = 17      # 그래도 줄은 이만큼까지만(시도 17곳이 다 들어간다)


def fold(rows: list[tuple[str, int]]) -> list[tuple[str, int]]:
    """[(값, 수)] 에서 적은 것을 "기타" 한 줄로 묶어 맨 끝에 둔다. 합계는 그대로다."""
    total = sum(n for _, n in rows)
    big = [(v, n) for v, n in sorted(rows, key=lambda x: -x[1]) if v != "기타" and n >= total * FOLD_SHARE][:FOLD_KEEP]
    rest = total - sum(n for _, n in big)
    return big + ([("기타", rest)] if rest > 0 else [])


def jobs_page(j: dict, day: dt.date) -> str:
    """j: {yearly: [(해, 수)], monthly: [(yyyy-mm, 수)], daily: [(날, 수)], dims: {dim: [(값, 수)]}, sources: [(출처, 수)], total, since}"""
    this, last = j["monthly"][-1], j["monthly"][-2] if len(j["monthly"]) > 1 else None
    y_now = j["yearly"][-1]
    t = [("지금까지 모은 공고", f'{num(j["total"])}건', f'{j["since"]}년부터'),
         (f"{int(this[0][5:])}월 공고", f"{num(this[1])}건", f"지난달 {num(last[1])}건" if last else ""),
         (f"{y_now[0]}년 공고", f"{num(y_now[1])}건", "")]
    body = ('<section class="hero"><h1>공공 채용 공고 동향</h1><p class="lead">정부·지자체·교육청·공공기관이 낸 채용 공고를 날짜별로 모아 셌어요. '
            f'{int(this[0][:4])}년 {int(this[0][5:])}월에는 <b>{num(this[1])}건</b>이 올라왔어요.</p>{tiles(t)}</section>')
    body += card(h2("📅", "달마다 올라온 공고") + column_chart([f"{m[2:4]}.{m[5:7]}" for m, _ in j["monthly"]], [("공고", [n for _, n in j["monthly"]])], "달마다의 공고 수", "건"))
    body += card(h2("🗓️", "해마다 올라온 공고") + column_chart([str(y) for y, _ in j["yearly"]], [("공고", [n for _, n in j["yearly"]])], "해마다의 공고 수", "건")
                 + (note(f'{y_now[0]}년은 지금까지 올라온 수예요.') if y_now[0] == j.get("this_year") else ""))
    if j["daily"]:
        body += card(h2("☀️", "최근 날마다 올라온 공고") + column_chart([f"{int(d[5:7])}.{int(d[8:10])}" for d, _ in j["daily"]], [("공고", [n for _, n in j["daily"]])], "날마다의 공고 수", "건")
                     + note("주말과 공휴일에는 거의 올라오지 않아요."))
    for dim in ("hire", "region", "sector", "recruit"):
        rows = j["dims"].get(dim) or []
        if rows:
            body += card(h2({"hire": "🏛️", "region": "📍", "sector": "🧭", "recruit": "🎓"}[dim], f"{DIM_NAME[dim]}별 공고(최근 1년)")
                         + hbars([(v, n, f"{num(n)}건", False) for v, n in fold(rows)]))
    src = "".join(f"<li><b>{e(SOURCE_NAME.get(s, s))}</b> {num(n)}건</li>" for s, n in j["sources"])
    body += card(h2("📚", f'어디서 모았나요({j["since"]}년부터)') + f'<ul class="plain">{src}</ul>'
                 + note('공고를 하나씩 찾아보려면 <a href="https://jiwon.knowhow-it.com/">나라지원</a>에서 기관별·지역별로 볼 수 있어요.'))
    return page(f"공공 채용 공고 동향: 연도·월·일별 공고 수 | {NAME}",
                f"공공 채용 공고 {num(j['total'])}건을 해·달·날마다, 기관 유형·지역·분야별로 셌어요. 언제 공고가 많이 올라오는지 확인해 보세요.",
                "채용-동향", body, [("채용 동향", "채용-동향")], day=day, tab="채용-동향")


# ── 첫 화면·안내 ──────────────────────────────────────────────────────────

def home_page(ym: int, groups: dict, inds: list[dict], sidos: list[tuple[str, dict]], top: list[dict], jobs: dict | None, day: dt.date) -> str:
    allg = groups[("all", "", "")]
    ymt = ym_text(ym)
    sizes = [(SIZE_NAME[b], groups[("size", b, "")]) for b, _, _ in SIZE_BANDS if ("size", b, "") in groups]
    hero = (f'<section class="hero home"><h1>회사 이름으로 직원 수와 연봉을 찾아보세요</h1>'
            f'<p class="lead">국민연금 가입 회사 <b>{num(allg["n_all"])}곳</b>, 직원 <b>{num(allg["subs_all"])}명</b>의 {ymt} 숫자예요.</p>{find_box(big=True)}'
            + tiles([("회사 중앙값", man(allg["median"]), "회사를 줄 세웠을 때 한가운데 회사의 추정 월급"),
                     ("직원 중앙값", man(allg["median_w"]), "직원을 줄 세웠을 때 한가운데"),
                     ("평균", man(allg["mean"]), f'직원 수로 무게를 주면 {man(allg["mean_w"])}'),
                     ("가장 흔한 구간", f'{allg["mode"] // 10000:,}만 원대', "가장 많은 회사가 몰린 곳")]) + "</section>")
    body = hero
    body += card(h2("🏢", "회사가 클수록 얼마나 더 받나요")
                 + hbars([(n, g.get("median"), man(g.get("median")), False) for n, g in sizes]) + note("직원 수 구간별 추정 월급 중앙값이에요. " + ESTIMATE_NOTE))
    body += card(h2("🚪", f"{ymt} 입사와 퇴사") + tiles([("입사", f'{num(allg["joined"])}명', ""), ("퇴사", f'{num(allg["lost"])}명', ""),
                                                      ("차이", f'{allg["joined"] - allg["lost"]:+,}명', "입사에서 퇴사를 뺀 수")]))
    hi = sorted(inds, key=lambda g: -g["median"])[:10]
    body += card(h2("🏆", "중앙값이 높은 업종") + hbars([(g["code"], g["median"], man(g["median"]), False) for g in hi], {g["code"]: ind_path(g["code"]) for g in hi})
                 + f'<p class="more"><a href="{href("업종")}">업종 {num(len(inds))}개 모두 보기</a></p>')
    rows = sorted(sidos, key=lambda x: -(x[1].get("median") or 0))
    body += card(h2("📍", "지역별 중앙값") + hbars([(n, s.get("median"), man(s.get("median")), False) for n, s in rows], {n: sido_path(n) for n, _ in rows}))
    if top:
        body += card(h2("👥", "직원이 가장 많은 회사") + company_rows(top))
    if jobs:
        m = jobs["monthly"][-12:]
        body += card(h2("📈", "공공 채용 공고는 얼마나 올라오나요") + column_chart([f"{a[2:4]}.{a[5:7]}" for a, _ in m], [("공고", [n for _, n in m])], "달마다의 공고 수", "건")
                     + f'<p class="more"><a href="{href("채용-동향")}">채용 동향 자세히 보기</a></p>')
    return page(f"{NAME} — {TAGLINE}", f"회사 이름으로 직원 수, 입사·퇴사, 추정 연봉을 찾아보세요. {ymt} 기준 {num(allg['n_all'])}곳의 숫자와 업종·지역별 중앙값이 있어요.",
                "", body, day=day, cls="home", basis=f"지금 보이는 숫자는 {ymt} 자료예요. ")


def method_page(months: dict[int, dict], ym: int, day: dt.date) -> str:
    m = months[ym]
    rate, cap = float(m["rate"]), int(m["income_cap"])
    body = ('<section class="hero"><h1>숫자를 어떻게 셈했나요</h1><p class="lead">국민연금공단이 달마다 공개하는 자료 하나로 셈해요. 추정이라서 실제와 다를 수 있어요.</p></section>'
            + card(h2("🧮", "추정 월급") + f"<p>회사가 한 달에 낸 국민연금 보험료를 직원 수로 나누고, 다시 보험료율로 나눠요.</p>"
                   f'<p class="formula">추정 월급 = 그 달 보험료 ÷ 직원 수 ÷ 보험료율({rate:.1%})</p>'
                   f"<p>예를 들어 직원 10명인 회사가 332만 5천 원을 냈다면 한 사람에 33만 2,500원이고, {rate:.1%}로 나누면 350만 원이에요.</p>"
                   + note("세전이고, 회사와 직원이 절반씩 내는 보험료를 합친 금액으로 셈해요."))
            + card(h2("⚠️", "실제와 다를 수 있는 까닭") + '<ul class="plain">'
                   f"<li><b>소득 상한</b> 국민연금은 월 {cap // 10000:,}만 원까지만 보험료를 매겨요. 그보다 많이 받는 직원이 많은 회사는 실제보다 낮게 나오고, 상한 가까이 나온 회사는 “이상”이라고 적어요.</li>"
                   "<li><b>가입자만</b> 국민연금에 가입한 직원만 들어가요. 만 60세가 넘은 직원, 한 달 근로시간이 짧은 직원은 빠져요.</li>"
                   "<li><b>성과급</b> 보험료는 지난해 소득으로 정해져서 올해 오른 급여나 성과급은 늦게 반영돼요.</li>"
                   f"<li><b>작은 회사</b> 직원이 {MIN_SUBS_FOR_PAY}명보다 적으면 한 사람의 급여가 드러날 수 있어서 급여를 보여 드리지 않아요.</li>"
                   "<li><b>사업장 단위</b> 한 회사가 본사와 공장을 따로 신고하면 따로 나와요.</li></ul>")
            + card(h2("📊", "평균·중앙값·가장 흔한 구간") + '<ul class="plain">'
                   "<li><b>회사 한 곳</b> 자료에 회사 전체 금액과 인원만 있어서 그 회사 직원들의 중앙값은 알 수 없어요. 회사 쪽에는 평균만 적어요.</li>"
                   "<li><b>업종·지역·규모</b> 회사마다의 추정 월급을 줄 세워 중앙값과 사분위를 내요. 직원 수로 무게를 준 값도 함께 적어요.</li>"
                   f"<li><b>가장 흔한 구간</b> {MODE_BIN // 10000}만 원 단위로 나눠 가장 많은 회사가 든 구간이에요.</li>"
                   f"<li>회사가 {MIN_GROUP}곳보다 적은 묶음은 통계를 내지 않아요.</li></ul>")
            + card(h2("🚪", "입사와 퇴사") + "<p>그 달에 국민연금 자격을 새로 얻은 사람과 잃은 사람 수예요. 회사를 옮기지 않고 자격만 바뀐 경우도 들어 있어요.</p>")
            + card(h2("📚", "자료") + '<p>국민연금공단 「국민연금 가입 사업장 내역」(공공데이터포털). 달마다 새 자료로 바꿔요. '
                   "법인은 가입자 3명 이상, 개인 사업장은 10명 이상인 곳만 공개돼요.</p>"))
    return page(f"추정 연봉 계산 방법 | {NAME}", "국민연금 보험료로 회사의 평균 월급을 추정하는 방법과, 실제와 다를 수 있는 까닭을 정리했어요.",
                "계산-방법", body, [("계산 방법", "계산-방법")], day=day, tab="계산-방법")


def not_found() -> str:
    return page(f"찾을 수 없는 쪽 | {NAME}", "주소가 바뀌었거나 없는 쪽이에요.", "404.html",
                '<section class="hero"><h1>찾을 수 없는 쪽이에요</h1><p class="lead">회사 이름으로 다시 찾아보세요.</p>' + find_box(big=True) + "</section>", noindex=True)


def sitemap(urls: list[tuple[str, dt.date]]) -> str:
    body = "".join(f"<url><loc>{SITE}{href(p)}</loc><lastmod>{d.isoformat()}</lastmod></url>" for p, d in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>\n'


# ── 모두 찍기 ─────────────────────────────────────────────────────────────

def render_all(d: dict, day: dt.date) -> Iterator[tuple[str, str, bool]]:
    """(파일 경로, 글, 검색에 내놓나). d 는 build.load() 가 준 것:
    months {ym: {rate, income_cap}}, stats [nps_group_stats 줄], companies [사업장 줄], history {wkey: [달 줄]},
    top {("industry"|"sigungu"|"sido", code): [사업장 줄]}, jobs(채용 집계. 없으면 None)"""
    months = d["months"]
    ym = max(months)
    by: dict[tuple[str, str, str], dict[int, dict]] = {}
    for s in d["stats"]:
        if s["ym"] not in months:   # 넣는 중인 달(통계는 먼저 들어가고 nps_months 는 맨 끝에 적힌다)은 아직 쓰지 않는다
            continue
        by.setdefault((s["kind"], s["code"], s["sido"]), {})[s["ym"]] = s
    now = {k: v[ym] for k, v in by.items() if ym in v}
    series = lambda k: sorted(by[k].items())  # noqa: E731
    allg = now[("all", "", "")]
    names = {"sido": {k[1]: g["name"] for k, g in now.items() if k[0] == "sido"},
             "sigungu": {k[1]: g["name"] for k, g in now.items() if k[0] == "sigungu"}}
    inds = [g for k, g in now.items() if k[0] == "industry" and g.get("median")]
    sidos = [(g["name"], g) for k, g in now.items() if k[0] == "sido" and g["name"]]

    def with_area(rows: list[dict]) -> list[dict]:
        return [{**c, "area": names["sigungu"].get(c["sigungu"]) or names["sido"].get(c["sido"], "")} for c in rows]

    yield "index.html", home_page(ym, now, inds, sidos, d["top"].get(("all", ""), [])[:20], d.get("jobs"), day), True
    yield "계산-방법/index.html", method_page(months, ym, day), True
    yield "404.html", not_found(), False
    yield "c/view.html", view_page(), False
    if d.get("jobs"):
        yield "채용-동향/index.html", jobs_page(d["jobs"], day), True

    yield "업종/index.html", industry_index(inds, ym, day), True
    for g in inds:
        name = g["code"]
        per = [(names["sido"].get(k[2], ""), s) for k, s in now.items() if k[0] == "industry_sido" and k[1] == name and names["sido"].get(k[2])]
        yield f"{ind_path(name)}/index.html", industry_page(name, series(("industry", name, "")), per, with_area(d["top"].get(("industry", name), [])), allg, day), True

    yield "지역/index.html", area_index(sidos, ym, allg, day), True
    for code, sname in names["sido"].items():
        if not sname:
            continue
        kids = [(g["name"][len(sname):].strip(), sgg_path(sname, g["name"]), g) for k, g in now.items()
                if k[0] == "sigungu" and k[1][:2] == code and g["name"][len(sname):].strip()]
        yield (f"{sido_path(sname)}/index.html",
               area_page("sido", sname, sido_path(sname), series(("sido", code, "")), kids, d["top"].get(("sido", code), []), allg,
                         [("지역별", "지역"), (sname, sido_path(sname))], day), True)
        for short, path, g in kids:
            k = next(kk for kk, gg in now.items() if gg is g)
            yield (f"{path}/index.html",
                   area_page("sigungu", g["name"], path, series(k), [], d["top"].get(("sigungu", k[1]), []), allg,
                             [("지역별", "지역"), (sname, sido_path(sname)), (short, path)], day), True)

    for c in d["companies"]:
        peers = [p for p in d["top"].get(("industry", c.get("ind_name") or ""), []) if p["wkey"] != c["wkey"]][:8]
        hist = sorted(d["history"].get(c["wkey"], []), key=lambda h: h["ym"])
        yield f"{c_path(c['wkey'])}/index.html", company_page(c, hist, months, now, names, with_area(peers), day), c["subs"] >= INDEX_MIN_SUBS
