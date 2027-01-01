"""python job/test_nps.py — 국민연금 파일 읽기, 사업장 키, 추정 월급, 묶음 통계."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import load  # noqa: E402
import nps  # noqa: E402

HEAD = ("자료생성년월,사업장명,사업자등록번호,사업장가입상태코드,우편번호,사업장지번상세주소,사업장도로명상세주소,고객법정동주소코드,"
        "고객행정동주소코드,법정동주소광역시도코드,법정동주소광역시시군구코드,법정동주소광역시시군구읍면동코드,사업장형태구분코드,"
        "사업장업종코드,사업장업종코드명,적용일자,재등록일자,탈퇴일자,가입자수,당월고지금액,신규취득자수,상실가입자수")


def line(name="(주)한빛", biz="123456", status=1, dong="1168010100", sido="11", sgg="680", ind="620100", ind_name="응용 소프트웨어 개발 및 공급업",
         applied="2015-03-01", subs=10, amount=3_325_000, joined=1, lost=0, ym="2026-11", addr="서울특별시 강남구 테헤란로") -> str:
    return ",".join(map(str, (ym, name, biz, status, "06236", "서울특별시 강남구 역삼동", addr, dong, dong, sido, sgg, "101", 1,
                              ind, ind_name, applied, "", "", subs, amount, joined, lost)))


def rows_of(lines: list[str]) -> list[nps.Row]:
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "a.csv"
        f.write_text("\n".join([HEAD] + lines) + "\n", encoding="cp949")
        return list(nps.read(f))


class Read(unittest.TestCase):
    def test_parse(self):
        r = rows_of([line()])[0]
        self.assertEqual((r.ym, r.name, r.bizno6, r.sido, r.sigungu, r.applied, r.subs, r.amount), (202611, "(주)한빛", "123456", "11", "11680", "2015-03-01", 10, 3_325_000))

    def test_registered_only_and_short_lines(self):
        rs = rows_of([line(), line(name="떠난곳", status=2), "깨진,줄"])
        self.assertEqual([r.name for r in rs], ["(주)한빛"])
        self.assertEqual(nps.read.skipped, 1)

    def test_old_sido_codes_move(self):
        r = rows_of([line(sido="42", sgg="110"), line(sido="45", sgg="111")])
        self.assertEqual([x.sigungu for x in r], ["51110", "52111"])

    def test_label_ym(self):
        self.assertEqual(nps.label_ym("국민연금공단_국민연금 가입 사업장 내역_20261222"), 202611)
        self.assertEqual(nps.label_ym("국민연금공단_국민연금 가입 사업장 내역_20260123"), 202512)
        self.assertEqual(nps.label_ym("국민연금 가입 사업장 내역 2016년 1월"), 201601)


class Keys(unittest.TestCase):
    def test_same_name_differs_by_bizno_or_date(self):
        rs = rows_of([line(name="준오헤어", biz="111111"), line(name="준오헤어", biz="222222"), line(name="준오헤어", biz="111111", applied="2020-01-01")])
        nps.assign_keys(rs)
        self.assertEqual(len({r.wkey for r in rs}), 3)

    def test_key_survives_month_and_dong_change(self):
        a = rows_of([line(subs=10, dong="4157025028")])
        b = rows_of([line(subs=12, amount=4_000_000, dong="4157036028", ym="2026-12")])
        nps.assign_keys(a)
        nps.assign_keys(b)
        self.assertEqual(a[0].wkey, b[0].wkey)
        self.assertTrue(0 < a[0].wkey < 2 ** 63)

    def test_twins_get_distinct_stable_keys(self):
        twins = [line(name="금호석유화학(주)", subs=487), line(name="금호석유화학(주)", subs=133), line(name="금호석유화학(주)", dong="2600000000", subs=5)]
        a, b = rows_of(twins), rows_of(list(reversed(twins)))
        info = nps.assign_keys(a)
        nps.assign_keys(b)
        self.assertEqual(info["dup_rows"], 3)
        self.assertEqual(len({r.wkey for r in a}), 3)
        self.assertEqual({(r.subs, r.wkey) for r in a}, {(r.subs, r.wkey) for r in b})   # 줄 순서와 무관

    def test_name_key(self):
        for s in ("(주)한빛", "（주）한빛", "㈜ 한빛", "주식회사 한빛", "한빛 주식회사"):
            self.assertEqual(nps.name_key(s), "한빛")
        self.assertEqual(nps.name_key("주식회사 닉스(Nix)"), "닉스nix")
        self.assertNotEqual(nps.name_key("유업관리(주)/동해관리사무소"), nps.name_key("유업관리(주)"))


PARAMS = [{"key": "rate", "effective_from": "1998-01-01", "value": 0.09}, {"key": "rate", "effective_from": "2026-01-01", "value": 0.095},
          {"key": "income_cap", "effective_from": "2025-07-01", "value": 6370000}, {"key": "income_cap", "effective_from": "2026-07-01", "value": 6590000}]


class Pay(unittest.TestCase):
    def test_pick_param(self):
        self.assertEqual(nps.pick_param(PARAMS, "rate", 202512), 0.09)
        self.assertEqual(nps.pick_param(PARAMS, "rate", 202601), 0.095)
        self.assertEqual(nps.pick_param(PARAMS, "income_cap", 202606), 6370000)
        self.assertEqual(nps.pick_param(PARAMS, "income_cap", 202607), 6590000)
        with self.assertRaises(KeyError):
            nps.pick_param(PARAMS, "income_cap", 202001)

    def test_estimate(self):
        self.assertEqual(nps.estimate(3_325_000, 10, 0.095), 3_500_000)
        self.assertIsNone(nps.estimate(0, 10, 0.095))
        self.assertIsNone(nps.estimate(100, 0, 0.095))

    def test_check_rate(self):
        rs = rows_of([line(subs=10, amount=6_260_400), line(name="작은곳", subs=3, amount=9_999_999)])  # 10인 미만은 보지 않는다
        self.assertTrue(nps.check_rate(rs, 0.095, 6_590_000)["ok"])
        self.assertFalse(nps.check_rate(rs, 0.10, 6_590_000)["ok"])
        self.assertFalse(nps.check_rate(rs, 0.095, 6_370_000)["ok"])
        self.assertFalse(nps.check_rate([], 0.095, 6_590_000)["ok"])


class Stats(unittest.TestCase):
    def test_quantile_and_modes(self):
        self.assertEqual(nps.quantile([1, 2, 3, 4], 0.5), 2)        # 2.5 는 은행원 반올림으로 2
        self.assertEqual(nps.quantile([10, 20, 30, 40, 50], 0.25), 20)
        self.assertEqual(nps.weighted_median([(100, 1), (200, 1), (300, 10)]), 300)
        self.assertEqual(nps.mode_bin([3_210_000, 3_290_000, 2_900_000]), 3_200_000)
        self.assertEqual(nps.mode_bin([3_210_000, 3_290_000, 2_900_000], [1, 1, 50]), 2_900_000)
        self.assertEqual(nps.size_band(3), "3-4")
        self.assertEqual(nps.size_band(1), "3-4")
        self.assertEqual(nps.size_band(999), "300-999")
        self.assertEqual(nps.size_band(1000), "1000+")

    def make(self, n=40):
        lines = [line(name=f"회사{i}", biz=f"{100000 + i}", subs=10 + i, amount=round((2_000_000 + i * 100_000) * (10 + i) * 0.095)) for i in range(n)]
        lines += [line(name=f"미상{i}", biz=f"{200000 + i}", ind_name="BIZ_NO미존재사업장") for i in range(35)]
        lines += [line(name=f"작은업종{i}", biz=f"{300000 + i}", ind="111111", ind_name="드문 업종") for i in range(5)]
        lines += [line(name="빈곳", biz="400000", subs=0, amount=0)]
        rs = rows_of(lines)
        nps.assign_keys(rs)
        return rs

    def test_group_stats(self):
        rs = self.make()
        stats, top = nps.group_stats(rs, 0.095)
        g = {(s["kind"], s["code"], s["sido"]): s for s in stats}
        ind = g[("industry", "응용 소프트웨어 개발 및 공급업", "")]
        self.assertEqual((ind["n_all"], ind["n"]), (41, 40))          # 가입자 0 인 곳은 수에만 든다
        self.assertEqual(ind["median"], 3_950_000)
        self.assertEqual(ind["mean"], 3_950_000)
        self.assertGreater(ind["mean_w"], ind["mean"])                 # 큰 회사가 더 받게 만들었다
        self.assertEqual((ind["q1"], ind["q3"]), (2_975_000, 4_925_000))
        self.assertNotIn(("industry", "BIZ_NO미존재사업장", ""), g)
        rare = g[("industry", "드문 업종", "")]
        self.assertEqual(rare["n"], 5)
        self.assertIsNone(rare["median"])                              # 30곳 미만
        self.assertIsNone(rare["mode"])
        self.assertEqual(g[("all", "", "")]["n_all"], len(rs))
        self.assertEqual(g[("sigungu", "11680", "")]["name"], "서울특별시 강남구")
        self.assertEqual(g[("sido", "11", "")]["name"], "서울특별시")
        self.assertIn(("industry_sido", "응용 소프트웨어 개발 및 공급업", "11"), g)
        self.assertEqual(sum(s["n_all"] for s in stats if s["kind"] == "size"), len(rs))

    def test_top_pct(self):
        rs = self.make()
        _, top = nps.group_stats(rs, 0.095)
        by = {r.name: top.get(r.wkey) for r in rs}
        self.assertEqual(by["회사39"], 3)        # 40곳 중 1등 → 위에서 2.5% → 3
        self.assertEqual(by["회사0"], 100)
        self.assertEqual(by["회사20"], 50)       # 20번째
        self.assertIsNone(by["작은업종0"])       # 업종이 30곳 미만
        self.assertIsNone(by["미상0"])
        self.assertIsNone(by["빈곳"])


class Load(unittest.TestCase):
    def test_workplace_rows_cap_flag(self):
        rs = rows_of([line(subs=10, amount=6_260_400), line(name="보통", biz="222222", subs=10, amount=3_325_000)])
        nps.assign_keys(rs)
        p = {"rows": rs, "rate": 0.095, "cap": 6_590_000, "top": {}}
        out = {r["name"]: r for r in load.workplace_rows(p)}
        self.assertTrue(out["(주)한빛"]["pay_capped"])
        self.assertFalse(out["보통"]["pay_capped"])
        self.assertEqual(out["보통"]["pay"], 3_500_000)
        self.assertEqual(out["보통"]["name_key"], "보통")
        self.assertEqual(set(load.monthly_rows(p)[0]), {"wkey", "ym", "subs", "amount", "joined", "lost"})


class Dates(unittest.TestCase):
    def test_db_date_drops_impossible_dates(self):
        import load
        self.assertEqual(load.db_date("2010-03-01"), "2010-03-01")
        for bad in ("", "0000-01-01", "0001-01-01", "2010-13-01", "20100301x", "1899-12-31"):
            self.assertIsNone(load.db_date(bad), bad)

if __name__ == "__main__":
    unittest.main()
