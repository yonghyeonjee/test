"""db.py — Supabase(PostgREST)를 표준 라이브러리만으로 읽고 쓴다. 수집기들이 함께 쓴다.

쓰기는 서비스 키로만(SUPABASE_SERVICE_KEY). 서비스 키도 한 문장에 8초까지라 여러 줄은 잘라서 넣는다.
같은 DB 를 다른 사이트들도 쓴다: 시간 초과(57014)가 나면 쉬었다 다시 하고, 그래도 안 되면 묶음을 반으로 나눈다.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

CHUNK = 2000
WORKERS = 4
MIN_CHUNK = 100   # 이보다 작게는 나누지 않는다


class DbError(RuntimeError):
    pass


class Db:
    def __init__(self, url: str, key: str):
        self.base = url.rstrip("/") + "/rest/v1"
        self.key = key

    @classmethod
    def from_env(cls, write: bool = True) -> "Db | None":
        """환경변수로 만든다. 주소나 열쇠가 없으면 None."""
        url = os.environ.get("SUPABASE_URL", "").strip()
        key = os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
        if not write:
            key = key or os.environ.get("SUPABASE_ANON_KEY", "").strip()
        return cls(url, key) if url and key else None

    def _call(self, method: str, path: str, body=None, prefer: str = "", timeout: int = 60, tries: int = 6):
        headers = {"apikey": self.key, "Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        if prefer:
            headers["Prefer"] = prefer
        data = None if body is None else json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        last = ""
        for attempt in range(tries):
            req = urllib.request.Request(self.base + path, data, headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    text = r.read().decode("utf-8")
                    return json.loads(text) if text else None
            except urllib.error.HTTPError as e:
                last = f"{e.code} {e.read().decode('utf-8', 'replace')[:300]}"
                if e.code < 500 and e.code not in (408, 429):
                    break  # 요청이 틀렸다. 다시 해도 같다
            except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
                last = f"{type(e).__name__}: {e}"
            if attempt < tries - 1:
                # DB 가 바쁘면(57014: 한 문장 8초 초과) 바로 다시 보내 봐야 더 바빠진다. 쉬는 시간을 늘려 간다.
                time.sleep(min(60, (8 if "57014" in last else 2) * (attempt + 1)))
        raise DbError(f"{method} {path.split('?')[0]} 실패: {last}")

    def select(self, table: str, query: str) -> list[dict]:
        return self._call("GET", f"/{table}?{query}") or []

    def keys(self, table: str, key: str, where: str) -> set:
        """where 에 맞는 줄의 key 값을 모두(1000줄씩 key 차례로 넘기며). 넣다 만 것을 이어 넣을 때 쓴다."""
        out, last = set(), None
        while True:
            after = "" if last is None else f"&{key}=gt.{last}"
            got = self.select(table, f"select={key}&{where}{after}&order={key}&limit=1000")
            out.update(r[key] for r in got)
            if len(got) < 1000:
                return out
            last = got[-1][key]

    def _put(self, path: str, part: list[dict]) -> None:
        """묶음 하나를 넣는다. 끝내 안 되면 반으로 나눠 다시 넣는다(줄이 넓은 표는 묶음이 크면 8초를 넘긴다)."""
        try:
            self._call("POST", path, part, "resolution=merge-duplicates,return=minimal", tries=4 if len(part) > MIN_CHUNK else 8)
        except DbError:
            if len(part) <= MIN_CHUNK:
                raise
            half = len(part) // 2
            self._put(path, part[:half])
            self._put(path, part[half:])

    def upsert(self, table: str, rows: list[dict], conflict: str, chunk: int = CHUNK, workers: int = WORKERS) -> None:
        if not rows:
            return
        path = f"/{table}?on_conflict={urllib.parse.quote(conflict)}"
        parts = [rows[i:i + chunk] for i in range(0, len(rows), chunk)]
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(lambda p: self._put(path, p), parts))

    def rpc(self, fn: str, args: dict, timeout: int = 180):
        return self._call("POST", f"/rpc/{fn}", args, timeout=timeout)
