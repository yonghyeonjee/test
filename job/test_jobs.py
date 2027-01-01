"""python job/test_jobs.py — 채용 공고 수집기. 실제 API 는 부르지 않는다(명세의 응답 모양으로 만든 글을 읽힌다)."""
from __future__ import annotations

import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import jobs  # noqa: E402

TODAY = "2027-01-02"


def wanted(no: str, company="(주)한빛", region="서울 강남구", close="채용시까지 27/02/28") -> str:
    return (f"<wanted><wantedAuthNo>{no}</wantedAuthNo><company>{company}</company><busino>123-45-67890</busino>"
            f"<indTpNm>응용 소프트웨어 개발 및 공급업</indTpNm><title>백엔드  개발자 모집</title><salTpNm>연봉</salTpNm>"
            f"<sal>3,600만원 ~ 4,200만원</sal><minSal>36000000</minSal><maxSal>42000000</maxSal><region>{region}</region>"
            f"<holidayTpNm>주5일근무</holidayTpNm><minEdubg>대졸(4년)</minEdubg><maxEdubg>대졸(4년)</maxEdubg><career>경력</career>"
            f"<regDt>27/01/02</regDt><closeDt>{close}</closeDt><infoSvc>VALIDATION</infoSvc>"
            f"<wantedInfoUrl>https://www.work24.go.kr/x?wantedAuthNo={no}</wantedInfoUrl><empTpCd>10</empTpCd><jobsCd>133200</jobsCd></wanted>")


def wanted_page(items: list[str], total: int) -> bytes:
    return f"<wantedRoot><total>{total}</total><startPage>1</startPage><display>100</display>{''.join(items)}</wantedRoot>".encode()


REGIONS = ("<cmcdRegion><total>3</total>"
           "<oneDepth><regionCd>11000</regionCd><regionNm>서울</regionNm><twoDepth><regionCd>11680</regionCd><regionNm>강남구</regionNm><superCd>11000</superCd></twoDepth>"
           "<twoDepth><regionCd>11110</regionCd><regionNm>종로구</regionNm><superCd>11000</superCd></twoDepth></oneDepth>"
           "<oneDepth><regionCd>26000</regionCd><regionNm>부산</regionNm></oneDepth></cmcdRegion>").encode()


class Tools(unittest.TestCase):
    def test_parse_date(self):
        self.assertEqual(jobs.parse_date("2027-01-02"), "2027-01-02")
        self.assertEqual(jobs.parse_date("20270102"), "2027-01-02")
        self.assertEqual(jobs.parse_date("27/01/02"), "2027-01-02")
        self.assertEqual(jobs.parse_date("채용시까지 27/02/28"), "2027-02-28")
        self.assertEqual(jobs.parse_date("2027.1.2"), None)
        self.assertEqual(jobs.parse_date("채용시까지"), None)
        self.assertEqual(jobs.parse_date("27/13/40"), None)

    def test_sido_key(self):
        self.assertEqual(jobs.sido_key("서울 강남구"), "서울")
        self.assertEqual(jobs.sido_key("경기 광주시"), "경기")
        self.assertEqual(jobs.sido_key("광주 서구"), "전남광주")
        self.assertEqual(jobs.sido_key("전남 순천시"), "전남광주")
        self.assertEqual(jobs.sido_key("강원특별자치도 춘천시"), "강원")
        self.assertIsNone(jobs.sido_key("해외"))
        self.assertIsNone(jobs.sido_key(None))


