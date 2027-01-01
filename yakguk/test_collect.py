"""약국·병원 수집기 검증. 네트워크 없이 돈다. 응답 글은 API 설명의 칸 이름으로 지어낸 것이다(실제 응답 아님)."""
import datetime as dt
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import collect as y  # noqa: E402

bad = 0


def eq(got, want, msg):
    global bad
    if got != want:
        bad += 1
        print(f"  FAIL {msg}: {got!r} != {want!r}")


def fails(fn, exc, msg):
    global bad
    try:
        fn()
    except exc:
        return
    bad += 1
    print(f"  FAIL {msg}: 오류가 나야 한다")


# 주소
for addr, want in {
    "서울특별시 강남구 테헤란로 1, 2층 (역삼동, 어느빌딩)": ("서울특별시", "강남구", "역삼동"),
    "경기도 성남시 분당구 불정로 1 (정자동)": ("경기도", "성남시 분당구", "정자동"),
    "강원도 홍천군 홍천읍 신장대로 1": ("강원특별자치도", "홍천군", "홍천읍"),
    "세종특별자치시 한누리대로 1 (나성동)": ("세종특별자치시", None, "나성동"),
    "세종특별자치시 조치원읍 으뜸길 1": ("세종특별자치시", None, "조치원읍"),
    "광주광역시 북구 용봉로 1 (용봉동": ("전남광주통합특별시", "북구", "용봉동"),
    "경기도 광주시 경안로 1 (경안동)": ("경기도", "광주시", "경안동"),
    "서울특별시 종로구 종로 1 (종로5가)": ("서울특별시", "종로구", "종로5가"),
    "부산광역시 중구 중앙대로 1 (1층)": ("부산광역시", "중구", None),
    "": (None, None, None),
}.items():
    eq(y.parse_area(addr), want, f"주소 {addr}")

# 시간
eq(y.parse_hours({"dutyTime1s": "0900", "dutyTime1c": "1800", "dutyTime6s": "900", "dutyTime6c": "2600",
                  "dutyTime7s": "", "dutyTime7c": "", "dutyTime8s": "1000"}),
   {"1": ["0900", "1800"], "6": ["0900", "2600"]}, "요일별 시간")
eq(y.parse_hours({"dutyTime1s": "0000", "dutyTime1c": "2400"}), {"1": ["0000", "2400"]}, "하루 종일")
eq(y.parse_hours({"dutyTime1s": "0970", "dutyTime1c": "1800", "dutyTime2s": "0000", "dutyTime2c": "0000"}), {}, "말이 안 되는 시간")

# 응답
OK = """<response><header><resultCode>00</resultCode><resultMsg>NORMAL SERVICE.</resultMsg></header><body><items>
<item><hpid>C1</hpid><dutyName>가약국</dutyName><dutyAddr>서울특별시 중구 을지로 1 (을지로1가)</dutyAddr>
<dutyTel1>02-0</dutyTel1><dutyTel3>02-9</dutyTel3><wgs84Lat>37.5</wgs84Lat><wgs84Lon>127.0</wgs84Lon></item>
<item><hpid></hpid><dutyName>이름만</dutyName></item></items><totalCount>2</totalCount></body></response>"""
rows, total = y.parse_xml(OK)
eq((len(rows), total), (2, 2), "응답 줄 수")
p = y.to_place("pharmacy", rows[0], "t")
eq((p["source_id"], p["dong"], p["lat"], p["lng"], p["tel"], p["hours"]), ("C1", "을지로1가", 37.5, 127.0, "02-0", {}), "약국 줄")
eq(y.to_place("emergency", rows[0], "t")["tel"], "02-9", "응급실 전화")
eq(y.to_place("pharmacy", rows[1], "t"), None, "기관 ID 없음")
eq(y.to_place("pharmacy", {**rows[0], "wgs84Lat": "0"}, "t")["lng"], None, "좌표 한쪽이 틀리면 둘 다 비운다")
fails(lambda: y.parse_xml("<OpenAPI_ServiceResponse><cmmMsgHeader><returnAuthMsg>SERVICE_KEY_IS_NOT_REGISTERED_ERROR"
                          "</returnAuthMsg><returnReasonCode>30</returnReasonCode></cmmMsgHeader></OpenAPI_ServiceResponse>"),
      y.ApiError, "활용신청 안 된 키")

# 공휴일
eq(y.to_holidays([
    {"locdate": "20250505", "isHoliday": "Y", "dateName": "어린이날"},
    {"locdate": "20250505", "isHoliday": "Y", "dateName": "부처님오신날"},
    {"locdate": "20250717", "isHoliday": "N", "dateName": "제헌절"},
]), [{"day": "2025-05-05", "name": "어린이날·부처님오신날"}], "공휴일")

