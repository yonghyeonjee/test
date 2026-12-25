"""jip_deals.py 시험. 네트워크·DB 없이 돈다."""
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
RENT = {"aptNm": "은마아파트", "umdNm": "대치동", "jibun": "316", "buildYear": "1979", "excluUseAr": "76.79",
        "floor": "7", "dealYear": "2026", "dealMonth": "10", "dealDay": "12", "deposit": "78,000",
        "monthlyRent": "0", "contractType": "갱신"}

# 값 읽기
ok(j.won("325,000") == 3_250_000_000 and j.won("0") == 0 and j.won("") is None and j.won(None) is None, "만원 → 원")
ok(j.area("76.785") == "76.79" and j.area("84.9743") == "84.97" and j.area("") is None, "면적 반올림")
ok(j.whole("-1") == -1 and j.whole("") is None, "지하층·빈 층")
ok(j.months_back(3, dt.date(2027, 1, 5)) == ["202701", "202612", "202611"], "해를 넘는 달")
ok(len(j.SEOUL) == 25, "서울 25개 구")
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
ok(j.dedupe([{**base, "cancelled": True}, base], j.SALE_KEY, "cancelled") == [base], "해제 뒤 다시 신고한 거래는 살아 있다")
ok(j.dedupe([base, {**base, "cancelled": True}], j.SALE_KEY, "cancelled") == [base], "순서가 바뀌어도 같다")
ok(len(j.dedupe([base, {**base, "floor": None}], j.SALE_KEY, "cancelled")) == 2, "층이 다르면 다른 거래")

# 단지 맞추기
promote, comps, ss, rs = j.plan_complexes([SALE], [RENT], [], GU)
ok(ss == ["11680-44"] and rs == ["11680-44"] and len(comps) == 1 and not promote, "전월세를 매매 단지에 맞춤")
_, comps, _, rs = j.plan_complexes([], [RENT], [], GU)
ok(rs == ["r:11680:대치동:316:은마"] and comps[0]["apt_seq"] == rs[0], "매매가 없으면 임시 번호")
known = [{"id": 7, "apt_seq": "r:11680:대치동:316:은마", "name": "은마아파트", "sigungu_code": GU, "dong": "대치동",
          "jibun": "316", "build_year": 1979}]
promote, comps, ss, rs = j.plan_complexes([SALE], [RENT], known, GU)
ok(promote == {7: "11680-44"} and rs == ["11680-44"], "임시 번호를 진짜 번호로")
same = [{"id": 1, "apt_seq": "11680-44", **j.place(SALE, GU)}]
_, comps, _, _ = j.plan_complexes([SALE], [RENT], same, GU)
ok(comps == [], "그대로면 단지를 다시 쓰지 않는다")
_, comps, _, _ = j.plan_complexes([{**SALE, "buildYear": ""}], [], same, GU)
ok(comps == [], "빈 값으로 있던 값을 지우지 않는다")
two = [{"apt_seq": "a", "name": "가", "dong": "대치동", "jibun": "316", "build_year": 1979},
       {"apt_seq": "b", "name": "나", "dong": "대치동", "jibun": "316", "build_year": 1979}]
p = j.place(RENT, GU)
ok(j.match(p, two) is None, "한 지번에 단지가 둘이고 이름이 다르면 맞추지 않는다")
ok(j.match(p, two[:1])["apt_seq"] == "a", "지번·지은 해가 같고 후보가 하나면 맞춤")
ok(j.match({**p, "build_year": 2020}, two[:1]) is None, "지은 해가 다르면 맞추지 않는다")
ok(j.match({**p, "dong": "역삼동"}, two) is None, "동이 다르면 맞추지 않는다")
_, _, ss, _ = j.plan_complexes([{**SALE, "dealDay": "9"}, {**SALE, "aptSeq": "11680-1", "jibun": "1"}], [], [], GU)
ok(ss == ["11680-44", "11680-1"], "날짜로 돌아도 번호는 받은 순서대로")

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


# 저장: 가짜 DB 로 끝까지. 두 번 돌려도 줄이 늘지 않고, 임시 단지가 진짜 번호로 바뀌어도 id 는 그대로다.
class Q:
    def __init__(self, db, t):
        self.db, self.t, self.op, self.f = db, t, None, []

    def select(self, *_): self.op = "select"; return self
    def order(self, *_): return self
    def eq(self, c, v): self.f.append((c, v)); return self
    def range(self, a, b): self.r = (a, b); return self
    def update(self, d): self.op, self.d = "update", d; return self

    def upsert(self, rows, on_conflict, returning):
        self.op, self.d, self.k = "upsert", rows, on_conflict.split(",")
        return self

    def execute(self):
        rows = self.db.setdefault(self.t, [])
        hit = [x for x in rows if all(x[c] == v for c, v in self.f)]
        if self.op == "select":
            self.data = [dict(x) for x in hit[self.r[0]:self.r[1] + 1]]
        elif self.op == "update":
            for x in hit:
                x.update(self.d)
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
j.save(sb, GU, [], [RENT, RENT])
cid = sb.db["jip_complexes"][0]["id"]
j.save(sb, GU, [SALE], [RENT])
j.save(sb, GU, [{**SALE, "cdealType": "O"}], [RENT])
ok(len(sb.db["jip_complexes"]) == 1 and sb.db["jip_complexes"][0]["apt_seq"] == "11680-44", "단지 하나, 진짜 번호")
ok(len(sb.db["jip_rents"]) == 1 and sb.db["jip_rents"][0]["complex_id"] == cid, "전월세 한 줄, 단지 그대로")
ok(len(sb.db["jip_sales"]) == 1 and sb.db["jip_sales"][0]["cancelled"], "뒤늦은 해제 반영")

print("jip_deals: 모두 통과" if not fails else f"jip_deals: {fails}건 실패")
raise SystemExit(1 if fails else 0)