class Work24(unittest.TestCase):
    def test_wanted_row(self):
        import xml.etree.ElementTree as ET
        r = jobs.work24_wanted(ET.fromstring(wanted("K1")), TODAY)
        self.assertEqual((r["source"], r["source_id"], r["company_key"], r["bizno"], r["sido"]), ("work24", "K1", "한빛", "1234567890", "서울"))
        self.assertEqual((r["title"], r["posted"], r["closes"], r["close_note"]), ("백엔드 개발자 모집", "2027-01-02", "2027-02-28", "채용시까지 27/02/28"))
        self.assertEqual((r["salary_min"], r["salary_max"], r["education"], r["first_seen"], r["gone_on"]), (36000000, 42000000, "대졸(4년)", TODAY, None))
        self.assertNotIn("jobCont", r)   # 본문은 두지 않는다

    def test_error_body(self):
        with self.assertRaises(jobs.ApiError):
            jobs.work24_xml("<GO24><error>인증키가 유효하지 않습니다.</error></GO24>".encode())
        with self.assertRaises(jobs.ApiError):
            jobs.work24_xml(b"<html>")

    def test_collect_by_region(self):
        calls = []

        def fetch(file, p):
            calls.append((file, p.get("region"), p.get("startPage")))
            if file.endswith("21L01.do"):
                return REGIONS
            if p["region"] == "11000":
                return wanted_page([wanted("A1"), wanted("A2")], 2)
            return wanted_page([wanted("B1", region="부산 해운대구"), wanted("A2")], 2)   # A2 는 두 지역에 걸친 공고
        res = jobs.collect_work24("k", TODAY, fetch)
        self.assertEqual(sorted(r["source_id"] for r in res["rows"]), ["A1", "A2", "B1"])
        self.assertTrue(res["complete"])
        self.assertEqual(res["calls"], 3)

    def test_too_many_splits_into_districts(self):
        def fetch(file, p):
            if file.endswith("21L01.do"):
                return REGIONS
            if p["region"] == "11000":
                return wanted_page([wanted("X")], 150_000)        # 10만 건을 넘는다
            if p["region"] == "11680":
                return wanted_page([wanted("G1")], 1)
            if p["region"] == "11110":
                return wanted_page([wanted("J1")], 1)
            return wanted_page([], 0)
        res = jobs.collect_work24("k", TODAY, fetch)
        self.assertEqual(sorted(r["source_id"] for r in res["rows"]), ["G1", "J1"])
        self.assertTrue(res["complete"])

    def test_stops_midway_keeps_rows_but_not_complete(self):
        def fetch(file, p):
            if file.endswith("21L01.do"):
                return REGIONS
            if p["region"] == "11000":
                return wanted_page([wanted("A1")], 1)
            return "<GO24><error>일일 호출 한도 초과</error></GO24>".encode()
        with redirect_stdout(io.StringIO()):
            res = jobs.collect_work24("k", TODAY, fetch)
        self.assertEqual([r["source_id"] for r in res["rows"]], ["A1"])
        self.assertFalse(res["complete"])     # 사라진 날을 적지 않게

    def test_open_and_companies(self):
        def fetch(file, p):
            if file.endswith("210L21.do"):
                return ("<dhsOpenEmpInfoList><total>1</total><dhsOpenEmpInfo><empSeqno>77</empSeqno><empWantedTitle>2027 상반기 신입 공채</empWantedTitle>"
                        "<empBusiNm>한빛전자(주)</empBusiNm><coClcdNm>대기업</coClcdNm><empWantedStdt>20270102</empWantedStdt><empWantedEndt>20270120</empWantedEndt>"
                        "<empWantedTypeNm>정규직</empWantedTypeNm><empWantedHomepgDetail>https://recruit.example.com/1</empWantedHomepgDetail></dhsOpenEmpInfo></dhsOpenEmpInfoList>").encode()
            return ("<dhsOpenEmpHireInfoList><total>1</total><dhsOpenEmpHireInfo><empCoNo>9</empCoNo><coNm>한빛전자(주)</coNm><coClcdNm>대기업</coClcdNm>"
                    "<busino>1234567890</busino><mapCoorY>37.5</mapCoorY><mapCoorX>127.0</mapCoorX><homepg>https://example.com</homepg></dhsOpenEmpHireInfo></dhsOpenEmpHireInfoList>").encode()
        res = jobs.collect_work24_open("k", TODAY, fetch)
        r = res["rows"][0]
        self.assertEqual((r["source"], r["source_id"], r["company_key"], r["posted"], r["closes"], r["employment"]),
                         ("work24_open", "77", "한빛전자", "2027-01-02", "2027-01-20", "정규직"))
        c = res["companies"][0]
        self.assertEqual((c["source_id"], c["company_key"], c["class"], c["lat"], c["lng"]), ("9", "한빛전자", "대기업", 37.5, 127.0))


def saramin_page(ids: list[str], total: int) -> bytes:
    job = lambda i: {  # noqa: E731
        "id": i, "url": f"http://www.saramin.co.kr/zf_user/jobs/relay/view?rec_idx={i}", "active": 1,
        "company": {"detail": {"href": "http://www.saramin.co.kr/x", "name": "㈜ 한빛"}},
        "position": {"title": "서비스 기획자", "industry": {"code": "301", "name": "솔루션·SI·ERP·CRM"},
                     "location": {"code": "101050", "name": "서울 &gt; 강남구,경기 &gt; 성남시"}, "job-type": {"code": "1", "name": "정규직"},
                     "job-mid-code": {"code": "16", "name": "기획·전략"}, "experience-level": {"code": 2, "min": 3, "max": 5, "name": "경력 3~5년"},
                     "required-education-level": {"code": "8", "name": "대학교졸업(4년)이상"}},
        "salary": {"code": "99", "name": "면접후 결정"}, "posting-timestamp": "1798815600", "expiration-timestamp": "1801407600",
        "close-type": {"code": "1", "name": "접수마감일"}}
    return json.dumps({"jobs": {"count": len(ids), "start": 0, "total": str(total), "job": [job(i) for i in ids]}}).encode()


