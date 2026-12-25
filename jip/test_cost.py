"""cost.py 시험. cases.json 의 문제를 푼다 — 같은 문제를 site/calc.js 도 푼다(test_calc.mjs)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import cost  # noqa: E402

cases = json.loads((Path(__file__).parent / "cases.json").read_text(encoding="utf-8"))
P = cases["params"]
fails = 0


def ok(cond, name):
    global fails
    if not cond:
        fails += 1
        print("실패:", name)


def same(got, want) -> bool:
    if want is None or got is None:
        return got is None and want is None
    if isinstance(want, dict):
        return isinstance(got, dict) and set(got) == set(want) and all(same(got[k], want[k]) for k in want)
    if isinstance(want, (list, str)):
        return got == want
    return abs(got - want) <= 1e-6 * abs(want) + 1e-9


def arg(a):
    if isinstance(a, str) and a.startswith("$"):
        v = P
        for k in a[1:].split("."):
            v = v[k]
        return v
    return a


for name, fn, args, want in cases["basic"]:
    fn, _, field = fn.partition(".")
    got = getattr(cost, fn)(*map(arg, args))
    ok(same(got[field] if field else got, want), name)

for name, a, want in cases["scenario"]:
    wolse = (a["wolseDeposit"], a["wolseMonthly"]) if a["wolseMonthly"] is not None else None
    sc = cost.scenario(P, a["price"], a["area"], a["jeonse"], wolse, a["equity"], a.get("years"), a.get("growth"))
    got = {
        "costs": {k: {"total": c["total"], "loan": c["loan"], "items": c["items"]} for k, c in sc["costs"].items()},
        "ranking": sc["ranking"], "best": sc["best"], "breakEven": sc["breakEven"], "threshold": sc["threshold"],
        "limit": sc.get("limit"), "short": sc.get("short", 0), "inputs": {"years": sc["inputs"]["years"], "growth": sc["inputs"]["growth"]},
    }
    ok(same(got, want), name)

try:
    cost.buy_cost({"years": 0, "equity": 0, "depositRate": 0}, {})
    ok(False, "기간 0 은 받지 않는다")
except ValueError:
    pass

print("cost: 실패", fails)
sys.exit(1 if fails else 0)
