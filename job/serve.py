"""
serve.py — 만든 사이트를 내 컴퓨터에서 열어 본다. deploy/job.caddy 가 하는 일을 흉내 낸다.

  python job/serve.py            # job/out 을 http://127.0.0.1:8765 에
  python job/serve.py 폴더 포트

미리 만들지 않은 회사 주소(/c/<번호>/)는 c/view.html 을 내고, 없는 주소는 404.html 을 404 로 낸다.
"""
from __future__ import annotations

import http.server
import re
import sys
from functools import partial
from pathlib import Path
from urllib.parse import unquote

COMPANY = re.compile(r"^/c/[0-9a-z]{1,13}/$")


class Handler(http.server.SimpleHTTPRequestHandler):
    def send_head(self):
        path = unquote(self.path.split("?", 1)[0])
        root = Path(self.directory)
        if COMPANY.match(path) and not (root / path.lstrip("/") / "index.html").exists():
            self.path = "/c/view.html"
        return super().send_head()

    def send_error(self, code, message=None, explain=None):
        page = Path(self.directory) / "404.html"
        if code == 404 and page.exists():
            body = page.read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        super().send_error(code, message, explain)


if __name__ == "__main__":
    folder = sys.argv[1] if len(sys.argv) > 1 else str(Path(__file__).parent / "out")
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8765
    Handler.extensions_map[".js"] = "text/javascript"
    print(f"http://127.0.0.1:{port}  ({folder})", flush=True)
    http.server.ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=folder)).serve_forever()
