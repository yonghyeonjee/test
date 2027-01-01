"""jip_deals.py 시험. 네트워크·DB 없이 돈다."""
import re
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import jip_deals as j  # noqa: E402

fails = 0


def ok(cond, name):
    global fails
    if not cond:
        fails += 1
        print("실패:", name)


def raises(exc, fn):
    try:
        fn()
    except exc:
        return True
    return False


GU = "11680"
SALE = {"aptSeq": "11680-44", "aptNm": "은마", "umdNm": "대치동", "jibun": "316", "buildYear": "1979",
        "excluUseAr": "76.785", "floor": "5", "dealYear": "2026", "dealMonth": "9", "dealDay": "3",
        "dealAmount": "325,000", "cdealType": "", "dealingGbn": "중개거래"}
RENT = {"aptSeq": "11680-44", "aptNm": "은마", "umdNm": "대치동", "jibun": "316", "buildYear": "1979", "excluUseAr": "76.79",
        "floor": "7", "dealYear": "2026", "dealMonth": "10", "dealDay": "12", "deposit": "78,000",
        "monthlyRent": "0", "contractType": "갱신"}

# 값 읽기
ok(j.won("325,000") == 3_250_000_000 and j.won("0") == 0 and j.won("") is None and j.won(None) is None, "만원 → 원")
ok(j.area("76.785") == "76.79" and j.area("84.9743") == "84.97" and j.area("") is None, "면적 반올림")
ok(j.area("849743") is None and j.area("999.99") == "999.99", "말이 안 되는 면적은 버림")
ok(j.whole("-1") == -1 and j.whole("") is None, "지하층·빈 층")
ok(j.months_back(3, dt.date(2027, 1, 5)) == ["202701", "202612", "202611"], "해를 넘는 달")
ok(len(j.SEOUL) == 25, "서울 25개 구")
ok(j.REGIONS["41135"] == ("경기", "성남시 분당구") and j.REGIONS["28155"] == ("인천", "영종구") and "28110" not in j.REGIONS and j.label("11140") == "서울 중구", "지역 이름")
ok(j.pick_codes("") == list(j.REGIONS) and j.pick_codes("인천, 11680")[-1] == "11680" and len(j.pick_codes("인천,28155")) == len(j.INCHEON), "지역 고르기")
ok(j.gu_of("28110-12", "28155") == "28155" and j.gu_of("11140-3", "11200") == "11140" and j.gu_of("28155-1", "28155") == "28155", "없어진 코드의 단지는 부른 코드로")
ok(j.gu_of("29140-7", "12240") == "12240" and j.gu_of("46130-1", "12130") == "12130" and j.gu_of("47720-2", "27720") == "27720", "광주·전남·군위의 옛 번호")
ok(len(j.SIDOS) == 17 and len(j.REGIONS) == sum(map(len, j.SIDOS.values())) and all(re.fullmatch(r"\d{5}", c) for c in j.REGIONS), "전국 17개 시·도, 겹치는 코드 없음")
ok(len(set(j.REGIONS.values())) == len(j.REGIONS), "지역 이름이 겹치지 않는다")
ok(raises(ValueError, lambda: j.pick_codes("99999")) and j.pick_codes("99999", True) == ["99999"], "모르는 코드")
s = j.to_sale(SALE)
ok(s == {"area_m2": "76.79", "floor": 5, "deal_date": "2026-09-03", "price": 3_250_000_000,
         "cancelled": False, "direct": False}, "매매 한 줄")
ok(j.to_sale({**SALE, "cdealType": "O", "dealingGbn": "직거래"}) == {**s, "cancelled": True, "direct": True}, "해제·직거래")
ok(j.to_sale({**SALE, "dealAmount": ""}) is None and j.to_sale({**SALE, "dealDay": "32"}) is None, "못 읽는 매매는 버림")
r = j.to_rent(RENT)
ok(r["deposit"] == 780_000_000 and r["monthly"] == 0 and r["renewal"], "전세·갱신")
ok(j.to_rent({**RENT, "monthlyRent": ""}) is None, "빈 월세를 전세로 보지 않는다")

