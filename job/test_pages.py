"""python job/test_pages.py — 화면 찍기. DB 는 부르지 않는다(작은 자료를 손으로 만들어 넣는다)."""
from __future__ import annotations

import datetime as dt
import re
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import build  # noqa: E402
import pages  # noqa: E402

DAY = dt.date(2027, 1, 2)
YMS = [202609, 202610, 202611]


def stat(kind, code, sido, name, ym, n=40, median=3_200_000, **more):
    g = {"ym": ym, "kind": kind, "code": code, "sido": sido, "name": name, "n_all": n, "subs_all": n * 50, "n": n, "subs": n * 50,
         "joined": 30, "lost": 20, "mean": 3_300_000, "mean_w": 3_900_000, "median": median, "median_w": 3_800_000,
         "q1": 2_600_000, "q3": 4_100_000, "mode": 3_200_000, "mode_w": 2_900_000}
    g.update(more)
    if g["median"] is None:
        g.update(mean=None, mean_w=None, median_w=None, q1=None, q3=None, mode=None, mode_w=None)
    return g


def company(wkey, name, subs, pay=4_000_000, capped=False, ind="소프트웨어 개발업", **more):
    c = {"wkey": wkey, "ym": 202611, "name": name, "kind": 1, "addr_jibun": "서울특별시 강남구 역삼동", "addr_road": "서울특별시 강남구 테헤란로 1",
         "sido": "11", "sigungu": "11680", "ind_name": ind, "applied": "2010-03-01", "subs": subs, "amount": 0, "joined": 3, "lost": 2,
         "pay": pay, "pay_capped": capped, "ind_top_pct": 12}
    c.update(more)
    return c


def data() -> dict:
    stats = []
    for ym in YMS:
        stats += [stat("all", "", "", "", ym, n=500_000), stat("sido", "11", "", "서울특별시", ym), stat("sido", "26", "", "부산광역시", ym, median=2_900_000),
                  stat("sigungu", "11680", "", "서울특별시 강남구", ym), stat("sigungu", "26110", "", "부산광역시 중구", ym, n=12, median=None),
                  stat("industry", "소프트웨어 개발업", "", "소프트웨어 개발업", ym, median=4_200_000),
                  stat("industry", "작은/업종", "", "작은/업종", ym, n=8, median=None),
                  stat("size", "5-9", "", "", ym, median=2_800_000), stat("size", "1000+", "", "", ym, median=5_100_000)]
    stats.append(stat("industry_sido", "소프트웨어 개발업", "11", "", 202611, median=4_400_000))
    big = company(123456789012345678, "(주)한빛소프트", 320)
    capped = company(223456789012345678, "높은전자(주)", 1500, pay=6_519_010, capped=True)
    small = company(323456789012345678, "작은가게", 4, pay=2_000_000)
    edge = company(423456789012345678, "문턱회사(주)", pages.INDEX_MIN_SUBS)
    under = company(523456789012345678, "문턱아래(주)", pages.INDEX_MIN_SUBS - 1)
    hist = {c["wkey"]: [{"wkey": c["wkey"], "ym": ym, "subs": c["subs"] - (202611 - ym), "amount": int(c["pay"] * 0.095 * c["subs"]), "joined": 3, "lost": 2}
                       for ym in YMS] for c in (big, capped, small, edge, under)}
    months = {ym: {"ym": ym, "rate": 0.095, "income_cap": 6_590_000, "workplaces": 552_000, "subs": 11_500_000} for ym in YMS}
    jobs = {"yearly": [(2025, 30_353), (2026, 38_081)], "monthly": [("2026-10", 3_280), ("2026-11", 3_536), ("2026-12", 3_231)],
            "daily": [("2026-12-30", 120), ("2026-12-31", 95)], "dims": {"hire": [("중앙행정기관", 900), ("지방자치단체", 700)], "region": [("서울", 500)]},
            "sources": [("gojobs", 240_000), ("alio", 5_205)], "total": 245_205, "since": 2022}
    top = {("all", ""): [capped, big], ("industry", "소프트웨어 개발업"): [capped, big], ("sido", "11"): [capped, big], ("sigungu", "11680"): [capped, big]}
    return {"months": months, "stats": stats, "companies": [big, capped, small, edge, under], "history": hist, "top": top, "jobs": jobs}


