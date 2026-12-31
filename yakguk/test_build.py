"""문연약국 사이트 만들기(build.py) 검증. 네트워크 없이 돈다. 기관은 지어낸 것이다."""
import json
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

sys.path.insert(0, str(Path(__file__).parent))
import build as b  # noqa: E402

bad = 0


def eq(got, want, msg):
    global bad
    if got != want:
        bad += 1
        print(f"  FAIL {msg}: {got!r} != {want!r}")


def ok(cond, msg):
    eq(bool(cond), True, msg)


# ── 작은 것들 ──────────────────────────────────────────────────────────────
WEEK = {str(d): ["0900", "1900"] for d in range(1, 6)}
eq(b.span(["0900", "1800"]), "09:00–18:00", "시간")
eq(b.span(["2200", "0200"]), "22:00–다음 날 02:00", "자정 넘김(닫는 시각이 더 이름)")
eq(b.span(["0900", "2600"]), "09:00–다음 날 02:00", "자정 넘김(2600)")
eq(b.span(["0900", "2400"]), "09:00–24:00", "자정까지")
eq(b.span(["0900", "2359"]), "09:00–24:00", "23:59 는 자정까지")
eq(b.span(["0000", "2359"]), "24시간", "종일")
eq(b.week_text({}), "영업시간 정보 없음", "시간 모름")
eq(b.week_text({**WEEK, "6": ["0900", "1400"]}), "평일 09:00–19:00 · 토 09:00–14:00 · 일 쉼 · 공휴일 정보 없음", "한 주")
eq(b.week_text({"1": ["0900", "1900"], "2": ["0900", "2100"], "3": ["0900", "1900"], "7": ["1000", "1500"], "8": ["1000", "1500"]}),
   "월·수 09:00–19:00 · 화 09:00–21:00 · 목·금 쉼 · 토 쉼 · 일 10:00–15:00 · 공휴일 10:00–15:00", "평일이 날마다 다름")
eq(b.week_parts({**WEEK, "6": ["0900", "1400"]}), [("평일 09:00–19:00", True), ("토 09:00–14:00", True), ("일 쉼", False), ("공휴일 정보 없음", False)], "알약: 쉬는 날은 꺼진 것으로")
eq(b.weekdays({"2": ["0900", "2300"]}), [("월·수·목·금", None), ("화", ["0900", "2300"])], "평일 묶음")
# 전화번호: 걸 수 있는 꼴로 고르고, 걸 수 없는 것은 비운다
for raw, want in [
    ("02-555-0123", "02-555-0123"), ("0212345678", "02-1234-5678"), ("031)915-2275", "031-915-2275"), ("031 915 2275", "031-915-2275"),
    ("(063)535-7599", "063-535-7599"), ("031-385-7570~3", "031-385-7570"), ("031-8015-5105,7", "031-8015-5105"), ("051-123-4567/8", "051-123-4567"),
    ("050-71424-0368", "0507-1424-0368"), ("0505-123-4567", "0505-123-4567"), ("010-1234-5678", "010-1234-5678"), ("1588-0000", "1588-0000"),
    ("18998523", "1899-8523"), ("749-9000", ""), ("-229-1775", ""), ("02-", ""), ("053-5", ""), ("050-713-5774", ""), ("", ""), (None, ""),
]:
    eq(b.phone(raw), want, f"전화 {raw!r}")
eq(b.closes_late(WEEK), False, "저녁 7시까지는 밤늦게가 아니다")
eq(b.closes_late({"3": ["0900", "2200"]}), True, "밤 10시까지")
eq(b.closes_late({"3": ["1800", "0100"]}), True, "자정 넘김")
eq(b.closes_late({"7": ["0900", "2300"]}), False, "일요일만 늦게 여는 곳은 평일 밤 목록에 넣지 않는다")


def place(i, kind, name, sido, sgg, dong, hours=None, lat=37.5, lng=127.0, addr=None, tel="02-000-0000"):
    return {"id": i, "kind": kind, "name": name, "addr": addr or f"{sido} {sgg or ''} 어느로 {i} ({dong or ''})", "tel": tel, "sido": sido,
            "sigungu": sgg, "dong": dong, "lat": lat, "lng": lng, "hours": hours, "fetched_at": "2026-12-25T14:49:03.322315+00:00"}


