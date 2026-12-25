"""stats.py · pages.py 시험. 지어낸 단지 몇 곳으로 사이트를 통째로 만들어 본다. 네트워크·DB 없이 돈다."""
import datetime as dt
import json
import re
import sys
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


GU = {"11680": "강남구", "11440": "마포구"}
comp = [
    {"id": 1, "apt_seq": "11680-1", "name": "은마", "sigungu_code": "11680", "dong": "대치동", "jibun": "316", "build_year": 1979},
    {"id": 2, "apt_seq": "11680-2", "name": "래미안<b>&'\"", "sigungu_code": "11680", "dong": "대치동", "jibun": "1", "build_year": 2015},
    {"id": 3, "apt_seq": "11680-3", "name": "은마", "sigungu_code": "11680", "dong": "대치동", "jibun": "999", "build_year": None},
    {"id": 4, "apt_seq": "11440-4", "name": "한 건뿐", "sigungu_code": "11440", "dong": "아현동", "jibun": "7", "build_year": 2001},
    {"id": 5, "apt_seq": "11440-5", "name": "마포자이", "sigungu_code": "11440", "dong": "아현동", "jibun": "8", "build_year": 2010},
    {"id": 6, "apt_seq": "99999-6", "name": "서울 밖", "sigungu_code": "99999", "dong": "어디동", "jibun": "", "build_year": None},
]
data = {1: deals(25_0000_0000, 9_0000_0000), 2: deals(30_0000_0000, 12_0000_0000), 3: deals(26_0000_0000, 9_5000_0000),
        4: ([Sale(59.9, 3, day(30), 8_0000_0000, False, False, 1)], []), 5: deals(15_0000_0000, 13_0000_0000), 6: deals(1, 1)}
out = {path: (text, info) for path, text, info in pages.render_all(comp, data, P, GU, TODAY)}
html = {k: v for k, v in out.items() if k.endswith(".html")}

ok({"index.html", "404.html", "search.json", "match.json", "서울/index.html", "서울/강남구/index.html", "서울/강남구/대치동/index.html",
    "apt/11680-1/index.html", "전세가율/index.html", "전월세전환율-계산기/index.html", "계산-방법/index.html", "조건-검색/index.html"} <= set(out), "쪽이 모두 나온다")
ok("apt/99999-6/index.html" not in out, "서울 밖 단지는 만들지 않는다")
ok(len(json.loads(out["search.json"][0])) == 5 and len(json.loads(out["match.json"][0])) == 5, "찾기 자료")

VOID = {"meta", "link", "img", "input", "br", "hr"}


class Check(HTMLParser):
    def __init__(self):
        super().__init__()
        self.stack, self.bad, self.h1, self.links, self.json = [], [], 0, [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "h1":
            self.h1 += 1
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
    title = re.search(r"<title>(.*?)</title>", text).group(1)
    titles.append(title)
    ok(title.endswith("| 내집셈") and re.search(r'name="description" content="[^"]{10,}"', text), f"{path}: 제목·설명")
    for v in c.json:
        json.loads(v)
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', text):
        json.loads(block)
    for h in c.links:
        ok(unquote(h) in known, f"{path}: 끊긴 고리 {unquote(h)}")
    if path.endswith("index.html"):
        canon = re.search(r'rel="canonical" href="(.*?)"', text).group(1)
        ok(unquote(canon) == pages.SITE + "/" + path[: -len("index.html")] and "%" in canon or path == "index.html" or path.startswith("apt/"), f"{path}: canonical")
    ok(("noindex" in text[:1500]) == (not info["index"]), f"{path}: noindex 는 정보와 같다")
ok(len(set(titles)) == len(titles), "제목이 겹치지 않는다(같은 이름의 단지는 지번을 단다)")

ok(not out["apt/11440-4/index.html"][1]["index"] and out["apt/11680-1/index.html"][1]["index"], "거래가 3건 안 되는 단지는 검색에 내놓지 않는다")
bad = out["apt/11680-2/index.html"][0]
ok("<h1>래미안&lt;b&gt;&amp;" in bad and "<h1>래미안<b>" not in bad, "이름은 escape 한다")
ok("높은 편이에요" in out["apt/11440-5/index.html"][0] and "⚠️" in out["서울/마포구/index.html"][0], "전세가율이 높으면 조심 표시")
ok("가장 덜 들어요" in out["apt/11680-1/index.html"][0] and 'id="calc"' in out["index.html"][0], "계산 결과가 HTML 에 들어 있다")

urls = [(k[: -len("index.html")].rstrip("/"), i["lastmod"]) for k, (_, i) in html.items() if k.endswith("index.html") and i["index"]]
locs = [x.text for x in ElementTree.fromstring(pages.sitemap(urls)).iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")]
ok(pages.SITE + "/" in locs and all("apt/11440-4" not in x for x in locs) and all(x.isascii() for x in locs), "사이트맵")

ok(pages.money(12_3000_0000) == "12억 3,000만" and pages.won(0) == "0원" and pages.eok(27_5000_0000) == "27.5억" and pages.eok(8000_0000) == "8,000만", "돈 글자")
ok(pages.href("서울/강남구") == "/%EC%84%9C%EC%9A%B8/%EA%B0%95%EB%82%A8%EA%B5%AC/" and pages.href("") == "/", "주소")

print("pages: 실패", fails)
sys.exit(1 if fails else 0)