class Small(unittest.TestCase):
    def test_b36_matches_the_browser(self):
        self.assertEqual(pages.b36(0), "0")
        self.assertEqual(pages.b36(35), "z")
        self.assertEqual(pages.b36(9223372036854775807), "1y2p0ij32e8e7")   # BigInt(2n**63n-1n).toString(36)
        self.assertEqual(int(pages.b36(123456789012345678), 36), 123456789012345678)

    def test_pay_text_hides_small_and_marks_capped(self):
        self.assertEqual(pages.pay_text(3_243_242, False, 10), "월 324만 원")
        self.assertEqual(pages.pay_text(6_519_010, True, 1000), "월 652만 원 이상")
        self.assertEqual(pages.pay_text(3_000_000, False, pages.MIN_SUBS_FOR_PAY - 1), "")
        self.assertEqual(pages.pay_text(None, False, 100), "")

    def test_paths(self):
        self.assertEqual(pages.ind_path("작은/업종"), "업종/작은·업종")
        self.assertEqual(pages.sgg_path("서울특별시", "서울특별시 강남구"), "지역/서울특별시/강남구")
        self.assertEqual(pages.sgg_path("경기도", "경기도 수원시 장안구"), "지역/경기도/수원시-장안구")
        self.assertEqual(pages.href("업종/소프트웨어 개발업"), "/%EC%97%85%EC%A2%85/%EC%86%8C%ED%94%84%ED%8A%B8%EC%9B%A8%EC%96%B4%20%EA%B0%9C%EB%B0%9C%EC%97%85/")

    def test_ticks_cover_the_range(self):
        for lo, hi in ((0, 7), (120, 131), (3_100_000, 3_450_000), (0, 126_193), (5, 5)):
            t = pages.ticks(lo, hi)
            self.assertLessEqual(t[0], lo)
            self.assertGreaterEqual(t[-1], hi)
            self.assertLessEqual(len(t), 8)

    def test_company_facts(self):
        c = company(1, "가", 100)
        hist = [{"ym": 202510 + i if i < 3 else 202600 + i - 2, "subs": 100, "amount": 100 * 300_000, "joined": 2, "lost": 1} for i in range(14)]
        c["ym"] = hist[-1]["ym"]
        months = {h["ym"]: {"rate": 0.09 if h["ym"] < 202601 else 0.095} for h in hist}
        f = pages.company_facts(c, hist, months)
        self.assertEqual((f["joined12"], f["lost12"], f["n12"]), (24, 12, 12))
        self.assertAlmostEqual(f["leave_rate"], 0.12)
        self.assertEqual(f["pays"][0], round(300_000 / 0.09))
        self.assertEqual(f["pay_median12"], round(300_000 / 0.095))
        self.assertEqual(f["year_ago"], 100)


