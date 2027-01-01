"""stats.py · pages.py 시험. 지어낸 단지 몇 곳으로 사이트를 통째로 만들어 본다. 네트워크·DB 없이 돈다."""
import datetime as dt
import json
import re
import sys
from html import unescape
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).parent))
import pages  # noqa: E402
import stats  # noqa: E402
from stats import Rent, Sale  # noqa: E402

fails = 0


def ok(cond, name):
    global fails
    if not cond:
        fails += 1
        print("실패:", name)


TODAY = dt.date(2026, 12, 26)
P = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))["params"]
P["rest"] = json.loads(re.search(r"\('rest', '[\d-]+', '(\{.*\})',", (Path(__file__).parent / "003_params_rest.sql").read_text(encoding="utf-8")).group(1))
P["loans"] = json.loads(re.search(r"\('loans', '[\d-]+', '(\{.*\})',", (Path(__file__).parent / "002_params.sql").read_text(encoding="utf-8")).group(1))
day = lambda n: TODAY - dt.timedelta(days=n)

# ── stats ──
ok(stats.months_back(dt.date(2027, 1, 5), 3) == ["2026-11", "2026-12", "2027-01"], "해를 넘는 달")
s3 = [Sale(84.9, 5, day(10 * i + 1), 10_0000_0000 + i * 1_0000_0000, False, False, 1) for i in range(3)]
got, months = stats.pick(s3, TODAY)
ok(len(got) == 3 and months == 3, "석 달에 3건이면 석 달")
ok(stats.pick(s3[:2] + [s3[2]._replace(day=day(150))], TODAY)[1] == 6, "모자라면 여섯 달로 넓힌다")
ok(stats.price_stat(s3, TODAY, lambda r: r.price)["v"] == 11_0000_0000, "중앙값")
sp = stats.split(s3 + [s3[0]._replace(cancelled=True), s3[0]._replace(direct=True)],
                 [Rent(84.9, 3, day(5), 6_0000_0000, 0, True, 1), Rent(84.2, 3, day(5), 6_0000_0000, 0, False, 1),
                  Rent(84.9, 3, day(5), 1_0000_0000, 200_0000, False, 1)])
ok(len(sp[84]["s"]) == 3 and len(sp[84]["j"]) == 1 and len(sp[84]["w"]) == 1, "해제·직거래·갱신은 시세에서 뺀다")
w3 = [Rent(84.9, 3, day(5 + i), 1_0000_0000, 200_0000, False, 1) for i in range(3)]
ok(abs(stats.conv_rate(6_0000_0000, w3) - 0.048) < 1e-9 and stats.conv_rate(6_0000_0000, w3[:2]) is None, "전월세전환율은 3건부터")
ok(stats.wolse_stat(w3 + [Rent(84.9, 3, day(9), 2_0000_0000, 160_0000, False, 1)], TODAY, 0.048)["monthly"] == 200_0000, "월세를 같은 보증금으로 옮긴다")

# ── 지어낸 자료 ──
def deals(price, jeonse, n=4, units=1):
    sales = [Sale(84.9, 5 + i, day(7 * i + 3), price + i * 1000_0000, False, False, units) for i in range(n)]
    rents = [Rent(84.9, 2 + i, day(6 * i + 2), jeonse, 0, False, 1) for i in range(n)]
    rents += [Rent(84.9, 2 + i, day(6 * i + 4), 1_0000_0000, 250_0000, False, 1) for i in range(n)]
    return sales, rents


GU = {"11680": ("서울", "강남구"), "11440": ("서울", "마포구"), "11140": ("서울", "중구"),
      "41190": ("경기", "부천시"), "41192": ("경기", "부천시"), "41117": ("경기", "수원시 영통구"), "28110": ("인천", "중구")}
