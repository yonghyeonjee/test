"""
build.py — DB 의 실거래가를 읽어 매매·전세·월세 비교 사이트를 HTML 파일로 만들어 낸다. 서버에서 도는 앱은 없다.

  python jip/build.py                 # jip/out 에 만든다(SUPABASE_URL, SUPABASE_ANON_KEY)
  python jip/build.py --out 다른폴더
  python jip/build.py --gu 11680      # 한 구만(시험용. 시·도 이름이나 코드를 쉼표로 여럿 적을 수 있다)

읽는 것: jip_complexes, jip_sales, jip_rents, jip_params (모두 누구나 읽을 수 있는 표다. 공개 열쇠로 읽는다).
        나라지원의 housing_counts()(주거 지원사업 건수. 읽기만 한다. 못 읽으면 건수 없이 만든다).
만드는 것은 pages.py 머리말에 있다. 여기는 읽고, 파일로 쓰고, 자료가 비었을 때 빈 사이트로 덮어쓰지 않게 막는 일만 한다.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import shutil
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import blog
import pages
from jip_deals import MAX_AREA, REGIONS, pick_codes
from stats import Rent, Sale

HERE = Path(__file__).parent
KST = dt.timezone(dt.timedelta(hours=9))
PAGE = 1000      # PostgREST 가 한 번에 주는 줄 수
WORKERS = 6
ASSETS = ("app.js", "calc.js", "style.css", "favicon.svg", "favicon.ico", "apple-touch-icon.png", "og.png", "find.js", "visit.js", "admin.js", "admin.css",
          "saved.js", "search.js", "compare.js", "icons.svg", "og-find.png", "og-price.png", "og-compare.png", "og-ratio.png", "og-convert.png", "og-support.png", "og-method.png",
          *sorted(f"img/{x.name}" for x in (HERE / "site" / "img").glob("*.svg")))
PARAM_KEYS = ("rates", "acquisition", "brokerage", "propertyTax", "guaranteeFeeRate", "taxCredit", "mortgage",
              "conversionCap", "defaults")
MIN_ROWS = {"jip_complexes": 5000, "jip_sales": 80000, "jip_rents": 300000}  # 서울만 있을 때의 수. 이보다 적으면 만들지 않는다


# ── 읽기 ──────────────────────────────────────────────────────────────────

def get(session, url: str, params: list[tuple[str, str]], accept: str) -> str:
    waits = (2, 5, 15, 30, 60)   # DB 는 다른 사이트와 같이 쓴다. 저쪽이 큰 자료를 넣는 동안은 몇 분씩 느리다
    for attempt in range(len(waits) + 1):
        try:
            r = session.get(url, params=params, headers={"Accept": accept}, timeout=60)
            r.raise_for_status()
            r.encoding = "utf-8"
            return r.text
        except Exception:
            if attempt == len(waits):
                raise
            time.sleep(waits[attempt])
    raise AssertionError


def read_table(session, base: str, table: str, cols: str, where: list[tuple[str, str]] | None = None) -> list[list[str]]:
    """표를 끝까지 읽는다. id 로 구간을 나눠 여럿이 함께 받고, 구간 안에서는 마지막 id 뒤부터 이어 받는다. cols 는 id 로 시작한다."""
    url = f"{base}/rest/v1/{table}"
    top = json.loads(get(session, url, [("select", "id"), ("order", "id.desc"), ("limit", "1")], "application/json"))
    if not top:
        return []
    step = max(PAGE, -(-top[0]["id"] // (WORKERS * 4)))

    def part(lo: int) -> list[list[str]]:
        out, last = [], lo
        while True:
            q = [("select", cols), ("order", "id"), ("limit", str(PAGE)), ("id", f"gt.{last}"), ("id", f"lte.{lo + step}")] + (where or [])
            got = list(csv.reader(io.StringIO(get(session, url, q, "text/csv"))))[1:]
            out += got
            if len(got) < PAGE:
                return out
            last = int(got[-1][0])

    with ThreadPoolExecutor(WORKERS) as pool:
        return [row for chunk in pool.map(part, range(0, top[0]["id"], step)) for row in chunk]


def truthy(s: str) -> bool:
    return s in ("t", "true", "True")


def whole(s: str) -> int | None:
    return int(s) if s not in ("", None) else None


def load_support(session, base: str) -> list[dict]:
    """나라지원의 주거 지원사업 건수(대상 × 종류 × 시·도). 못 읽어도 사이트는 만든다."""
    try:
        r = session.post(f"{base}/rest/v1/rpc/housing_counts", json={}, timeout=30)
        r.raise_for_status()
        return [x for x in r.json() if x.get("who") and x.get("kind")]
    except Exception as e:
        print(f"지원사업 건수를 읽지 못했다({type(e).__name__}). 건수 없이 만든다")
        return []


def load(base: str, key: str, gu: list[str] | None = None) -> tuple[list[dict], dict[int, tuple[list, list]], list[dict], dict[str, int], list[dict]]:
    import requests
    s = requests.Session()
    s.headers.update({"apikey": key})
    where = [("sigungu_code", "in.(" + ",".join(gu) + ")")] if gu else None
    comp = [dict(zip(("id", "apt_seq", "name", "sigungu_code", "dong", "jibun", "build_year"), r))
            for r in read_table(s, base, "jip_complexes", "id,apt_seq,name,sigungu_code,dong,jibun,build_year", where)]
    for c in comp:
        c["id"], c["build_year"] = int(c["id"]), whole(c["build_year"])
    ids = {c["id"] for c in comp}
    mine = [("complex_id", "in.(" + ",".join(map(str, sorted(ids))) + ")")] if gu else None  # 한 구만 만들 때는 그 구의 거래만 읽는다
    deals: dict[int, tuple[list, list]] = defaultdict(lambda: ([], []))
    n = {"jip_complexes": len(comp), "jip_sales": 0, "jip_rents": 0}
    for r in read_table(s, base, "jip_sales", "id,complex_id,area_m2,floor,deal_date,price,cancelled,direct,units", mine):
        cid, area = int(r[1]), float(r[2])
        if cid in ids and area < MAX_AREA:
            deals[cid][0].append(Sale(area, whole(r[3]), dt.date.fromisoformat(r[4]), int(r[5]), truthy(r[6]), truthy(r[7]), int(r[8])))
            n["jip_sales"] += 1
    for r in read_table(s, base, "jip_rents", "id,complex_id,area_m2,floor,deal_date,deposit,monthly,renewal,units", mine):
        cid, area = int(r[1]), float(r[2])
        if cid in ids and area < MAX_AREA:
            deals[cid][1].append(Rent(area, whole(r[3]), dt.date.fromisoformat(r[4]), int(r[5]), int(r[6]), truthy(r[7]), int(r[8])))
            n["jip_rents"] += 1
    params = json.loads(get(s, f"{base}/rest/v1/jip_params", [("select", "key,effective_from,value"), ("order", "effective_from")], "application/json"))
    return comp, dict(deals), params, n, load_support(s, base)


def pick_params(rows: list[dict], today: dt.date) -> dict:
    """key 마다 오늘보다 늦지 않은 시행일 가운데 가장 늦은 줄."""
    out: dict = {}
    for r in sorted(rows, key=lambda r: r["effective_from"]):
        if r["effective_from"] <= today.isoformat():
            out[r["key"]] = r["value"]
    missing = [k for k in PARAM_KEYS if k not in out]
    if missing:
        raise SystemExit(f"jip_params 에 없는 값: {missing} (jip/002_params.sql 을 넣었는지 확인)")
    return out  # loans(정책 대출)처럼 PARAM_KEYS 에 없는 값도 있으면 함께 나간다


# ── 쓰기 ──────────────────────────────────────────────────────────────────

def build(comp: list[dict], deals: dict, p: dict, out: Path, today: dt.date, support: list[dict] | None = None,
          db: tuple[str, str] = ("", "")) -> dict:
    """db: 방문 세기와 관리자 화면이 부를 (주소, 공개 열쇠)."""
    if out.exists():
        if not (out / ".jip").exists() and any(out.iterdir()):
            raise SystemExit(f"{out} 은 이 스크립트가 만든 폴더가 아니라 지우지 않았다")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    (out / ".jip").touch()

    def put(path: str, text: str) -> None:
        f = out / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8", newline="\n")

    (out / "img").mkdir()
    for name in ASSETS:
        shutil.copyfile(HERE / "site" / name, out / name)
    put("params.js", "export default " + pages.js(p) + ";\n")
    put("db.js", "export default " + pages.js(list(db)) + ";\n")

    urls, n, hidden = [], 0, 0
    posts = blog.load()
    (out / "img" / "blog").mkdir()
    for src, name in blog.images(blog.live(posts, today)):
        shutil.copyfile(src, out / name)
    for path, text, info in pages.render_all(comp, deals, p, REGIONS, today, support, posts):
        put(path, text)
        if path.endswith("index.html"):
            n += 1
            if info["index"]:
                urls.append((path[: -len("index.html")].rstrip("/"), info["lastmod"]))
            else:
                hidden += 1
    put("sitemap.xml", pages.sitemap(urls))
    put("robots.txt", pages.ROBOTS)
    files = [f for f in out.rglob("*") if f.is_file()]
    return {"pages": n, "in_sitemap": len(urls), "noindex": hidden, "files": len(files),
            "mb": round(sum(f.stat().st_size for f in files) / 1e6, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(HERE / "out"))
    ap.add_argument("--gu", default="", help="고른 지역만 만든다(시험용). 예: 11680 또는 인천,41135")
    ap.add_argument("--params", default="", help="jip_params 대신 쓸 JSON 파일(시험용)")
    a = ap.parse_args()
    base, key = os.environ["SUPABASE_URL"].rstrip("/"), os.environ["SUPABASE_ANON_KEY"]
    today = dt.datetime.now(KST).date()
    t0 = time.time()
    comp, deals, params, n, support = load(base, key, pick_codes(a.gu) if a.gu else None)
    print(f"읽음: {n} ({time.time() - t0:.0f}초)")
    # 자료가 비었을 때 빈 사이트로 덮어쓰지 않는다.
    if not a.gu and any(n[k] < v for k, v in MIN_ROWS.items()):
        sys.exit("자료가 모자라 만들지 않았다")
    p = json.loads(Path(a.params).read_text(encoding="utf-8")) if a.params else pick_params(params, today)
    print("만듦:", build(comp, deals, p, Path(a.out), today, support, (base, key)), f"({time.time() - t0:.0f}초)")


if __name__ == "__main__":
    main()
