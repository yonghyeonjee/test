"""
build.py — DB 의 국민연금 사업장 통계와 채용 집계를 읽어 사이트를 HTML 파일로 만들어 낸다. 서버에서 도는 앱은 없다.

  python job/build.py                   # job/out 에 만든다(SUPABASE_URL, SUPABASE_ANON_KEY)
  python job/build.py --out 다른폴더
  python job/build.py --companies 200   # 회사 쪽을 직원 많은 순으로 200곳만(시험용)

읽는 것(모두 누구나 읽을 수 있는 표다. 공개 열쇠로 읽는다):
  nps_months, nps_group_stats, nps_workplaces(직원 300명 이상(pages.INDEX_MIN_SUBS)과 묶음별 상위), nps_monthly(그 회사들의 달마다 수),
  job_post_daily_mv·job_post_monthly·job_post_yearly(채용 집계. 못 읽으면 채용 동향 없이 만든다)
만드는 것은 pages.py 머리말에 있다. 여기는 읽고, 파일로 쓰고, 자료가 비었을 때 빈 사이트로 덮어쓰지 않게 막는 일만 한다.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import sys
import time
import urllib.parse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import pages  # noqa: E402
from db import Db  # noqa: E402

HERE = Path(__file__).parent
KST = dt.timezone(dt.timedelta(hours=9))
PAGE = 1000
WORKERS = 6
ASSETS = ("style.css", "app.js", "favicon.svg", "og.png")
MIN_WORKPLACES = 400_000   # 넣은 달의 사업장이 이보다 적으면 만들지 않는다
YEAR_MIN = 10_000          # 한 해 공고가 이보다 적은 해와 그 앞은 해마다 그림에서 뺀다
COLS = "wkey,ym,name,kind,addr_jibun,addr_road,sido,sigungu,ind_name,applied,subs,amount,joined,lost,pay,pay_capped,ind_top_pct"
LIST_COLS = "wkey,name,sido,sigungu,ind_name,subs,pay,pay_capped"


def q(v: str) -> str:
    return urllib.parse.quote(v, safe="")


def read_all(db: Db, table: str, query: str, order: str) -> list[dict]:
    """끝까지 읽는다(한 번에 1000줄, 자리 옮기며)."""
    out, off = [], 0
    while True:
        got = db.select(table, f"{query}&order={order}&limit={PAGE}&offset={off}")
        out += got
        if len(got) < PAGE:
            return out
        off += PAGE


def load_jobs(db: Db, today: dt.date) -> dict | None:
    try:
        yearly = defaultdict(int)
        by_source = defaultdict(int)
        for r in db.select("job_post_yearly", "select=year,source,n&dim=eq.all&order=year"):
            yearly[r["year"]] += r["n"]
            by_source[(r["year"], r["source"])] += r["n"]
        first = (today.replace(day=1) - dt.timedelta(days=365 * 3)).replace(day=1)
        monthly = defaultdict(int)
        # 이번 달과 오늘은 아직 다 차지 않았다. 달·날 그림에서는 뺀다(해 그림에는 "지금까지"라고 적는다).
        for r in db.select("job_post_monthly", f"select=month,n&dim=eq.all&month=gte.{first}&month=lt.{today.replace(day=1)}&order=month"):
            monthly[r["month"][:7]] += r["n"]
        daily = defaultdict(int)
        for r in db.select("job_post_daily_mv", f"select=day,n&dim=eq.all&day=gte.{today - dt.timedelta(days=42)}&day=lt.{today}&order=day"):
            daily[r["day"]] += r["n"]
        days = [(today - dt.timedelta(days=i)).isoformat() for i in range(42, 0, -1)]
        since = (today.replace(day=1) - dt.timedelta(days=365)).replace(day=1)
        dims: dict[str, list] = {}
        for dim in ("hire", "region", "sector", "recruit"):
            agg = defaultdict(int)
            for r in read_all(db, "job_post_monthly", f"select=val,n&dim=eq.{dim}&month=gte.{since}", "month,source,val"):
                agg[r["val"]] += r["n"]
            dims[dim] = sorted(agg.items(), key=lambda x: -x[1])
        # 해마다의 수는 공고가 꾸준히 쌓인 해부터만 보인다(그 앞은 드문드문 남은 것이라 견줄 수 없다).
        years = sorted(yearly.items())
        if today.month == 1:   # 새해 첫 달에는 올해 막대가 며칠 치뿐이다. 한 달이 다 찰 때까지 지난해까지만 보인다
            years = [(y, n) for y, n in years if y < today.year]
        while len(years) > 1 and any(n < YEAR_MIN for _, n in years[:-1]):
            years = years[next(i for i, (_, n) in enumerate(years[:-1]) if n < YEAR_MIN) + 1:]
        if not years or len(monthly) < 2:
            return None
        # 출처별 수도 같은 해들만 센다 — 맨 위 합계와 맞아야 한다.
        shown = {y for y, _ in years}
        sources = defaultdict(int)
        for (y, s), n in by_source.items():
            if y in shown:
                sources[s] += n
        return {"yearly": years[-12:], "monthly": sorted(monthly.items()), "daily": [(d, daily.get(d, 0)) for d in days],
                "dims": dims, "sources": sorted(sources.items(), key=lambda x: -x[1]), "total": sum(n for _, n in years), "since": years[0][0],
                "this_year": today.year}
    except Exception as e:
        print(f"채용 집계를 읽지 못했다({type(e).__name__}: {str(e)[:120]}). 채용 동향 없이 만든다")
        return None


def load(db: Db, today: dt.date, limit: int = 0) -> dict:
    months = {m["ym"]: m for m in db.select("nps_months", "select=ym,rate,income_cap,workplaces,subs&order=ym")}
    if not months:
        sys.exit("nps_months 가 비어 있다")
    ym = max(months)
    if months[ym]["workplaces"] < MIN_WORKPLACES:
        sys.exit("자료가 모자라 만들지 않았다")
    stats = read_all(db, "nps_group_stats", "select=*&kind=neq.industry_sido", "ym,kind,code,sido")
    stats += read_all(db, "nps_group_stats", f"select=*&kind=eq.industry_sido&ym=eq.{ym}&n=gte.{pages.MIN_GROUP}", "code,sido")
    now = [s for s in stats if s["ym"] == ym]

    floor = pages.INDEX_MIN_SUBS
    if limit:
        companies = db.select("nps_workplaces", f"select={COLS}&order=subs.desc,wkey&limit={limit}")
    else:
        companies = read_all(db, "nps_workplaces", f"select={COLS}&subs=gte.{floor}", "wkey")

    jobs = [(("all", ""), f"select={LIST_COLS}&order=subs.desc,wkey&limit={pages.TOP}")]
    jobs += [(("industry", s["code"]), f"select={LIST_COLS}&ind_name=eq.{q(s['code'])}&order=subs.desc,wkey&limit={pages.TOP}")
             for s in now if s["kind"] == "industry" and s["median"]]
    jobs += [(("sigungu", s["code"]), f"select={LIST_COLS}&sigungu=eq.{s['code']}&order=subs.desc,wkey&limit={pages.TOP}") for s in now if s["kind"] == "sigungu"]
    jobs += [(("sido", s["code"]), f"select={LIST_COLS}&sido=eq.{s['code']}&order=subs.desc,wkey&limit={pages.TOP}") for s in now if s["kind"] == "sido"]
    if limit:
        jobs = jobs[:1] + jobs[1:60]
    with ThreadPoolExecutor(WORKERS) as pool:
        top = dict(zip((k for k, _ in jobs), pool.map(lambda j: db.select("nps_workplaces", j[1]), jobs)))

    keys = [c["wkey"] for c in companies]
    parts = [keys[i:i + 60] for i in range(0, len(keys), 60)]   # 60곳 × 13달이면 한 번에 받는 1000줄 안이다
    history: dict[int, list] = defaultdict(list)
    with ThreadPoolExecutor(WORKERS) as pool:
        for got in pool.map(lambda p: db.select("nps_monthly", "select=wkey,ym,subs,amount,joined,lost&wkey=in.(" + ",".join(map(str, p)) + f")&ym=gte.{ym - 100}&limit={PAGE}"), parts):
            for h in got:
                history[h["wkey"]].append(h)
    return {"months": months, "stats": stats, "companies": companies, "history": history, "top": top, "jobs": load_jobs(db, today)}


def build(d: dict, out: Path, today: dt.date, db: tuple[str, str] = ("", "")) -> dict:
    if out.exists():
        if not (out / ".job").exists() and any(out.iterdir()):
            raise SystemExit(f"{out} 은 이 스크립트가 만든 폴더가 아니라 지우지 않았다")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / ".job").touch()
    for name in ASSETS:
        if (HERE / "site" / name).exists():
            shutil.copyfile(HERE / "site" / name, out / name)
    (out / "db.js").write_text("export default " + pages.js(list(db)) + ";\n", encoding="utf-8", newline="\n")
    urls, n, hidden = [], 0, 0
    for path, text, index in pages.render_all(d, today):
        f = out / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8", newline="\n")
        n += 1
        if index and path.endswith("index.html"):
            urls.append((path[:-len("index.html")].rstrip("/"), today))
        else:
            hidden += 1
    (out / "sitemap.xml").write_text(pages.sitemap(urls), encoding="utf-8", newline="\n")
    (out / "robots.txt").write_text(pages.ROBOTS, encoding="utf-8", newline="\n")
    files = [f for f in out.rglob("*") if f.is_file()]
    return {"pages": n, "in_sitemap": len(urls), "not_indexed": hidden, "files": len(files), "mb": round(sum(f.stat().st_size for f in files) / 1e6, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--companies", type=int, default=0, help="회사 쪽을 직원 많은 순으로 이만큼만(시험용)")
    a = ap.parse_args()
    base, key = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_ANON_KEY"]
    today = dt.datetime.now(KST).date()
    t0 = time.time()
    d = load(Db(base, key), today, a.companies)
    print(f"읽음: 달 {len(d['months'])}, 묶음 {len(d['stats'])}, 회사 {len(d['companies'])}, 상위 목록 {len(d['top'])}, 채용 {'있음' if d['jobs'] else '없음'} ({time.time() - t0:.0f}초)")
    print("만듦:", build(d, Path(a.out), today, (base, key)), f"({time.time() - t0:.0f}초)")


if __name__ == "__main__":
    main()