for p, want in [
    (place(1, "pharmacy", "가", "서울특별시", "강남구", "역삼동"), ("서울특별시", "강남구", "", "역삼동")),
    (place(1, "pharmacy", "가", "경기도", "수원시 장안구", "정자동"), ("경기도", "수원시", "장안구", "정자동")),
    (place(1, "pharmacy", "가", "세종특별자치시", None, "나성동"), ("세종특별자치시", "", "", "나성동")),
    (place(1, "pharmacy", "가", "서울특별시", "강남구", "상가"), ("서울특별시", "강남구", "", "")),
    (place(1, "pharmacy", "가", "서울특별시", "중구", "충무로1가"), ("서울특별시", "중구", "", "충무로1가")),
    (place(1, "pharmacy", "가", "서울특별시", None, "역삼동"), None),
    (place(1, "pharmacy", "가", None, None, None), None),
    # 인천 2026년 개편: 옛 구 이름을 새 구로
    (place(1, "pharmacy", "가", "인천광역시", "서구", "마전동"), ("인천광역시", "검단구", "", "마전동")),
    (place(1, "pharmacy", "가", "인천광역시", "서구", "청라동"), ("인천광역시", "서해구", "", "청라동")),
    (place(1, "pharmacy", "가", "인천광역시", "서구", None, lat=37.60, lng=126.67), ("인천광역시", "검단구", "", "")),
    (place(1, "pharmacy", "가", "인천광역시", "서구", None, lat=37.53, lng=126.65), ("인천광역시", "서해구", "", "")),
    (place(1, "pharmacy", "가", "인천광역시", "서구", None, lat=None, lng=None), ("인천광역시", "서해구", "", "")),
    (place(1, "pharmacy", "가", "인천광역시", "중구", "운서동"), ("인천광역시", "영종구", "", "운서동")),
    (place(1, "pharmacy", "가", "인천광역시", "중구", None, lat=37.47, lng=126.63), ("인천광역시", "제물포구", "", "")),
    (place(1, "pharmacy", "가", "인천광역시", "중구", None, lat=37.49, lng=126.49), ("인천광역시", "영종구", "", "")),
    (place(1, "pharmacy", "가", "인천광역시", "동구", "금곡동"), ("인천광역시", "제물포구", "", "금곡동")),  # 검단에도 금곡동이 있다
    (place(1, "pharmacy", "가", "인천광역시", "남구", "주안동"), ("인천광역시", "미추홀구", "", "주안동")),
    (place(1, "pharmacy", "가", "인천광역시", "검단구", "마전동"), ("인천광역시", "검단구", "", "마전동")),
    (place(1, "pharmacy", "가", "대구광역시", "서구", "마전동"), ("대구광역시", "서구", "", "마전동")),  # 다른 시의 서구는 그대로
]:
    eq(b.locate(p), want, f"자리 {p['sido']} {p['sigungu']} {p['dong']}")

# ── 통째로 만들어 보기 ─────────────────────────────────────────────────────
ALL = {str(d): ["0900", "2300"] for d in range(1, 9)}
DAY = {str(d): ["0000", "2359"] for d in range(1, 9)}
P = [
    place(1, "pharmacy", "가나약국", "서울특별시", "강남구", "역삼동", {**WEEK, "6": ["0900", "1400"]}, 37.4979, 127.0276),
    place(2, "pharmacy", "늘열린약국", "서울특별시", "강남구", "역삼동", ALL, 37.4981, 127.0280),
    place(3, "pharmacy", '<b>&"종일"약국', "서울특별시", "강남구", "논현동", DAY, 37.5110, 127.0210),
    place(4, "hospital", "일요일의원", "서울특별시", "강남구", "역삼동", {**WEEK, "7": ["1000", "1500"]}, 37.4990, 127.0290),
    place(5, "emergency", "강남응급병원", "서울특별시", "강남구", "도곡동", None, 37.4900, 127.0400, tel="02-111-1119"),
    place(6, "hospital", "병원만있는동의원", "서울특별시", "강남구", "세곡동", WEEK),
    place(7, "pharmacy", "상가약국", "서울특별시", "강남구", "상가", WEEK),
    place(8, "pharmacy", "좌표없는약국", "서울특별시", "강남구", "역삼동", WEEK, None, None),
    *(place(10 + i, "pharmacy", f"정자{i}약국", "경기도", "수원시 장안구", "정자동", WEEK, 37.30, 127.00) for i in range(3)),
    place(15, "pharmacy", "영통약국", "경기도", "수원시 영통구", "영통동", ALL, 37.25, 127.07, tel="031-385-7570~3"),
    place(20, "pharmacy", "중동약국", "경기도", "부천시", "중동", WEEK, 37.50, 126.76),
    place(21, "pharmacy", "원미중동약국", "경기도", "부천시 원미구", "중동", WEEK, 37.50, 126.77),
    place(22, "pharmacy", "상동약국", "경기도", "부천시", "상동", WEEK, 37.50, 126.75),
    place(30, "pharmacy", "나성약국", "세종특별자치시", None, "나성동", ALL, 36.48, 127.26),
    place(31, "emergency", "세종응급병원", "세종특별자치시", None, "도담동", None, 36.51, 127.26),
    place(40, "pharmacy", "검단약국", "인천광역시", "서구", "마전동", WEEK, 37.60, 126.66),
    place(41, "pharmacy", "청라약국", "인천광역시", "서구", "청라동", WEEK, 37.53, 126.65),
    place(50, "pharmacy", "치평약국", "전남광주통합특별시", "서구", "치평동", WEEK, 35.15, 126.85),
    place(51, "pharmacy", "목포약국", "전남광주통합특별시", "목포시", "상동", WEEK, 34.80, 126.40),
    place(60, "pharmacy", "주소모름약국", None, None, None, WEEK),
]
HOL = [{"day": "2026-12-25", "name": "기독탄신일"}]
out = Path(tempfile.mkdtemp()) / "out"
SET = {"seo": {"naver": "nv123", "google": "gg456"}, "ads_txt": "google.com, pub-1, DIRECT, f08c47fec0942fa0", "ads": {"top": {"on": True}}}
got = b.build(P, HOL, out, SET, ("https://db.example", "anon-key"))
eq(got["no_area"], 1, "주소를 몰라 빠진 곳")
eq(got["gu"], 2, "구 쪽은 수원의 둘뿐(부천은 구를 적지 않은 약국이 많아 나누지 않는다)")