comp = [
    {"id": 1, "apt_seq": "11680-1", "name": "은마", "sigungu_code": "11680", "dong": "대치동", "jibun": "316", "build_year": 1979},
    {"id": 2, "apt_seq": "11680-2", "name": "래미안<b>&'\"", "sigungu_code": "11680", "dong": "대치동", "jibun": "1", "build_year": 2015},
    {"id": 3, "apt_seq": "11680-3", "name": "은마", "sigungu_code": "11680", "dong": "대치동", "jibun": "999", "build_year": None},
    {"id": 4, "apt_seq": "11440-4", "name": "한 건뿐", "sigungu_code": "11440", "dong": "아현동", "jibun": "7", "build_year": 2001},
    {"id": 5, "apt_seq": "11440-5", "name": "마포자이", "sigungu_code": "11440", "dong": "아현동", "jibun": "8", "build_year": 2010},
    {"id": 6, "apt_seq": "99999-6", "name": "서울 밖", "sigungu_code": "99999", "dong": "어디동", "jibun": "", "build_year": None},
    {"id": 7, "apt_seq": "11140-7", "name": "남산타운", "sigungu_code": "11140", "dong": "신당동", "jibun": "1", "build_year": 2002},
    {"id": 8, "apt_seq": "28110-8", "name": "남산타운", "sigungu_code": "28110", "dong": "신당동", "jibun": "1", "build_year": 2002},
    {"id": 9, "apt_seq": "41190-9", "name": "옛 코드", "sigungu_code": "41190", "dong": "중동", "jibun": "1", "build_year": 1994},
    {"id": 10, "apt_seq": "41192-10", "name": "새 코드", "sigungu_code": "41192", "dong": "중동", "jibun": "2", "build_year": 1995},
    {"id": 11, "apt_seq": "41117-11", "name": "영통자이", "sigungu_code": "41117", "dong": "영통동", "jibun": "3", "build_year": 2005},
]
SUPPORT = [{"who": "youth", "kind": "jeonse", "sido": "경기도", "n": 29}, {"who": "youth", "kind": "jeonse", "sido": None, "n": 5},
           {"who": "youth", "kind": "wolse", "sido": "부산광역시", "n": 3}]
data = {1: deals(25_0000_0000, 9_0000_0000), 2: deals(30_0000_0000, 12_0000_0000), 3: deals(26_0000_0000, 9_5000_0000),
        4: ([Sale(59.9, 3, day(30), 8_0000_0000, False, False, 1)], []), 5: deals(15_0000_0000, 13_0000_0000), 6: deals(1, 1),
        7: deals(14_0000_0000, 7_0000_0000), 8: deals(4_0000_0000, 2_5000_0000), 9: deals(6_0000_0000, 3_0000_0000),
        10: deals(7_0000_0000, 3_5000_0000), 11: deals(8_0000_0000, 4_0000_0000)}
out = {path: (text, info) for path, text, info in pages.render_all(comp, data, P, GU, TODAY, SUPPORT)}
html = {k: v for k, v in out.items() if k.endswith(".html")}

ok({"index.html", "404.html", "search.json", "match.json", "서울/index.html", "서울/강남구/index.html", "서울/강남구/대치동/index.html",
    "apt/11680-1/index.html", "전세가율/index.html", "전월세전환율-계산기/index.html", "계산-방법/index.html", "조건-검색/index.html",
    "주거-지원/index.html", "경기/index.html", "인천/index.html", "인천/중구/index.html", "서울/중구/신당동/index.html", "인천/중구/신당동/index.html",
    "경기/부천시/중동/index.html", "경기/수원시-영통구/영통동/index.html"} <= set(out), "쪽이 모두 나온다")
ok("옛 코드" in out["경기/부천시/중동/index.html"][0] and "새 코드" in out["경기/부천시/중동/index.html"][0], "이름이 같은 코드는 한 지역이다")
ok("인천 중구 아파트 실거래가" in out["인천/중구/index.html"][0] and "(인천 중구 신당동)" in out["apt/28110-8/index.html"][0], "인천은 제목에 시 이름을 단다")
sup = out["주거-지원/index.html"][0]
ok("housing/jeonse/youth/%EA%B2%BD%EA%B8%B0%EB%8F%84" in sup and "<b>29건</b>" in sup and "<b>5건</b>" in sup and "부산" not in sup, "지원사업 건수와 나라지원 고리")
ok("청년 전용 버팀목" in sup and "nhuf.molit.go.kr" in sup and "2026년 12월 26일에 확인" in sup, "대출 출처와 확인한 날")
ok('<option value="인천 중구">' in out["조건-검색/index.html"][0] and ["28110-8", "남산타운", "인천 중구", "신당동"] in json.loads(out["search.json"][0]), "집 찾기의 지역")
from jip_deals import SIDOS  # noqa: E402
ok(set(SIDOS) == set(pages.KOREA) == set(pages.FULL) == set(pages.UNIT) and len(set(pages.KOREA.values())) == 17, "시·도 17곳")
for sido, codes in SIDOS.items():
    if sido == "세종":
        continue  # 나눌 구가 없다
    grid = pages.GRID[sido]
    ok(set(grid) == set(codes.values()), f"{sido} 약도에 모든 지역이 있다 {set(grid) ^ set(codes.values())}")
    spots = list(grid.values()) + [(r, c + i) for _, r, c, n in pages.HOLES.get(sido, ()) for i in range(n)]
    ok(len(set(spots)) == len(spots), f"{sido} 약도의 자리가 겹치지 않는다")