class Whole(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = {path: (text, index) for path, text, index in pages.render_all(data(), DAY)}

    def page(self, path: str) -> str:
        self.assertIn(path, self.out, sorted(self.out))
        return self.out[path][0]

    def test_pages_made(self):
        for p in ("index.html", "계산-방법/index.html", "채용-동향/index.html", "업종/index.html", "업종/소프트웨어-개발업/index.html",
                  "지역/index.html", "지역/서울특별시/index.html", "지역/서울특별시/강남구/index.html", "c/view.html", "404.html"):
            self.page(p)
        self.assertNotIn("업종/작은·업종/index.html", self.out)   # 30곳 미만 업종은 쪽을 만들지 않는다

    def test_every_page_is_whole(self):
        for path, (text, index) in self.out.items():
            self.assertTrue(text.startswith("<!doctype html>"), path)
            self.assertEqual(text.count("<h1"), 1, path)
            self.assertIn("국민연금", text, path)
            self.assertNotIn("None", text, path)
            self.assertNotIn("nan", text.lower().replace("nanum", ""), path)
            if index:
                self.assertIn('rel="canonical"', text, path)
                self.assertIn("index,follow", text, path)
                self.assertIn("application/ld+json", text, path)

    def test_company_page_rules(self):
        big = self.page(f"{pages.c_path(123456789012345678)}/index.html")
        self.assertIn("추정 평균 월급", big)
        self.assertIn("세전", big)
        self.assertIn("400만 원", big)
        self.assertIn("상위 12%", big)
        self.assertNotIn("중앙값은 <b>400", big)            # 회사의 평균을 중앙값이라 부르지 않는다
        self.assertIn("map.kakao.com", big)
        self.assertIn("map.naver.com", big)
        self.assertIn("tmap.co.kr", big)
        capped = self.page(f"{pages.c_path(223456789012345678)}/index.html")
        self.assertIn("652만 원 이상", capped)
        self.assertIn("소득 상한", capped)
        small = self.out[f"{pages.c_path(323456789012345678)}/index.html"]
        self.assertIn("비공개", small[0])
        self.assertNotIn("200만 원", small[0])              # 5명 미만은 급여를 감춘다
        self.assertIn("noindex", small[0])
        self.assertFalse(small[1])

    def test_only_companies_at_the_floor_are_indexed(self):
        self.assertEqual(pages.INDEX_MIN_SUBS, 300)       # 넓힐 때는 README 의 숫자도 함께 고친다
        edge = self.out[f"{pages.c_path(423456789012345678)}/index.html"]
        under = self.out[f"{pages.c_path(523456789012345678)}/index.html"]
        self.assertTrue(edge[1])
        self.assertIn("index,follow", edge[0])
        self.assertFalse(under[1])
        self.assertIn("noindex", under[0])

    def test_thin_group_has_no_pay(self):
        thin = self.page("지역/부산광역시/중구/index.html")
        self.assertIn("통계를 내지 않았어요", thin)
        self.assertNotIn("중앙값은 <b>", thin)

    def test_links_resolve(self):
        made = {"/" + pages.quote(p[:-len("index.html")]) for p in self.out if p.endswith("index.html")}
        for path, (text, _) in self.out.items():
            for link in re.findall(r'href="(/[^"#?]*)"', text):
                if link.startswith("/c/") or "." in link.rsplit("/", 1)[-1]:
                    continue
                self.assertIn(link, made, f"{path} → {link}")

    def test_charts(self):
        big = self.page(f"{pages.c_path(123456789012345678)}/index.html")
        self.assertIn('class="ln"', big)
        self.assertIn('class="bar s1"', big)
        self.assertIn('class="bar s2"', big)
        self.assertIn('class="legend"', big)                 # 계열이 둘이면 범례가 있다
        self.assertGreaterEqual(big.count("표로 보기"), 2)
        self.assertNotIn("NaN", big)

    def test_build_writes_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out"
            got = build.build(data(), out, DAY, ("https://example.supabase.co", "anon"))
            self.assertTrue((out / "index.html").exists())
            self.assertTrue((out / "app.js").exists())
            self.assertIn("example.supabase.co", (out / "db.js").read_text(encoding="utf-8"))
            sm = (out / "sitemap.xml").read_text(encoding="utf-8")
            self.assertIn(f"{pages.SITE}/</loc>", sm)
            self.assertIn(pages.c_path(123456789012345678), sm)
            self.assertNotIn(pages.c_path(323456789012345678), sm)   # 작은 회사는 사이트맵에 넣지 않는다
            self.assertIn(pages.c_path(423456789012345678), sm)      # 문턱(INDEX_MIN_SUBS)에 닿은 회사는 넣고
            self.assertNotIn(pages.c_path(523456789012345678), sm)   # 한 명 모자란 회사는 넣지 않는다
            self.assertNotIn("view.html", sm)
            self.assertNotIn("404", sm)
            self.assertEqual(got["in_sitemap"], sm.count("<loc>"))
            (out / "남의파일").write_text("x", encoding="utf-8")
            other = Path(tmp) / "other"
            other.mkdir()
            (other / "keep.txt").write_text("x", encoding="utf-8")
            with self.assertRaises(SystemExit):
                build.build(data(), other, DAY)                       # 남의 폴더는 지우지 않는다


class Fold(unittest.TestCase):
    def test_small_values_go_to_one_last_row_and_total_stays(self):
        rows = [("정규직", 9000), ("계약직", 800), ("기타", 30), ("비정규직 외 1", 2), ("청년인턴(채용형)", 1), ("무기계약직", 150)]
        got = pages.fold(rows)
        self.assertEqual(got, [("정규직", 9000), ("계약직", 800), ("무기계약직", 150), ("기타", 33)])
        self.assertEqual(sum(n for _, n in got), sum(n for _, n in rows))

    def test_nothing_small_means_no_extra_row(self):
        self.assertEqual(pages.fold([("국가", 60), ("공공", 40)]), [("국가", 60), ("공공", 40)])
        self.assertEqual(pages.fold([]), [])

    def test_all_sidos_fit(self):
        rows = [(f"시도{i}", 100 - i) for i in range(17)]
        self.assertEqual(len(pages.fold(rows)), 17)

if __name__ == "__main__":
    unittest.main()