pages = {"/" + unquote(f.parent.relative_to(out).as_posix() + "/").lstrip("."): f.read_text(encoding="utf-8") for f in out.rglob("index.html")}
pages = {("/" if k == "//" else k): v for k, v in pages.items()}
admin = pages.pop("/admin/")
ok("noindex" in admin and "canonical" not in admin and "/admin.js" in admin and 'id="admin"' in admin, "관리자 쪽은 검색에서 빼고 admin.js 를 부른다")
ok("/admin/a/" in admin and "/admin.css" in admin and "/app.js" not in admin, "관리자 쪽은 /admin/a/ 의 자기 코드만 읽고 손님 쪽 app.js 는 읽지 않는다")
ok(not any("admin.js" in v or "admin.css" in v for v in pages.values()), "손님 쪽에는 관리자 코드가 없다")
ok(not list((out / "a").rglob("admin*")), "손님 쪽 코드 폴더(/a/)에 관리자 파일이 없다")
ok("#admin" not in next((out / "a").rglob("style.css")).read_text(encoding="utf-8"), "손님 쪽 style.css 에 관리자 모양이 없다")
ok('data-ad=' not in admin, "관리자 쪽에는 광고 자리가 없다")
want = {
    "/", "/about/", "/서울/", "/서울/강남구/", "/서울/강남구/역삼동/", "/서울/강남구/논현동/",
    "/경기/", "/경기/수원시/", "/경기/수원시/장안구/", "/경기/수원시/장안구/정자동/", "/경기/수원시/영통구/", "/경기/수원시/영통구/영통동/",
    "/경기/부천시/", "/경기/부천시/중동/", "/경기/부천시/상동/", "/세종/", "/세종/나성동/",
    "/인천/", "/인천/검단구/", "/인천/검단구/마전동/", "/인천/서해구/", "/인천/서해구/청라동/",
    "/전남광주/", "/전남광주/서구/", "/전남광주/서구/치평동/", "/전남광주/목포시/", "/전남광주/목포시/상동/",
}
eq(set(pages) - want, set(), "없어야 할 쪽(병원만 있는 동, 동 이름이 아닌 것)")
eq(want - set(pages), set(), "있어야 할 쪽")