ok('class="tilemap c7"' in out["경기/index.html"][0] and re.search(r"<b>영통</b><span>8[.\d]*억</span>",  out["경기/index.html"][0]), "경기 약도")
ok('class="locator"' in out["경기/수원시-영통구/index.html"][0] and "경기에서 수원시 영통구의 자리" in out["경기/수원시-영통구/index.html"][0], "시·군·구 쪽의 작은 약도")
ok("서울·경기·인천 아파트 10곳" in out["index.html"][0], "첫 화면의 지역과 단지 수")
ok("apt/99999-6/index.html" not in out, "서울 밖 단지는 만들지 않는다")
ok(len(json.loads(out["search.json"][0])) == 10 and len(json.loads(out["match.json"][0])) == 10, "찾기 자료")

ok(pages.name_key("신명 아파트") == "신명" and pages.name_key("아파트") == "아파트", "이름 끝의 아파트는 떼고 견준다")
twin = out["apt/11140-7/index.html"][0]
ok('id="same"' in twin and "/apt/28110-8/" in twin and "인천 중구 신당동" in twin and 'id="same"' not in out["apt/11440-5/index.html"][0], "이름이 같은 다른 아파트")

# ── 제목과 이름 ──
ok([pages.full_name(x) for x in ("신명", "신명아파트", "현대(1차)", "한신빌라")] == ["신명아파트", "신명아파트", "현대(1차) 아파트", "한신빌라"], "찾을 때 쓰는 이름")
ok("<title>마포자이아파트 실거래가·시세 (마포구 아현동) 매매·전세·월세 부동산 | 내집셈</title>" in out["apt/11440-5/index.html"][0], "아파트 쪽 제목")
# ── 같은 평수 주변 아파트 ──
near = out["apt/11680-1/index.html"][0].split('id="near"')[1].split("</section>")[0]
ok("/apt/11680-2/" in near and "/apt/11680-3/" in near and "/apt/11680-1/" not in near.split("more gos")[0] and 'id="near-84"' in near, "같은 평수 주변 아파트")
ok("#a=11680-1,11680-" in near, "주변 아파트와 나란히 비교")
ok("2026년 12월 26일에 확인한" in out["apt/11680-1/index.html"][0] and "마지막 계약 2026.12.23" in out["apt/11680-1/index.html"][0], "시세를 확인한 날과 마지막 계약일")
# ── 전세가율 80% 이상 ──
hot = out["전세가율-80-이상-아파트/index.html"][0]
ok("서울/마포구" not in hot and "마포자이아파트" in hot and "은마" not in hot and "전세가율-80-이상-아파트/서울/index.html" in out and "전세가율-80-이상-아파트/경기/index.html" not in out, "전세가율이 높은 아파트만 모은다")
ok('class="alert"' in out["apt/11440-5/index.html"][0] and 'class="alert"' not in out["apt/11680-1/index.html"][0] and 'class="risk">마포자이' in out["서울/마포구/index.html"][0], "붉은 표시")

# ── 전국 ──
far = [{**comp[0], "id": 21, "apt_seq": "26350-1", "name": "해운대자이", "sigungu_code": "26350", "dong": "우동"},
       {**comp[0], "id": 22, "apt_seq": "12270-1", "name": "봉선제일", "sigungu_code": "12270", "dong": "봉선동"},
       {**comp[0], "id": 23, "apt_seq": "12130-1", "name": "여수엑스포", "sigungu_code": "12130", "dong": "웅천동"},
       {**comp[0], "id": 24, "apt_seq": "36110-1", "name": "새뜸마을", "sigungu_code": "36110", "dong": "새롬동"}]
from jip_deals import REGIONS  # noqa: E402
wide = {path: text for path, text, _ in pages.render_all(comp[:1] + far, {1: data[1], **{c["id"]: deals(9_0000_0000, 4_0000_0000) for c in far}}, P, REGIONS, TODAY,
                                                         [{"who": "youth", "kind": "jeonse", "sido": "전남광주통합특별시", "n": 7}])}