# 쪽 넘기기: 덜 받으면 멈춘다
real = y.fetch
pages = {1: [{"a": 1}] * 2, 2: [{"a": 1}]}
y.fetch = lambda key, path, pageNo, numOfRows: (pages.get(pageNo, []), 3)
eq(len(y.fetch_all("k", "p")), 3, "두 쪽 모으기")
pages.pop(2)
y.EMPTY_WAIT = 0
fails(lambda: y.fetch_all("k", "p"), RuntimeError, "덜 받음")
# 포털이 중간에 "0건, 전체 0건"으로 답해도 끝난 줄 알지 않는다: 같은 쪽을 다시 부른다
calls = []


def flaky(key, path, pageNo, numOfRows):
    calls.append(pageNo)
    if pageNo == 2 and calls.count(2) < 3:
        return [], 0
    return {1: [{"a": 1}] * 2, 2: [{"a": 1}]}.get(pageNo, []), 3


y.fetch = flaky
eq(len(y.fetch_all("k", "p")), 3, "빈 답 뒤에 다시 불러 모으기")
eq(calls, [1, 2, 2, 2], "빈 쪽은 같은 쪽을 다시")
# 끝내 비어 있으면 덜 받은 것으로 보고 멈춘다(11,000곳만 넣고 성공으로 끝나던 일)
y.fetch = lambda key, path, pageNo, numOfRows: ([{"a": 1}] * 2, 5) if pageNo == 1 else ([], 0)
fails(lambda: y.fetch_all("k", "p"), RuntimeError, "빈 답이 이어지면 실패")
y.fetch = lambda key, path, pageNo, numOfRows: ([], 0)
fails(lambda: y.fetch_all("k", "p"), RuntimeError, "처음부터 0건이면 실패")
# 받는 사이 자료가 줄어 한두 건 모자라면 받은 대로 쓴다(79,045건 가운데 79,044건에 멈추던 일). 한 쪽이 빠지면 실패
big = {1: [{"a": 1}] * 1000, 2: [{"a": 1}] * 1000, 3: [{"a": 1}] * 44}
y.fetch = lambda key, path, pageNo, numOfRows: (big.get(pageNo, []), 2045)
eq(len(y.fetch_all("k", "p")), 2044, "한 건 모자라면 받은 대로")
big.pop(2)
fails(lambda: y.fetch_all("k", "p"), RuntimeError, "한 쪽 빠지면 실패")
big[2] = [{"a": 1}] * 1000
y.fetch = lambda key, path, pageNo, numOfRows: (big.get(pageNo, []), 2060)
fails(lambda: y.fetch_all("k", "p"), RuntimeError, "열 건 넘게 모자라면 실패")
y.fetch = lambda *a, **k: ([], 0)
fails(lambda: y.fetch_holidays("k", dt.date(2026, 12, 25)), RuntimeError, "올해 공휴일 없음")
y.fetch = real

eq(y.mask("x?serviceKey=a%2Fb&p=1 a/b", "a/b"), "x?serviceKey=***&p=1 ***", "키 가리기")


# 지우기: 많이 사라졌으면 지우지 않는다
class FakeDb:
    def __init__(self, old):
        self.old, self.deleted, self.count = old, False, old

    def delete(self):
        self.deleted = True
        return self

    def __getattr__(self, _):
        return lambda *a, **k: self


db = FakeDb(5)
y.save_places(db, "pharmacy", [{}] * 100, "t")
eq(db.deleted, True, "없어진 곳 지우기")
db = FakeDb(50)
fails(lambda: y.save_places(db, "pharmacy", [{}] * 100, "t"), RuntimeError, "많이 사라짐")
eq(db.deleted, False, "많이 사라지면 그대로 둔다")


# DB 가 바쁘면 쉬었다 다시 하고, 다시 해도 안 될 탈은 바로 올린다
class DbErr(Exception):
    def __init__(self, code):
        self.code = code


class Flaky:
    def __init__(self, *codes):
        self.codes, self.n = list(codes), 0

    def execute(self):
        self.n += 1
        if self.codes:
            raise DbErr(self.codes.pop(0))
        return "됨"


naps, real_sleep = [], y.time.sleep
y.time.sleep = naps.append
q = Flaky("57014", 502)
eq((y.db_call(lambda: q), q.n, naps), ("됨", 3, list(y.DB_WAITS[:2])), "시간 초과·502 뒤에 다시 해서 됨")
q = Flaky("42501")
fails(lambda: y.db_call(lambda: q), DbErr, "권한 탈")
eq(q.n, 1, "권한 탈은 다시 하지 않는다")
q = Flaky(*["57014"] * 9)
fails(lambda: y.db_call(lambda: q), DbErr, "끝내 안 되면 올린다")
eq(q.n, len(y.DB_WAITS) + 1, "정한 만큼만 다시 한다")
y.time.sleep = real_sleep

print("yakguk 수집기: " + ("모두 통과" if bad == 0 else f"{bad}건 실패"))
sys.exit(1 if bad else 0)