# 쪽마다: 제목·설명·h1 하나, 제 주소가 canonical, 안쪽 링크가 모두 있는 파일을 가리킨다
titles = Counter()
for url, html in pages.items():
    title = re.findall(r"<title>(.*?)</title>", html)
    eq(len(title), 1, f"{url} 제목")
    titles[title[0]] += 1
    eq(len(re.findall(r"<h1[ >]", html)), 1, f"{url} h1 하나")
    ok(re.search(r'<meta name="description" content="[^"]{30,}">', html), f"{url} 설명")
    canon = re.findall(r'<link rel="canonical" href="([^"]+)">', html)
    eq([unquote(c) for c in canon], [b.SITE + url], f"{url} canonical")
    ok("None" not in html and "{" not in re.sub(r"<(script|style).*?</\1>", "", html, flags=re.S), f"{url} 덜 채운 글")
    eq(len(re.findall(r' id="today"', html)), 0 if url == "/about/" else 1, f"{url} 오늘 날짜 칸")
    eq(len(re.findall(r' id="near"', html)), 0 if url == "/about/" else 1, f"{url} 내 주변 단추")
    for href in re.findall(r'(?:href|src)="(/[^"]*)"', html):
        f = out / unquote(href.split("#")[0]).lstrip("/")
        ok(f.is_file() or (f / "index.html").is_file(), f"{url} 의 링크 {unquote(href)}")
eq([t for t, n in titles.items() if n > 1], [], "제목이 겹치는 쪽")

# 글로 적는 것(검색에 읽히는 것)
gn = pages["/서울/강남구/"]
ok("서울 강남구 약국·병원</h1>" in gn, "지역 쪽 h1")
ok("서울 강남구 응급실 1곳" in gn and "02-111-1119</a>" in gn and 'href="tel:021111119"' in gn, "응급실과 전화")
ok('<section id="finder" data-area' in gn and 'aria-busy="true"><li class="place skel">' in gn, "지역 쪽은 받는 동안 빈 카드를 보인다")
ok(re.search(r'<a href="#sun"><svg class="i"[^>]*><use href="/a/[0-9a-f]{12}/icons\.svg#sun"/></svg>일요일 <b>2</b></a>', gn) and '<h2 id="sun">' in gn, "쪽 머리의 알약이 그 목록으로 건너뛴다")
ok('aria-current="page">강남구</a>' in gn and '<a href="/">홈</a>' in gn, "현재 위치")
ok("일요일에 여는 약국 2곳" in gn and "공휴일에 여는 약국 2곳" in gn, "일요일·공휴일 약국 수")
ok("밤늦게 여는 약국(밤 10시 이후) 2곳" in gn, "밤늦게 여는 약국")
ok("일요일에 진료하는 병원·의원 1곳" in gn and "공휴일에 진료하는" not in gn, "병의원은 있는 것만")
ok("&lt;b&gt;&amp;&quot;종일&quot;약국" in gn and '<b>&"종일' not in gn, "이름의 특수문자")
ok('<span>일 24시간</span>' in gn, "종일 여는 곳")
ok('data-area="서울/강남구" data-gu=""' in gn, "자료 주소")
ok('<option value="역삼동">역삼동</option>' in gn and "상가" not in re.findall(r"<select id=\"dong\".*?</select>", gn, re.S)[0], "동네 고르기")
ys = pages["/서울/강남구/역삼동/"]
ok("서울 강남구 역삼동 약국 3곳 영업시간" in ys, "동네 쪽 약국 수(좌표 없는 곳도 센다)")
ok('<span>평일 09:00–19:00</span> <span>토 09:00–14:00</span> <span class="off">일 쉼</span> <span class="off">공휴일 정보 없음</span>' in ys, "요일별 영업시간")
ok("병원·의원 1곳" in ys and "일요일의원" in ys, "동네 쪽 병의원")
ok('<option value="역삼동" selected>' in ys, "동네가 골라져 있다")
ok('"@type":"BreadcrumbList"' in ys and '"name":"역삼동"' in ys, "현재 위치 구조화 자료")
jj = pages["/경기/수원시/장안구/정자동/"]
ok('data-area="경기/수원시" data-gu="장안구"' in jj and '<option value="장안구|정자동" selected>정자동</option>' in jj, "구가 있는 시의 동네")
ok("수원시 장안구 정자동 약국 3곳" in jj, "구가 있는 시의 동네 이름")
sw = pages["/경기/수원시/"]
ok('<option value="영통구|영통동">영통동 (영통구)</option>' in sw and "구별로 보기" in sw, "구가 있는 시")
bc = pages["/경기/부천시/중동/"]
ok('data-area="경기/부천시" data-gu=""' in bc and "경기 부천시 중동 약국 2곳" in bc, "구를 나누지 않는 시는 구를 적은 곳도 한 동네로")
ok("세종 약국·병원</h1>" in pages["/세종/"] and 'data-area="세종"' in pages["/세종/"] and "세종 응급실 1곳" in pages["/세종/"], "세종은 시·도 쪽이 지역 쪽")
ok("광주 서구 약국·병원</h1>" in pages["/전남광주/서구/"] and "전남 목포시 약국·병원</h1>" in pages["/전남광주/목포시/"], "광주·전남 이름")
ok("<b>광주 서구</b><span>" in pages["/전남광주/"] and "<b>목포시</b><span>" in pages["/전남광주/"], "광주의 구는 목록에서 '광주 서구'")
home = pages["/"]
ok('"@type":"WebSite"' in home and f'"name":"{b.NAME}"' in home and '"@type":"FAQPage"' in home, "첫 화면 구조화 자료")
ok('<section id="finder" class="idle"' in home and "skel" not in home, "첫 화면은 위치를 받기 전에 고르는 칸을 숨긴다")
ok(all(f'data-go="{go}"' in home for go in ("p,now", "p,late", "p,sun", "p,hol", "h,now", "e,now")), "바로 찾기 단추")
ok(re.search(r'<img class="hero-art" src="/a/[0-9a-f]{12}/hero\.svg" width="220" height="170" alt="[^"]+"', home), "첫 화면 그림(자리를 미리 잡고 무슨 그림인지 적는다)")
ok('"publisher"' in home and '"Organization"' in home and 'og:image:alt' in home, "운영 주체(Organization)와 공유 그림 설명")
for path, html in pages.items():
    for img in re.findall(r"<img [^>]*>", html):
        ok(' alt="' in img, f"그림마다 alt 가 있다 {path}")
