"""금리표 파서 검증. 보금자리론은 2026-09-29, 디딤돌은 2026-12-25 에 받은 본문(samples/hf)으로 돈다."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from home_loan_rates import parse_bogeumjari, parse_didimdol  # noqa: E402

S = Path(__file__).parent / "samples" / "hf"
bad = 0


def check(c, msg):
    global bad
    if not c:
        bad += 1
        print("  FAIL", msg)


b = parse_bogeumjari((S / "bogeumjari.txt").read_text(encoding="utf-8"))
check(b["month"] == "2026-10", f"보금 월 {b['month']}")
check(b["notice"] == "2026-10-01", f"보금 공시일 {b['notice']}")
check(b["terms"] == ["10년", "15년", "20년", "30년", "40년", "50년"], f"만기 {b['terms']}")
names = [r["name"] for r in b["rows"]]
check(names == ["u-보금자리론", "아낌e보금자리론", "t-보금자리론"], f"상품 {names}")
check(b["rows"][0]["rates"] == [5.0, 5.1, 5.15, 5.2, 5.25, 5.3], f"u 금리 {b['rows'][0]['rates']}")
check(b["rows"][1]["rates"][0] == 4.9, "아낌e 10년 4.90")
items = {p["item"]: p["pct"] for p in b["prefs"]}
check(items.get("신혼가구") == 0.3, f"신혼 우대 {items}")
check(items.get("다자녀가구 (3자녀 이상)") == 0.7, "다자녀 3 0.7")
check(items.get("저소득청년") == 0.1, "저소득청년 0.1")
check(items.get("전세사기피해자") == 1.0, "전세사기 1.0")
check(any(e["item"].startswith("규제지역") and e["pct"] == 0.2 for e in b["extras"]), f"가산 {b['extras']}")

def answer(first, n=36):
    """NewBabyGetInform.jsp 의 답 모양. 쓰지 않는 칸은 "null" 로 온다."""
    v = [f"{x:.2f}" for x in first] + ["null"] * (n - len(first))
    return "{arrJson : [{" + ",".join(f'"LOANRATE{i or ""}" : "{x}"' for i, x in enumerate(v)) + "}]}"


GEN = [2.85, 2.95, 3.05, 3.1, 3.2, 3.3, 3.4, 3.45, 3.55, 3.65, 3.75, 3.8, 3.9, 4.0, 4.1, 4.15]
NEW = [2.55, 2.65, 2.75, 2.8, 2.9, 3.0, 3.1, 3.15, 3.25, 3.35, 3.45, 3.5, 3.6, 3.7, 3.8, 3.85]
gen_page = (S / "didimdol_fund.html").read_text(encoding="utf-8")
new_page = (S / "newlywed_fund.html").read_text(encoding="utf-8")
d = parse_didimdol(gen_page, answer(GEN), new_page, answer(NEW))
g = d["general"]
check(g and g["terms"] == ["10년", "15년", "20년", "30년"], f"디딤 만기 {g and g['terms']}")
check(g and [r["band"] for r in g["rows"]] == ["2천만원 이하", "2천만원 초과 ~ 4천만원 이하", "4천만원 초과 ~ 7천만원 이하", "7천만원 초과 ~ 8.5천만원 이하"], f"소득 구간 {g and [r['band'] for r in g['rows']]}")
check(g and g["rows"][0]["rates"] == GEN[:4] and g["rows"][3]["rates"] == GEN[12:], "디딤 금리")
f = d["first_newlywed"]
check(f and len(f["rows"]) == 4 and f["rows"][0]["rates"] == NEW[:4] and f["rows"][3]["rates"] == NEW[12:], f"생애최초신혼 {f}")
check(d["month"] is None and d["notice"] is None, "공시일이 없으면 지어내지 않는다")
check(d["notes"] and "0.2%p" in d["notes"][0], f"지방 차감 {d['notes']}")
check(len(d["prefs"]) == 2 and "15년·180회 이상 0.5%p" in d["prefs"][1], f"우대 {d['prefs']}")
check(d["floor"] and "1.5%" in d["floor"], f"최저금리 {d['floor']}")
# 한 칸이라도 못 받으면 표를 버린다(빈 칸이 0% 로 보이면 안 된다)
check(parse_didimdol(gen_page, answer(GEN[:15]))["general"] is None, "빈 칸이 있으면 None")
check(parse_didimdol("<html></html>", answer(GEN))["general"] is None, "표가 없으면 None")

# ── 저장할 값 짜기: 한쪽을 못 읽으면 그쪽만 지난 표를 둔다(2026-12-26) ──
import home_loan_rates as h  # noqa: E402

B = {"month": "2026-12", "rows": [{"name": "u-보금자리론", "rates": [5.1]}]}
D = {"general": {"terms": ["10년"], "rows": [{"band": "2천만원 이하", "rates": [2.85]}]}, "first_newlywed": None}
PREV = {"ok": True, "checked": "2026-11-24",
        "bogeumjari": {"month": "2026-11", "rows": [{"name": "u-보금자리론", "rates": [5.0]}]},
        "didimdol": {"general": {"terms": ["10년"], "rows": [{"band": "20백만원 이하", "rates": [3.85]}]}}}
v, stale = h.assemble(B, D, None, "2026-12-26")
check(v and stale == [] and v["ok"] and v["checked"] == "2026-12-26", f"둘 다 읽힘 {stale}")
check(v and v["bogeumjari"]["checked"] == "2026-12-26" and v["didimdol"]["checked"] == "2026-12-26", "쪽별 읽은 날")
v, stale = h.assemble(B, None, PREV, "2026-12-26")
check(v and stale == ["디딤돌"], f"디딤돌만 못 읽음 {stale}")
check(v and v["bogeumjari"]["month"] == "2026-12" and v["bogeumjari"]["checked"] == "2026-12-26", "읽힌 쪽은 새 표")
check(v and v["didimdol"]["general"]["rows"][0]["rates"] == [3.85], "못 읽은 쪽은 지난 표 그대로")
check(v and v["didimdol"]["checked"] == "2026-11-24", f"지난 표의 날짜는 지난 저장분의 것 {v and v['didimdol'].get('checked')}")
v2, _ = h.assemble(B, None, v, "2026-12-27")
check(v2 and v2["didimdol"]["checked"] == "2026-11-24" and v2["bogeumjari"]["checked"] == "2026-12-27", "거듭 못 읽어도 읽은 날은 그대로")
v, stale = h.assemble(None, D, PREV, "2026-12-26")
check(v and stale == ["보금자리론"] and v["bogeumjari"]["month"] == "2026-11", f"보금자리론만 못 읽음 {stale}")
check(h.assemble(None, None, PREV, "2026-12-26")[0] is None, "둘 다 못 읽으면 저장하지 않는다")
check(h.assemble(B, None, None, "2026-12-26")[0] is None, "지난 표가 없으면 저장하지 않는다")
check(h.assemble(B, None, {"checked": "2026-11-24", "didimdol": {"general": None}}, "2026-12-26")[0] is None, "지난 표가 비었으면 저장하지 않는다")

# ── 바로 못 읽으면 서울 서버로, 한 번 막힌 누리집은 다시 두드리지 않는다 ──
asked = []
real_relay = h.relay


def refuse(url):
    raise h.requests.ConnectionError("막힘")


h.direct, h.relay = refuse, lambda url: asked.append(url) or "서울에서 읽음"
h.RELAY, h.RELAY_SECRET = "", ""
try:
    h.fetch("https://a.go.kr/x")
    check(False, "서울 서버 설정이 없으면 실패가 그대로 나와야 한다")
except h.requests.RequestException:
    pass
h.RELAY, h.RELAY_SECRET = "https://seoul.example", "k"
check(h.fetch("https://a.go.kr/x") == "서울에서 읽음" and asked == ["https://a.go.kr/x"], f"서울 서버로 넘김 {asked}")
h.direct = lambda url: check(False, "막힌 누리집을 다시 두드렸다") or ""
check(h.fetch("https://a.go.kr/y") == "서울에서 읽음" and len(asked) == 2, "막힌 누리집은 바로 서울 서버로")
h.direct = refuse
check("productgb=H" in (h.fund_rates("H") and asked[-1]), f"금리 칸 주소 {asked[-1]}")


# ── 서울 서버의 답 읽기: 옛 서버(body 없음)면 기다렸다 다시, 누리집이 안 열리면 실패 ──
class Answer:
    def __init__(self, code, out):
        self.status_code, self.ok, self._out = code, code < 400, out

    def json(self):
        return {"out": self._out}


def relay_with(answers):
    left = list(answers)
    h.requests.get = lambda *a, **k: left.pop(0) if left else Answer(200, [{"status": 0, "body": ""}])
    h.time.sleep = lambda s: None
    h._waits_left = 8
    try:
        return real_relay("https://a.go.kr/x")
    except RuntimeError as e:
        return e


check(relay_with([Answer(200, [{"status": 200, "body": "본문"}])]) == "본문", "서울 서버가 읽은 본문")
check(relay_with([Answer(200, [{"status": 200}])] * 3 + [Answer(200, [{"status": 200, "body": "본문"}])]) == "본문", "옛 서버면 기다렸다 다시 묻는다")
check(isinstance(relay_with([Answer(200, [{"status": 200}])] * 20), RuntimeError) and h._waits_left == 0, "옛 서버를 끝없이 기다리지 않는다")
check(isinstance(relay_with([Answer(200, [{"status": 406, "body": "Not Acceptable"}])] * 5), RuntimeError), "서울에서도 거절이면 실패")
check("인증" in str(relay_with([Answer(401, [])])), "인증 거절은 바로 알린다")

print("home_loan_rates 파서: " + ("모두 통과" if bad == 0 else f"{bad}건 실패"))
sys.exit(1 if bad else 0)