# 겹치는 줄
base = {"complex_id": 1, **s}
one = [{**base, "units": 1}]
ok(j.dedupe([{**base, "cancelled": True}, base], j.SALE_KEY, "cancelled") == one, "해제 뒤 다시 신고한 거래는 살아 있다")
ok(j.dedupe([base, {**base, "cancelled": True}], j.SALE_KEY, "cancelled") == one, "순서가 바뀌어도 같다")
ok(len(j.dedupe([base, {**base, "floor": None}], j.SALE_KEY, "cancelled")) == 2, "층이 다르면 다른 거래")
ok(j.dedupe([base, base, {**base, "cancelled": True}, base], j.SALE_KEY, "cancelled")[0]["units"] == 3, "같은 조건의 산 거래만 센다")
ok(j.dedupe([{**base, "cancelled": True}] * 2, j.SALE_KEY, "cancelled") == [{**base, "cancelled": True, "units": 2}], "모두 해제")
rent = {"complex_id": 1, **r}
ok(j.dedupe([rent, {**rent, "renewal": False}], j.RENT_KEY, "renewal") == [{**rent, "renewal": False, "units": 2}],
   "신규와 갱신은 서로 다른 계약")

# 단지
comps = j.plan_complexes([SALE, RENT], [], GU)
ok(comps == [{"apt_seq": "11680-44", "name": "은마", "sigungu_code": GU, "dong": "대치동", "jibun": "316",
              "build_year": 1979}], "매매·전월세가 한 단지로")
known = [{"id": 1, **comps[0]}]
ok(j.plan_complexes([SALE, RENT], known, GU) == [], "그대로면 단지를 다시 쓰지 않는다")
ok(j.plan_complexes([{**SALE, "buildYear": ""}], known, GU) == [], "빈 값으로 있던 값을 지우지 않는다")
new = j.plan_complexes([{**RENT, "aptNm": "새이름"}, SALE], known, GU)
ok([c["name"] for c in new] == ["새이름"], "가장 최근 거래의 이름을 쓴다")
ok(j.plan_complexes([{**RENT, "aptSeq": ""}, {**RENT, "aptNm": ""}], [], GU) == [], "번호나 이름이 없으면 단지를 만들지 않는다")

# 응답 읽기
XML = ("<response><header><resultCode>{c}</resultCode><resultMsg>OK</resultMsg></header><body><items>{i}</items>"
       "<totalCount>{t}</totalCount></body></response>")
ITEM = "<item><aptNm>은마</aptNm><floor> 5 </floor></item>"
ok(j.read(XML.format(c="000", i=ITEM, t=1)) == ([{"aptNm": "은마", "floor": "5"}], 1), "응답 한 줄")
ok(j.read(XML.format(c="00", i="", t=0)) == ([], 0), "거래 없는 달")
ok(raises(j.Broken, lambda: j.read(XML.format(c="99", i="", t=0))), "오류 코드")
ok(raises(j.Broken, lambda: j.read("Unexpected errors")), "XML 이 아닌 답")
DENY = ("<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR</returnAuthMsg>"
        "<returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>")
ok(raises(j.Denied, lambda: j.read(DENY)), "활용신청 안 됨")


class Res:
    def __init__(self, body, status=200):
        self.content, self.status_code = body.encode(), status


class Net:
    """쪽마다 정해 둔 답을 주는 가짜 세션"""
    def __init__(self, *answers):
        self.answers, self.pages = list(answers), []

    def get(self, url, params, timeout):
        self.pages.append(params["pageNo"])
        return self.answers.pop(0)


j.SLEEP = 0
j.time.sleep = lambda s: None
n = Net(Res(XML.format(c="000", i=ITEM * 2, t=3)), Res(XML.format(c="000", i=ITEM, t=3)))
ok(len(j.fetch(n, "K", "sale", GU, "202609")) == 3 and n.pages == [1, 2], "쪽을 넘겨 다 받음")
n = Net(Res(XML.format(c="000", i=ITEM, t=3)), Res(XML.format(c="000", i="", t=3)))
ok(raises(j.Broken, lambda: j.fetch(n, "K", "sale", GU, "202609")), "덜 온 달은 실패")
n = Net(Res("", 502), Res(XML.format(c="000", i=ITEM, t=1)))
ok(len(j.fetch(n, "K", "sale", GU, "202609")) == 1, "한 번 실패하면 다시")
ok(raises(j.Denied, lambda: j.fetch(Net(Res("Forbidden", 403)), "K", "sale", GU, "202609")), "403 은 바로 멈춤")


