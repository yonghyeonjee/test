"""db.py — Supabase(PostgREST)를 표준 라이브러리만으로 읽고 쓴다. 수집기들이 함께 쓴다.

쓰기는 서비스 키로만(SUPABASE_SERVICE_KEY). 서비스 키도 한 문장에 8초까지라 여러 줄은 잘라서 넣는다.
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

    def _call(self, method: str, path: str, body=None, prefer: str = "", timeout: int = 60):
        headers = {"apikey": self.key, "Authorization": f"Bearer {self.key}", "Content-Type": "application/json"}
        if prefer:
            headers["Prefer"] = prefer
        data = None if body is None else json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        last = ""
        for attempt in range(6):
            req = urllib.request.Request(self.base + path, data, headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    text = r.read().decode("utf-8")
                    return json.loads(text) if text else None
            except urllib.error.HTTPError as e:
                last = f"{e.code} {e.read().decode('utf-8', 'replace')[:300]}"
                if e.code < 500 and e.code not in (408, 429):
                    break  # 요청이 틀렸다. 다시 해도 같다
            except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
                last = f"{type(e).__name__}: {e}"
            time.sleep(2 * (attempt + 1))
        raise RuntimeError(f"{method} {path.split('?')[0]} 실패: {last}")

    def select(self, table: str, query: str) -> list[dict]:
        return self._call("GET", f"/{table}?{query}") or []

    def upsert(self, table: str, rows: list[dict], conflict: str, chunk: int = CHUNK) -> None:
        if not rows:
            return
        path = f"/{table}?on_conflict={urllib.parse.quote(conflict)}"
        parts = [rows[i:i + chunk] for i in range(0, len(rows), chunk)]
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(lambda p: self._call("POST", path, p, "resolution=merge-duplicates,return=minimal"), parts))

    def rpc(self, fn: str, args: dict, timeout: int = 180):
        return self._call("POST", f"/rpc/{fn}", args, timeout=timeout)
