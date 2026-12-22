"""직접 쓴 티스토리 단독 글 한 편을 발행 준비한다(글·사진을 저장소에 둔 것).

    python -u pipeline/notice_post.py --slug bunjang     # out/post.json + shots/*.png + shots/manifest.json

글은 pipeline/data/notice/<slug>.json 하나. 사진은 같은 폴더에 두고 images 에 {key, file, caption, alt} 로 적는다.
본문의 {"type": "image", "key": …} 자리에 들어간다. 올리는 일은 tistory_publish.py --post-json 이 한다.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

DATA = Path(__file__).parent / "data" / "notice"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--slug", required=True)
    a = ap.parse_args()
    if not re.fullmatch(r"[a-z0-9-]+", a.slug):
        raise SystemExit("--slug 는 영문 소문자·숫자·하이픈만")
    post = json.loads((DATA / f"{a.slug}.json").read_text(encoding="utf-8"))
    images = post.pop("images", [])
    used = [b["key"] for b in post["body"] if b["type"] == "image"]
    if sorted(used) != sorted(m["key"] for m in images):
        raise SystemExit(f"본문의 사진 자리와 images 가 다르다: {used}")

    shots, out = Path("shots"), Path("out")
    shots.mkdir(exist_ok=True)
    out.mkdir(exist_ok=True)
    for m in images:
        shutil.copyfile(DATA / m["file"], shots / m["file"])
    (shots / "manifest.json").write_text(json.dumps(images, ensure_ascii=False, indent=1), encoding="utf-8")
    post.update({"kind": "notice", "standalone": True})
    (out / "post.json").write_text(json.dumps(post, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{post['slug']}: {post['title']} · 사진 {len(images)}장")
    return 0


if __name__ == "__main__":
    sys.exit(main())