dong_ld = [json.loads(x) for x in re.findall(r'<script type="application/ld\+json">(.*?)</script>', pages["/서울/강남구/역삼동/"])]
items = [x for x in dong_ld if x.get("@type") == "ItemList"]
ok(items and items[0]["itemListElement"][0]["item"]["@type"] == "Pharmacy", "동네 쪽에 약국 목록 스키마(Pharmacy)")
ph0 = items[0]["itemListElement"][0]["item"]
ok("address" in ph0 and "openingHoursSpecification" in ph0, "약국 스키마에 주소·영업시간")
ok('alt="서울 강남구 역삼동 약국·병원 위치를 표시한 지도 그림"' in pages["/서울/강남구/역삼동/"] or 'class="head-art"' in pages["/서울/강남구/역삼동/"], "지역 쪽 지도 그림")
ok('<h3 class="r-name">' in pages["/서울/강남구/역삼동/"], "목록의 곳 이름은 제목(h3)")
eq(re.sub(r"<[^>]+>", "", re.findall(r"<h1[^>]*>(.*?)</h1>", home)[0]), f"{b.NAME} {b.TAGLINE}", "첫 화면 h1 에 이름과 찾는 말")
sw_tel = pages["/경기/수원시/영통구/영통동/"]
ok('href="tel:0313857570"' in sw_tel and "031-385-7570</a>" in sw_tel and "~3" not in sw_tel, "여러 회선을 적은 번호는 첫 번호로 건다")
eq(b.fold(["<li>x</li>"] * 9, 6, "rows").count("<details"), 0, "두세 개 남은 것은 접지 않는다")
ok("나머지 4곳 더 보기" in b.fold(["<li>x</li>"] * 10, 6, "rows"), "긴 목록은 접는다")
eq(b.fold(["<li>x</li>"] * 10, 6, "rows").count("<li>"), 10, "접어도 글은 모두 있다")
ok("noindex" in (out / "404.html").read_text(encoding="utf-8") and "canonical" not in (out / "404.html").read_text(encoding="utf-8"), "404 는 검색에서 뺀다")

# 광고 자리·검색 확인·DB 주소
ok(home.count('data-ad="top"') == 1 and 'data-ad="mid"' in home and 'data-ad="bottom"' in home, "첫 화면 광고 자리")
ok(all('<aside class="ad" data-ad="bottom" aria-label="광고" hidden></aside>' in h for h in pages.values()), "모든 쪽 맨 아래 광고 자리(채우기 전에는 숨김)")
ok('data-ad="top"' in gn and 'data-ad="mid"' in gn and 'data-ad="mid"' in ys, "지역·동네 쪽 광고 자리")
ok(all('<meta name="naver-site-verification" content="nv123">' in h and '<meta name="google-site-verification" content="gg456">' in h for h in pages.values()), "검색엔진 확인 토큰")
ok("msvalidate.01" in home and sum("msvalidate.01" in h for h in pages.values()) == 1, "빙 소유확인 태그는 첫 화면에만 있다")
ok('<meta name="yakguk-db" content="https://db.example|anon-key">' in home, "광고 설정을 읽을 DB 주소")
eq((out / "ads.txt").read_text(encoding="utf-8"), "google.com, pub-1, DIRECT, f08c47fec0942fa0\n", "ads.txt")
ok("/admin/" not in (out / "sitemap.xml").read_text(encoding="utf-8"), "관리자 쪽은 사이트맵에 없다")