class Saramin(unittest.TestCase):
    def test_row(self):
        r = jobs.saramin_job(json.loads(saramin_page(["5"], 1))["jobs"]["job"][0], TODAY)
        self.assertEqual((r["source"], r["source_id"], r["company_key"], r["sido"], r["employment"], r["career"]),
                         ("saramin", "5", "한빛", "서울", "정규직", "경력 3~5년"))
        self.assertEqual((r["posted"], r["closes"], r["occupation"], r["salary"]), ("2027-01-02", "2027-02-01", "기획·전략", "면접후 결정"))

    def test_pages_until_total(self):
        seen = []

        def fetch(p):
            seen.append(p["start"])
            return saramin_page([f"{p['start']}-{i}" for i in range(110)], 230) if p["start"] < 2 else saramin_page(["2-0"] * 10, 230)
        res = jobs.collect_saramin("k", TODAY, fetch)
        self.assertEqual(seen, [0, 1, 2])
        self.assertEqual(len(res["rows"]), 221)
        self.assertFalse(res["complete"])
        self.assertEqual(fetch({"start": 0}) and seen[0], 0)

    def test_error(self):
        with self.assertRaises(jobs.ApiError):
            jobs.collect_saramin("k", TODAY, lambda p: json.dumps({"code": 2, "message": "유효하지 않은 access-key"}).encode())


class Save(unittest.TestCase):
    def test_merge_keeps_first_seen_and_link(self):
        rows = [{"source_id": "a", "first_seen": TODAY, "last_seen": TODAY, "title": "새 제목"}, {"source_id": "b", "first_seen": TODAY, "last_seen": TODAY, "title": "다른 공고"}]
        out, new = jobs.merge(rows, {"a": {"source_id": "a", "first_seen": "2026-12-20", "wkey": 42, "wkey_by": "bizno"}})
        self.assertEqual(new, 1)
        self.assertEqual((out[0]["first_seen"], out[0]["last_seen"], out[0]["wkey"], out[0]["title"]), ("2026-12-20", TODAY, 42, "새 제목"))
        self.assertEqual((out[1]["first_seen"], out[1]["wkey"]), (TODAY, None))
        self.assertEqual(set(out[0]), set(out[1]))    # 한 번에 넣으려면 칸이 같아야 한다


class NoKeys(unittest.TestCase):
    def test_runs_and_skips_without_keys(self):
        for k in ("WORK24_KEY", "SARAMIN_KEY"):
            os.environ.pop(k, None)
        argv, sys.argv = sys.argv, ["jobs.py", "--dry"]
        buf = io.StringIO()
        try:
            with redirect_stdout(buf):
                jobs.main()
        finally:
            sys.argv = argv
        self.assertEqual(buf.getvalue().count("건너뛴다"), 3)


K1, K2, K3, K4 = "a1b2c3d4-0000-4aaa-8bbb-111111111111", "ZZ99yy88xx77ww66vv55uu44", "c0ffee00-1234-4abc-9def-222222222222", "d00dfeed-9999-4abc-9def-333333333333"


