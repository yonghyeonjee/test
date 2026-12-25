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

print("home_loan_rates 파서: " + ("모두 통과" if bad == 0 else f"{bad}건 실패"))
sys.exit(1 if bad else 0)