ok("전국 아파트 5곳" in wide["index.html"] and "전국 아파트값 한눈에" in wide["index.html"] and "%EB%B6%80%EC%82%B0/" in wide["index.html"], "첫 화면의 전국 약도")
ok('"rest":1' in unescape(wide["apt/26350-1/index.html"]).replace(" ", "") and '"rest"' not in unescape(wide["apt/11680-1/index.html"]), "지방 아파트는 지방 대출 기준")
ok("지방·무주택 기준" not in wide["apt/11680-1/index.html"] and "한도 넘음" not in wide["apt/26350-1/index.html"], "지방은 6억 한도가 없다")
ok("(광주 남구 봉선동)" in wide["apt/12270-1/index.html"] and "(여수시 웅천동)" in wide["apt/12130-1/index.html"], "광역시는 제목에 시 이름을 단다")
ok(wide["주거-지원/index.html"].count("광주·전남 <b>7건</b>") == 1, "광주와 전남의 사업은 한 번만 적는다")
ok("지방 0.8억" in wide["주거-지원/index.html"] or "지방 8,000만" in wide["주거-지원/index.html"], "정책대출의 지방 한도")
ok("구·군을 고르면" in wide["부산/index.html"] and "지역을 고르면" in wide["세종/index.html"] and ">구를 고르면" in wide["서울/index.html"].replace("\n", ""), "지역 이름 뒤의 조사")
ok("전국 아파트 전세가율" in wide["전세가율/index.html"] and 'id="부산"' in wide["전세가율/index.html"] and "세종/세종시/새롬동/index.html" in wide, "전국 전세가율과 세종")
far_p = pages.local(P, "부산")
ok([x["id"] for x in far_p["loans"]["items"]] == [x["id"] for x in P["loans"]["items"]] and far_p["mortgage"]["ltv"] == 0.7 and pages.local(P, "경기") is P, "지방 기준값의 모양")

SITE_DIR = Path(__file__).parent / "site"
icons = set(re.findall(r'<symbol id="(\w+)"', (SITE_DIR / "icons.svg").read_text(encoding="utf-8")))
app_icons = set(re.findall(r'": "(\w+)"', re.search(r"const ICON = \{(.*?)\};", (SITE_DIR / "app.js").read_text(encoding="utf-8"), re.S).group(1)))
ok(set(pages.ICON.values()) <= icons and app_icons <= icons, "부르는 아이콘이 모두 icons.svg 에 있다")
ok(all((SITE_DIR / "img" / f"{n}.svg").exists() and (SITE_DIR / f"{og}.png").exists() and len(alt) >= 15 for n, alt, og in pages.PICS.values()), "쪽 그림과 공유 그림이 있고 대신 읽을 말이 있다")

VOID = {"meta", "link", "img", "input", "br", "hr"}