# 저장: 가짜 DB 로 끝까지. 여러 번 돌려도 줄이 늘지 않는다.
class Q:
    def __init__(self, db, t):
        self.db, self.t, self.op, self.f = db, t, None, []

    def select(self, *_): self.op = "select"; return self
    def order(self, *_): return self
    def eq(self, c, v): self.f.append((c, v)); return self
    def range(self, a, b): self.r = (a, b); return self

    def upsert(self, rows, on_conflict, returning):
        self.op, self.d, self.k = "upsert", rows, on_conflict.split(",")
        return self

    def execute(self):
        rows = self.db.setdefault(self.t, [])
        hit = [x for x in rows if all(x[c] == v for c, v in self.f)]
        if self.op == "select":
            self.data = [dict(x) for x in hit[self.r[0]:self.r[1] + 1]]
        else:
            assert len({tuple(d[k] for k in self.k) for d in self.d}) == len(self.d), "한 묶음에 같은 열쇠"
            for d in self.d:
                old = next((x for x in rows if all(x[k] == d[k] for k in self.k)), None)
                if old:
                    old.update(d)
                else:
                    rows.append({"id": len(rows) + 1, **d})
        return self


class SB:
    def __init__(self): self.db = {}
    def table(self, t): return Q(self.db, t)


sb = SB()
j.save(sb, GU, [], [RENT, RENT, {**RENT, "aptSeq": ""}])
cid = sb.db["jip_complexes"][0]["id"]
j.save(sb, GU, [SALE], [RENT])
j.save(sb, GU, [{**SALE, "cdealType": "O"}], [RENT])
ok(len(sb.db["jip_complexes"]) == 1 and sb.db["jip_complexes"][0]["apt_seq"] == "11680-44", "단지 하나")
ok(len(sb.db["jip_rents"]) == 1 and sb.db["jip_rents"][0]["complex_id"] == cid, "전월세 한 줄, 단지 그대로")
ok(sb.db["jip_rents"][0]["units"] == 1, "다시 받으면 건수를 더하지 않고 새로 쓴다")
ok(len(sb.db["jip_sales"]) == 1 and sb.db["jip_sales"][0]["cancelled"], "뒤늦은 해제 반영")

# 옆 구 자료에 섞여 온 단지는 제 구를 지키고, 거래도 붙는다
STRAY = {**RENT, "aptSeq": "11140-1012", "aptNm": "한진해모로"}
j.save(sb, GU, [], [RENT, STRAY])
j.save(sb, "11140", [], [STRAY])
stray = [c for c in sb.db["jip_complexes"] if c["apt_seq"] == "11140-1012"]
ok(len(stray) == 1 and stray[0]["sigungu_code"] == "11140", "옆 구 자료의 단지는 제 구로")
ok(sum(r["complex_id"] == stray[0]["id"] for r in sb.db["jip_rents"]) == 1, "그 단지의 거래도 한 줄")



# DB 가 바쁘면 쉬었다 다시 하고, 다시 해도 안 될 탈은 바로 올린다
class DbErr(Exception):
    def __init__(self, code): self.code = code


class Flaky:
    def __init__(self, *codes): self.codes, self.n = list(codes), 0

    def execute(self):
        self.n += 1
        if self.codes:
            raise DbErr(self.codes.pop(0))
        return "됨"


naps, real_sleep = [], j.time.sleep
j.time.sleep = naps.append
q = Flaky("57014", 502)
ok(j.db_call(lambda: q) == "됨" and q.n == 3 and naps == list(j.DB_WAITS[:2]), "시간 초과·502 뒤에 다시 해서 됨")
for codes, tries, why in ((["42501"], 1, "권한 탈은 다시 하지 않는다"), (["57014"] * 9, len(j.DB_WAITS) + 1, "끝내 안 되면 올린다")):
    q = Flaky(*codes)
    try:
        j.db_call(lambda: q)
        ok(False, why)
    except DbErr:
        ok(q.n == tries, why)
j.time.sleep = real_sleep

print("jip_deals: 모두 통과" if not fails else f"jip_deals: {fails}건 실패")
raise SystemExit(1 if fails else 0)
