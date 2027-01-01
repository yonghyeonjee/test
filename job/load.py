"""
load.py — 국민연금 가입 사업장 내역을 받아 DB 에 넣는다. 달마다 한 번(.github/workflows/job.yml).

  python job/load.py                  # 가장 새 달
  python job/load.py --months 12      # 최근 12달. 오래된 달부터 넣는다(지난 달은 추이와 묶음 통계만)
  python job/load.py --dry            # DB 에 쓰지 않고 받기·검사·요약만
  python job/load.py --file a.csv     # 이미 받은 파일로(시험용). 여러 번 줄 수 있다

넣는 순서(달 하나): nps_monthly → nps_group_stats → (가장 새 달이면) nps_workplaces → nps_finish_month → nps_months.
nps_months 는 맨 끝에 쓴다 — 사이트는 이 표에 있는 달만 "넣은 달"로 본다.
멈추는 때: 줄 수가 모자랄 때, 보험료율 검사가 틀릴 때(nps.check_rate), DB 에 더 새 달이 이미 있는데 사업장 표를 덮으려 할 때.

환경변수: SUPABASE_URL, SUPABASE_SERVICE_KEY(쓰기). --dry 는 SUPABASE_ANON_KEY 만 있어도 된다(기준값을 읽는다).
받은 파일은 --data 폴더(기본: 임시 폴더)에 두고 끝나면 지운다. 저장소에 넣지 않는다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import nps  # noqa: E402
from db import Db, DbError  # noqa: E402

MIN_ROWS = 400_000   # 등록 사업장은 55만 곳 안팎이다. 이보다 적으면 파일이 잘린 것이다


def notice(msg: str) -> None:
    """GitHub Actions 의 실행 요약에 남는다(기록을 열지 않아도 보인다). 다른 곳에서는 그냥 찍힌다."""
    print(f"::notice::{msg}")


def prepare(path: Path, params: list[dict]) -> dict:
    """파일 하나를 읽어 넣을 줄들을 만든다. 검사에 걸리면 SystemExit."""
    rows = list(nps.read(path))
    if len(rows) < MIN_ROWS:
        sys.exit(f"{path.name}: 등록 사업장이 {len(rows)}줄뿐이다(건너뛴 줄 {nps.read.skipped})")
    yms = {r.ym for r in rows}
    if len(yms) != 1:
        sys.exit(f"{path.name}: 자료월이 섞여 있다 {sorted(yms)[:5]}")
    ym = yms.pop()
    rate, cap = nps.pick_param(params, "rate", ym), nps.pick_param(params, "income_cap", ym)
    chk = nps.check_rate(rows, rate, cap)
    if not chk["ok"]:
        sys.exit(f"{ym}: 보험료율·상한이 파일과 맞지 않는다. 기준값 {rate} × {int(cap)} = {chk['expected']}, "
                 f"파일의 1인당 고지액 최댓값 {chk['observed']}. nps_params 에 새 줄을 넣은 뒤 다시 돌릴 것")
    keys = nps.assign_keys(rows)
    if len({r.wkey for r in rows}) != len(rows):
        sys.exit(f"{ym}: 사업장 키가 겹친다")
    stats, top = nps.group_stats(rows, rate)
    return {"ym": ym, "rate": rate, "cap": int(cap), "rows": rows, "stats": stats, "top": top, "keys": keys,
            "subs": sum(r.subs for r in rows), "skipped": nps.read.skipped}


def db_date(s: str) -> str | None:
    """DB 에 넣을 날짜. 파일에는 '0000-01-01' 같은 없는 날짜가 섞여 있다 — 그런 것은 비운다(사업장 키에는 파일의 글자를 그대로 쓴다)."""
    try:
        return s if s and dt.date.fromisoformat(s).year >= 1900 else None
    except ValueError:
        return None


def workplace_rows(p: dict) -> list[dict]:
    out = []
    limit = p["cap"] * nps.CAP_RATIO
    for r in p["rows"]:
        pay = nps.estimate(r.amount, r.subs, p["rate"])
        out.append({
            "wkey": r.wkey, "ym": r.ym, "name": r.name, "name_key": nps.name_key(r.name), "bizno6": r.bizno6, "kind": r.kind,
            "zip": r.zip or None, "addr_jibun": r.addr_jibun or None, "addr_road": r.addr_road or None,
            "bdong": r.bdong or None, "hdong": r.hdong or None, "sido": r.sido, "sigungu": r.sigungu,
            "ind_code": r.ind_code or None, "ind_name": r.ind_name or None,
            "applied": db_date(r.applied), "rejoined": db_date(r.rejoined),
            "subs": r.subs, "amount": r.amount, "joined": r.joined, "lost": r.lost,
            "pay": pay, "pay_capped": pay is not None and pay >= limit, "ind_top_pct": p["top"].get(r.wkey)})
    return out


def monthly_rows(p: dict) -> list[dict]:
    return [{"wkey": r.wkey, "ym": r.ym, "subs": r.subs, "amount": r.amount, "joined": r.joined, "lost": r.lost} for r in p["rows"]]


def left_to_put(db: Db, table: str, ym: int, rows: list[dict], resume: bool) -> list[dict]:
    """이 달 값으로 이미 들어가 있는 줄을 뺀 나머지. 넣다가 멈춘 달을 다시 돌릴 때 처음부터 다시 쓰지 않게 한다
    (같은 파일이면 같은 줄이다). 이미 있는 줄을 읽지 못하면 모두 넣는다."""
    if not resume:
        return rows
    try:
        have = db.keys(table, "wkey", f"ym=eq.{ym}")
    except DbError as e:
        print(f"{table}: 이미 있는 줄을 읽지 못해 모두 넣는다({str(e)[:100]})", flush=True)
        return rows
    if have:
        print(f"{table}: {ym} 줄이 이미 {len(have)}개 있다. 나머지만 넣는다", flush=True)
    return [r for r in rows if r["wkey"] not in have]


def save(db: Db, p: dict, label: str, workplaces: bool, resume: bool = True) -> None:
    """workplaces: 사업장 표(nps_workplaces)도 이 달로 바꿀지. 이번에 넣는 달 가운데 가장 새 달이고 DB 의 달보다 옛것이 아닐 때만.
    같은 DB 를 다른 사이트들도 쓴다. 줄이 넓고 색인이 많은 사업장 표는 작은 묶음으로 둘씩만 넣는다."""
    ym, t0 = p["ym"], time.time()
    # 묶음 통계는 달마다 줄을 다 넣은 뒤에 쓴다. 이 달의 통계가 있으면 달마다 줄은 이미 다 들어간 것이다.
    if resume and db.select("nps_group_stats", f"select=ym&ym=eq.{ym}&kind=eq.all&limit=1"):
        print(f"nps_monthly: {ym} 은 이미 다 들어가 있다", flush=True)
    else:
        db.upsert("nps_monthly", monthly_rows(p), "wkey,ym", chunk=2000, workers=2)
    db.upsert("nps_group_stats", [{"ym": ym, **s} for s in p["stats"]], "ym,kind,code,sido", chunk=1000, workers=2)
    gone = None
    if workplaces:
        db.upsert("nps_workplaces", left_to_put(db, "nps_workplaces", ym, workplace_rows(p), resume), "wkey", chunk=500, workers=2)
        gone = db.rpc("nps_finish_month", {"p_ym": ym})
    db.upsert("nps_months", [{"ym": ym, "rate": p["rate"], "income_cap": p["cap"], "workplaces": len(p["rows"]),
                              "subs": p["subs"], "source": label}], "ym")
    notice(f"{ym} 넣음: 사업장 {len(p['rows'])}곳, 가입자 {p['subs']}명, 묶음 {len(p['stats'])}줄"
           + (f", 사업장 표에서 지운 줄 {gone}" if gone is not None else ", 사업장 표는 그대로(지난 달)")
           + f" ({time.time() - t0:.0f}초)")


def summary(p: dict) -> str:
    a = next(s for s in p["stats"] if s["kind"] == "all")
    kinds: dict[str, int] = {}
    for s in p["stats"]:
        kinds[s["kind"]] = kinds.get(s["kind"], 0) + 1
    return (f"{p['ym']}: 등록 {len(p['rows'])}곳, 가입자 {p['subs']}명, 보험료율 {p['rate']}, 상한 {p['cap']}, 키 {p['keys']}, "
            f"전체 평균 {a['mean']} / 가중 {a['mean_w']} / 중앙 {a['median']} / 가중 중앙 {a['median_w']} / 최빈 {a['mode']} / 가중 최빈 {a['mode_w']}, "
            f"묶음 {kinds}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--months", type=int, default=1, help="가장 새 달부터 거꾸로 몇 달")
    ap.add_argument("--dry", action="store_true", help="DB 에 쓰지 않는다")
    ap.add_argument("--file", action="append", default=[], help="이미 받은 CSV(시험용)")
    ap.add_argument("--data", default="", help="받은 파일을 둘 폴더. 비우면 임시 폴더")
    ap.add_argument("--force", action="store_true", help="이미 넣은 달도 다시 넣는다")
    a = ap.parse_args()

    db = Db.from_env(write=not a.dry)
    if db is None:
        sys.exit("SUPABASE_URL 과 열쇠(SUPABASE_SERVICE_KEY, --dry 면 SUPABASE_ANON_KEY 도 된다)가 없다")
    params = db.select("nps_params", "select=key,effective_from,value")
    if not params:
        sys.exit("nps_params 가 비어 있다(sql/030_nps_workplaces.sql 을 넣었는지 볼 것)")
    done = {m["ym"]: m["source"] for m in db.select("nps_months", "select=ym,source")}   # 끝까지 넣은 달(nps_months 는 맨 마지막에 쓴다)
    newest_in_db = max(done, default=0)

    with tempfile.TemporaryDirectory() as tmp:
        def fetched():
            """받을 파일을 하나씩(오래된 달부터). 한 달을 받고 넣은 뒤 다음 달을 받는다."""
            op = nps.opener()
            listed = nps.files(op)[:a.months]
            print("받을 파일:", [f["label"] for f in listed], flush=True)
            folder = Path(a.data or tmp)
            for f in reversed(listed):
                if not a.dry and not a.force and (done.get(f["ym"]) == f["label"] or (f is not listed[0] and f["ym"] in done)):
                    # 지난 달은 바뀌지 않는다. 가장 새 달은 같은 이름의 파일을 이미 넣었으면 건너뛴다(새 파일은 이름의 날짜가 바뀐다).
                    (notice if f is listed[0] else print)(f"건너뜀(이미 넣은 파일): {f['label']}")
                    continue
                dest = folder / f"nps_{f['ym']}.csv"
                if not dest.exists():
                    t0 = time.time()
                    nps.download(f["uddi"], dest, op)
                    print(f"받음: {f['label']} {dest.stat().st_size // 1_000_000}MB ({time.time() - t0:.0f}초)", flush=True)
                yield dest, f["label"], f is listed[0]

        local = [(Path(f), Path(f).name, i == len(a.file) - 1) for i, f in enumerate(a.file)]   # 적은 차례의 마지막이 가장 새 달
        for path, label, newest_of_run in (local if a.file else fetched()):
            p = prepare(path, params)
            print(summary(p), flush=True)
            if not a.dry:
                save(db, p, label, newest_of_run and p["ym"] >= newest_in_db, resume=not a.force)
                newest_in_db = max(newest_in_db, p["ym"])
            del p
            if not a.file and not a.data:
                path.unlink()
    print("끝")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if e.code not in (None, 0):
            print(f"::error::{e.code}")
        raise
    except Exception as e:  # 실행 요약에 까닭이 남게 한다
        print(f"::error::{type(e).__name__}: {str(e)[:300]}")
        raise