class Check(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.bad, self.h1, self.links, self.json, self.ids, self.heads = [], [], 0, [], [], [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "h1":
            self.h1 += 1
        if tag in ("h2", "h3"):
            self.heads.append(int(tag[1]))
        if tag == "img" and not (a.get("alt") and a.get("width") and a.get("height") and (SITE_DIR / a["src"].lstrip("/")).exists()):
            self.bad.append("img " + a.get("src", ""))
        if tag == "th" and "scope" not in a:
            self.bad.append("th 에 scope 가 없다")
        if a.get("id"):
            self.ids.append(a["id"])
        if tag == "a" and a.get("href", "").startswith("/"):
            self.links.append(a["href"])
        self.json += [v for k, v in attrs if k in ("data-apt", "data-home", "data-line")]
        if tag not in VOID:
            self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if not self.stack or self.stack.pop() != tag:
            self.bad.append(tag)


known = {"/" + k[: -len("index.html")] for k in html if k.endswith("index.html")}
titles = []
for path, (text, info) in html.items():
    c = Check()
    c.feed(text)
    ok(not c.bad and not c.stack, f"{path}: 태그 짝이 맞는다 {c.bad[:3]}")
    ok(c.h1 == 1, f"{path}: h1 은 하나")
    ok(len(set(c.ids)) == len(c.ids), f"{path}: id 가 겹치지 않는다")
    ok(not c.heads or c.heads[0] == 2, f"{path}: 제목은 h1 다음이 h2")
    title = re.search(r"<title>(.*?)</title>", text).group(1)
    titles.append(title)
    ok((title.startswith("내집셈 - ") if path == "index.html" else title.endswith("| 내집셈")) and re.search(r'name="description" content="[^"]{10,}"', text), f"{path}: 제목·설명")
    for v in c.json:
        json.loads(v)
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text):
        g = json.loads(block)["@graph"]
        me = next(n for n in g if n.get("@id", "").endswith("#page"))
        ok(me["name"] and me["description"] and re.fullmatch(r"\d{4}-\d\d-\d\d", me["dateModified"]) and any(n["@type"] == "WebSite" for n in g), f"{path}: 스키마")
        ok(path == "index.html" or any(n["@type"] == "BreadcrumbList" for n in g), f"{path}: 경로 스키마")
    ok(("application/ld+json" in text) == (path not in ("404.html", "admin/index.html")), f"{path}: 스키마가 있어야 할 쪽에 있다")
    for h in c.links:
        ok(unquote(h).split("#")[0] in known, f"{path}: 끊긴 고리 {unquote(h)}")
    if path.endswith("index.html"):
        canon = re.search(r'rel="canonical" href="(.*?)"', text).group(1)
        ok(unquote(canon) == pages.SITE + "/" + path[: -len("index.html")] and "%" in canon or path == "index.html" or path.startswith(("apt/", "admin/")), f"{path}: canonical")
    ok(("noindex" in text[:1500]) == (not info["index"]), f"{path}: noindex 는 정보와 같다")
ok(not out["admin/index.html"][1]["index"] and all("/admin/" not in t.split("<body", 1)[1] for t, _ in html.values()), "관리자 쪽은 검색에 없고 고리도 없다")
adm = out["admin/index.html"][0]
ok(not any(x in adm for x in ("<header", "<footer", "<nav", "/style.css", "/app.js", "/visit.js")), "관리자 쪽에는 손님 쪽 머리말·메뉴·꼬리말이 없다")
ok(len(set(titles)) == len(titles), "제목이 겹치지 않는다(같은 이름의 단지는 지번을 단다)")

ok(not out["apt/11440-4/index.html"][1]["index"] and out["apt/11680-1/index.html"][1]["index"], "거래가 3건 안 되는 단지는 검색에 내놓지 않는다")
bad = out["apt/11680-2/index.html"][0]
ok("<h1>래미안&lt;b&gt;&amp;" in bad and "<h1>래미안<b>" not in bad, "이름은 escape 한다")
ok("높은 편이에요" in out["apt/11440-5/index.html"][0] and "/icons.svg#warn" in out["서울/마포구/index.html"][0], "전세가율이 높으면 조심 표시")
ok("가장 덜 들어요" in out["apt/11680-1/index.html"][0] and 'id="calc"' in out["index.html"][0], "계산 결과가 HTML 에 들어 있다")

urls = [(k[: -len("index.html")].rstrip("/"), i["lastmod"]) for k, (_, i) in html.items() if k.endswith("index.html") and i["index"]]
locs = [x.text for x in ElementTree.fromstring(pages.sitemap(urls)).iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
ok(pages.SITE + "/" in locs and all("apt/11440-4" not in x for x in locs) and all(x.isascii() for x in locs), "사이트맵")

ok(pages.money(12_3000_0000) == "12억 3,000만" and pages.won(0) == "0원" and pages.eok(27_5000_0000) == "27.5억" and pages.eok(8000_0000) == "8,000만", "돈 글자")
ok(pages.href("서울/강남구") == "/%EC%84%9C%EC%9A%B8/%EA%B0%95%EB%82%A8%EA%B5%AC/" and pages.href("") == "/", "주소")

apt = json.loads(re.search(r'ld\+json">(.*?)</script>', out["apt/11680-1/index.html"][0]).group(1))["@graph"]
ok(apt[1]["about"]["@type"] == "ApartmentComplex" and apt[1]["about"]["address"]["streetAddress"] == "대치동 316", "아파트 스키마의 주소")
faq = next(x for x in json.loads(re.search(r'ld\+json">(.*?)</script>', out["index.html"][0]).group(1))["@graph"][1]["mainEntity"] if x["@type"] == "FAQPage")
ok(all(q["name"] in out["index.html"][0] and q["acceptedAnswer"]["text"] in out["index.html"][0] for q in faq["mainEntity"]), "묻고 답하기 스키마는 쪽에 보이는 글과 같다")
ok("canonical" not in out["404.html"][0] and "map.kakao.com" in out["apt/11680-1/index.html"][0] and "map.naver.com" in out["apt/11680-1/index.html"][0], "404 에는 canonical 이 없고 아파트 쪽에는 지도가 있다")
ok("image:loc" in pages.sitemap(urls), "사이트맵의 그림")
ok([p for p, v in out.items() if "naver-site-verification" in str(v[0])] == ["index.html"], "네이버 소유확인 태그는 첫 화면에만 있다")
ok([p for p, v in out.items() if "msvalidate.01" in str(v[0])] == ["index.html"], "빙 소유확인 태그는 첫 화면에만 있다")

print("pages: 실패", fails)
sys.exit(1 if fails else 0)