class Keys(unittest.TestCase):
    def test_table_rows_with_tabs(self):
        blob = (f"10\t채용정보\t2027-01-01\t{K1}\t승인\n9\t공통코드\t2027-01-01\t{K2}\t승인\n"
                f"8\t직업정보\t2027-01-01\t{K3}\t승인\n")
        self.assertEqual(jobs.work24_keys(blob), {"wanted": K1, "codes": K2})

    def test_cells_on_their_own_lines_and_key_before_name(self):
        blob = f"1\n채용정보 목록·상세\n2027-01-01\n{K1}\n승인 · 자동승인 처리 완료(2027-01-01)\n2\n공통코드\n{K2}\n승인\n"
        self.assertEqual(jobs.work24_keys(blob), {"wanted": K1, "codes": K2})
        self.assertEqual(jobs.work24_keys(f"{K1}  채용정보\n{K2}  공채속보\n"), {"wanted": K1, "open": K2})

    def test_open_company_is_not_wanted_and_unapproved_is_left_out(self):
        blob = f"공채기업 채용정보\t{K3}\t승인\n공채속보\t{K4}\t승인대기\n채용정보\t{K1}\t승인\n"
        self.assertEqual(jobs.work24_keys(blob), {"open_company": K3, "wanted": K1})

    def test_one_line_json(self):
        self.assertEqual(jobs.work24_keys('{"채용정보":"%s","공통코드":"%s"}' % (K1, K2)), {"wanted": K1, "codes": K2})

    def test_single_key(self):
        self.assertEqual(set(jobs.work24_keys(K1).values()), {K1})
        self.assertEqual(set(jobs.work24_keys("", "plainkey")), {"wanted", "codes", "open", "open_company"})
        self.assertEqual(jobs.work24_keys(""), {})
        self.assertEqual(jobs.work24_keys("번호 서비스 신청일 2027-01-01 승인"), {})

    # 고용24 신청현황 표에 실제로 나오는 줄 순서. 우리가 쓰는 것은 채용정보(1)와 공통코드(8)뿐이다.
    TABLE = ("채용정보", "국민내일배움카드 훈련과정", "사업주훈련 훈련과정", "국가인적자원개발 컨소시엄 훈련과정", "구직자취업역량 강화프로그램",
             "청년일자리강소기업", "직업정보", "공통코드", "직무정보", "일학습병행 훈련과정")

    @staticmethod
    def fake(i: int) -> str:
        return f"{i:08x}-0000-4aaa-8bbb-{i:012x}"

    def test_real_table_order_tabs(self):
        blob = "번호\t서비스명\t인증키\t신청일\t상태\t승인일\n" + "".join(
            f"{i}\t{name}\t{self.fake(i)}\t2027-01-01\t승인\t2027-01-01\n" for i, name in enumerate(self.TABLE, 1))
        self.assertEqual(jobs.work24_keys(blob), {"wanted": self.fake(1), "codes": self.fake(8)})
        self.assertEqual(jobs.work24_keys(blob.replace("\n", "\r\n")), {"wanted": self.fake(1), "codes": self.fake(8)})

    def test_real_table_order_cells_on_their_own_lines(self):
        blob = "번호\n서비스명\n인증키\n신청일\n상태\n승인일\n" + "".join(
            f"{i}\n{name}\n{self.fake(i)}\n2027-01-01\n승인\n2027-01-01\n" for i, name in enumerate(self.TABLE, 1))
        self.assertEqual(jobs.work24_keys(blob), {"wanted": self.fake(1), "codes": self.fake(8)})

    def test_unused_service_keys_never_leak(self):
        # 모르는 서비스 줄 바로 뒤에 아는 서비스 줄이 와도, 줄을 어떤 순서로 놓아도 제 키만 잡는다
        import itertools
        rows = [(1, "채용정보"), (7, "직업정보"), (8, "공통코드"), (6, "청년일자리강소기업")]
        for order in itertools.permutations(rows):
            for sep in ("\t", "\n"):
                blob = "".join(sep.join((str(i), name, self.fake(i), "2027-01-01", "승인", "2027-01-01")) + "\n" for i, name in order)
                self.assertEqual(jobs.work24_keys(blob), {"wanted": self.fake(1), "codes": self.fake(8)}, (order, sep))

    def test_only_unused_services_gives_nothing(self):
        blob = f"7\t직업정보\t{self.fake(7)}\t2027-01-01\t승인\n"
        self.assertEqual(jobs.work24_keys(blob), {})                       # 키가 하나뿐이어도 남의 서비스 키를 돌려쓰지 않는다
        self.assertEqual(jobs.env_keys({"WORK24_KEYS": blob})["work24"].__class__, str)

    def test_unapproved_row_in_cells_layout(self):
        blob = (f"1\n공통코드\n{self.fake(1)}\n2027-01-01\n승인대기\n\n"
                f"2\n채용정보\n{self.fake(2)}\n2027-01-01\n승인\n2027-01-01\n")
        self.assertEqual(jobs.work24_keys(blob), {"wanted": self.fake(2)})   # 앞 줄의 '대기'가 다음 줄 키를 막지 않는다

    def test_row_without_a_key_does_not_give_its_name_to_the_next_key(self):
        blob = f"1\n공채속보\n2027-01-01\n승인대기\n2\n채용정보\n{self.fake(2)}\n2027-01-01\n승인\n"
        self.assertEqual(jobs.work24_keys(blob), {"wanted": self.fake(2)})

    def test_env_keys(self):
        k = jobs.env_keys({"WORK24_KEYS": f"채용정보\t{K1}\n공통코드\t{K2}\n", "SARAMIN_ACCESS_KEY": " s1 "})
        self.assertEqual(k["work24"], {"key": K1, "codes_key": K2})
        self.assertIsInstance(k["work24_open"], str)             # 공채속보 키가 없다 → 까닭을 적은 글(건너뛴다)
        self.assertNotIn(K1, k["work24_open"])
        self.assertEqual(k["saramin"], {"key": "s1"})
        k = jobs.env_keys({"SARAMIN_KEY": "old"})
        self.assertEqual(k["saramin"], {"key": "old"})
        self.assertIsInstance(k["work24"], str)

    def test_unapproved_open_service_is_skipped(self):
        def fetch(file, p):
            return "<GO24><error>인증키가 유효하지 않습니다</error></GO24>".encode()
        with self.assertRaises(jobs.Skip):
            jobs.collect_work24_open("k", "2027-01-02", fetch=fetch)


if __name__ == "__main__":
    unittest.main()