# 화면이 부르는 자료
load = lambda path: json.loads((out / path).read_text(encoding="utf-8"))
area = load("data/area/서울/강남구-p.json")
eq(sorted(r[0] for r in area), ["e", "p", "p", "p", "p", "p"], "지역 자료: 약국과 응급실")
ok(all(len(r) == 9 for r in area), "한 줄은 아홉 칸")
eq(next(r for r in area if r[1] == "가나약국")[4:], ["", "역삼동", 37.4979, 127.0276, "0900-1900|0900-1900|0900-1900|0900-1900|0900-1900|0900-1400||"], "한 줄의 뒤쪽 칸")
eq(next(r for r in area if r[1] == "상가약국")[5], "", "동 이름이 아닌 것은 비운다")
eq([r[1] for r in load("data/area/서울/강남구-h.json")], ["병원만있는동의원", "일요일의원"], "지역 자료: 병의원")
eq({r[4] for r in load("data/area/경기/수원시-p.json")}, {"장안구", "영통구"}, "구가 있는 시는 구를 적는다")
eq(next(r for r in load("data/area/경기/수원시-p.json") if r[1] == "영통약국")[3], "031-385-7570", "화면 자료의 전화도 고른 번호")
eq({r[4] for r in load("data/area/경기/부천시-p.json")}, {""}, "구를 나누지 않는 시는 구를 비운다")
ok(not (out / "data/area/경기/수원시/장안구-p.json").exists(), "구 쪽은 시의 자료를 같이 쓴다")
tiles = load("data/tiles-p.json")
ok("749_2540" in tiles and all(re.fullmatch(r"\d+_\d+", k) for k in tiles), "칸 목록")
eq(sorted(r[1] for r in load("data/p/749_2540.json")), ["가나약국", "늘열린약국"], "칸 자료(약국만, 좌표 있는 것만)")
eq(load("data/tiles-h.json"), ["749_2540", "750_2540"], "병의원 칸")
eq(sorted(r[1] for r in load("data/e.json")), ["강남응급병원", "세종응급병원"], "응급실은 전국 한 파일")
eq(load("data/holidays.json"), {"2026-12-25": "기독탄신일"}, "공휴일")

# 사이트맵·robots
sm = (out / "sitemap.xml").read_text(encoding="utf-8")
eq({unquote(u) for u in re.findall(r"<loc>(.*?)</loc>", sm)}, {b.SITE + u for u in pages}, "사이트맵은 쪽 전부, 404 는 빼고")
ok("<lastmod>2026-12-25</lastmod>" in sm, "사이트맵 날짜는 자료를 받은 날(한국 시각)")
rb = (out / "robots.txt").read_text(encoding="utf-8")
ok("Disallow: /admin/" in rb and rb.count("Disallow") == 1 and f"Sitemap: {b.SITE}/sitemap.xml" in rb, "robots 는 관리자 쪽만 막는다(검색엔진이 목록 자료를 읽어야 화면을 그린다)")
ok(all((out / f).is_file() for f in ("favicon.ico", "icon.svg", "apple-touch-icon.png", "og.png")), "아이콘·공유 그림")

# 다시 만들면 깨끗이 갈아엎되, 제가 만들지 않은 폴더는 지우지 않는다
b.build(P[:3], HOL, out)
ok(not (out / "경기").exists(), "다시 만들면 옛 쪽이 남지 않는다")
ok(not (out / "ads.txt").exists() and "site-verification" not in (out / "index.html").read_text(encoding="utf-8"), "설정이 없으면 ads.txt·확인 토큰도 없다")
other = Path(tempfile.mkdtemp())
(other / "남의파일.txt").write_text("x", encoding="utf-8")
try:
    b.build(P, HOL, other)
    ok(False, "남의 폴더를 지우면 안 된다")
except SystemExit:
    ok((other / "남의파일.txt").exists(), "남의 폴더는 그대로")

print("yakguk 사이트 만들기: " + ("모두 통과" if bad == 0 else f"{bad}건 실패"))
sys.exit(1 if bad else 0)
