"""블로그 글의 모양과 예약 공개를 시험한다. 네트워크 없이 돈다."""
import datetime as dt
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).parent))
import blog  # noqa: E402
import pages  # noqa: E402

posts = blog.load()
bad = blog.check(posts)
paths = {m[0] for m in pages.MENU}
for p in posts:
    if not set(p["links"]) <= paths:
        bad.append(f"{p['n']}: 사이트에 없는 경로 {set(p['links']) - paths}")
    if any(not urlsplit(u).netloc for _, u in p["sources"]):
        bad.append(f"{p['n']}: 참고한 곳의 주소")
bad += [f"표지 그림이 없다: {src.name}" for src, _ in blog.images(posts) if not src.exists()]
days = [dt.date.fromisoformat(p["date"]) for p in posts]
if any((b - a).days not in (0, 1) for a, b in zip(days, days[1:])):
    bad.append("날짜가 이어지지 않는다")
if posts:
    early = blog.live(posts, days[0])
    one = blog.post_page(posts[0], early, pages)
    late = [p["slug"] for p in posts if p not in early]
    if not early or any(x in text for text in [blog.index_page(early, days[0], pages) + one] for x in late):
        bad.append("날짜가 안 된 글이 새어 나온다")
    for p in posts:
        blog.post_page(p, posts, pages)
print("\n".join(bad))
print(f"blog: 글 {len(posts)}편, 실패 {len(bad)}")
sys.exit(1 if bad else 0)
