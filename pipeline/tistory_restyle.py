"""
tistory_restyle.py — 이미 공개된 티스토리 글에 읽기 편한 모양(tistory_publish.styled)을 입힌다.

  python pipeline/tistory_restyle.py                    # 고칠 글 목록만(아무것도 안 바꾼다)
  python pipeline/tistory_restyle.py --ids 239 --apply  # 그 글만 고친다
  python pipeline/tistory_restyle.py --apply            # 고칠 글 전부

대상은 자동 발행기가 올린 공개 글뿐이다: 본문에 style 도 편집기 표시(data-ke)도 없는 글.
사람이 편집기로 쓴 글은 자체 서식이 있어 건드리지 않고, 예약·비공개 글도 건드리지 않는다.
한 번 입힌 글은 style 이 생겨 다음에 저절로 빠진다(두 번 돌려도 된다).

글마다 고친 뒤 다시 읽어 제목·주소·발행 시각·카테고리·태그·사진 수·글자를 견주고, 하나라도 다르면 거기서 멈춘다.
원래 본문은 out/restyle-backup/<번호>.json 에 남긴다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time

import tistory_publish as tp

IMAGE = re.compile(r"\[##_Image\|([^|\]]+)\|")
OUT = os.path.join("out", "restyle-backup")
KEEP = ("title", "slogan", "published", "visibility", "category", "acceptComment")


def parse_editor(page: str) -> dict:
    """편집 화면 HTML 의 window.Config 에서 글 하나(post). 한 줄짜리 JSON 으로 들어 있다."""
    m = re.search(r"\n\s*post\s*:\s*(?=\{)", page)
    if not m:
        raise tp.TistoryError("편집 화면에서 글(post)을 못 찾았다")
    post, _ = json.JSONDecoder().raw_decode(page[m.end():])
    if not isinstance(post, dict) or not isinstance(post.get("content"), str):
        raise tp.TistoryError("편집 화면의 글에 본문이 없다")
    return post


def read_post(t: tp.Tistory, post_id: str) -> dict:
    r = t._req("GET", f"/manage/newpost/{post_id}?type=post")
    r.encoding = "utf-8"
    post = parse_editor(r.text)
    if str(post.get("id")) != str(post_id):
        raise tp.TistoryError(f"{post_id}번을 달라 했는데 {post.get('id')}번이 왔다")
    return post


def is_plain(content: str) -> bool:
    """발행기가 낸 맨 HTML 인가(인라인 모양·편집기 표시가 하나도 없고 맨 <p> 가 있다)."""
    return "<p>" in content and not re.search(r"\sstyle=|\sdata-ke", content)


def image_refs(content: str) -> list[str]:
    """본문 치환자의 사진 ref. 발행 body 의 attachments 에 같이 보내야 사진이 안 지워진다."""
    out: list[str] = []
    for ref in IMAGE.findall(content):
        ref = ref.replace("&amp;", "&").replace("&", "&amp;")
        if ref not in out:
            out.append(ref)
    return out


def plain_text(content: str) -> str:
    return re.sub(r"\s+", "", re.sub(r"\[##_[^\]]*_##\]|<[^>]+>", "", content))


def links(content: str) -> list[str]:
    return re.findall(r'href="([^"]*)"', content)


def differences(before: dict, after: dict) -> list[str]:
    """고치기 전후에 달라지면 안 되는 것 가운데 달라진 것."""
    bad = [k for k in KEEP if str(before.get(k)) != str(after.get(k))]
    if sorted(before.get("tags") or []) != sorted(after.get("tags") or []):
        bad.append("tags")
    b, a = before["content"], after["content"]
    if plain_text(b) != plain_text(a):
        bad.append("글자")
    if links(b) != links(a):
        bad.append("링크")
    # 사진 ref 의 서명은 저장할 때 새로 붙을 수 있어 앞쪽 키만 견준다
    key = lambda c: ["/".join(x.split("?")[0].split("/")[:2]) for x in IMAGE.findall(c)]
    if key(b) != key(a):
        bad.append("사진")
    if bool(before.get("thumbnail")) != bool(after.get("thumbnail")):
        bad.append("대표 사진")
    if is_plain(a):
        bad.append("모양이 안 입혀졌다")
    return bad


def restyle(t: tp.Tistory, post_id: str, before: dict) -> list[str]:
    new = tp.styled(before["content"])
    if plain_text(new) != plain_text(before["content"]) or links(new) != links(before["content"]):
        raise tp.TistoryError(f"{post_id}번: 모양만 입혔는데 글자나 링크가 달라진다")
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f"{post_id}.json"), "w", encoding="utf-8") as f:
        json.dump({k: before.get(k) for k in ("id", *KEEP, "tags", "content")}, f, ensure_ascii=False)
    t.publish(title=before["title"], content=new, category=int(before["category"]), tags=list(before.get("tags") or []),
              visibility="public", attachments=image_refs(before["content"]), update_id=post_id,
              slogan=before.get("slogan") or "", published=int(before["published"]))
    return differences(before, read_post(t, post_id))


def all_posts(t: tp.Tistory, pages: int = 40) -> list[dict]:
    out: dict[str, dict] = {}
    for pg in range(1, pages + 1):
        items = t.recent_posts(pg)
        fresh = [it for it in items if it["id"] not in out]
        if not fresh:
            break
        out.update((it["id"], it) for it in fresh)
    return list(out.values())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ids", default="", help="이 글 번호들만(쉼표). 비우면 고칠 글 전부")
    ap.add_argument("--limit", type=int, default=0, help="한 번에 고칠 최대 편수(0 = 전부)")
    ap.add_argument("--apply", action="store_true", help="실제로 고친다. 없으면 목록만")
    a = ap.parse_args()
    host = os.environ.get("TISTORY_HOST") or tp.DEFAULT_HOST
    cookie = tp.clean_cookie(os.environ.get("TISTORY_COOKIE", ""))
    if not cookie:
        sys.exit("TISTORY_COOKIE 가 비어 있다")
    ids = [x for x in re.split(r"[,\s]+", a.ids) if x.isdigit()]
    t = tp.Tistory(host, cookie)
    n = seen = 0
    try:
        posts = [p for p in all_posts(t) if p["visibility"].upper() == "PUBLIC" and (not ids or p["id"] in ids)]
        missing = [i for i in ids if i not in {p["id"] for p in posts}]
        if missing:
            print(f"::warning::공개 글 목록에 없는 번호는 건너뛴다: {', '.join(missing)}")
        for p in posts:
            before = read_post(t, p["id"])
            if not is_plain(before["content"]):
                continue
            seen += 1
            line = f"{p['id']}번 사진 {len(IMAGE.findall(before['content']))}장 · {before['title'][:50]}"
            if not a.apply:
                print("  고칠 글:", line)
                continue
            bad = restyle(t, p["id"], before)
            if bad:
                print(f"::error::{line} — 고친 뒤 달라진 것: {', '.join(bad)}. 여기서 멈춘다(원래 본문은 {OUT})")
                return 1
            n += 1
            print("  고침:", line, flush=True)
            if a.limit and n >= a.limit:
                break
            time.sleep(3)                         # 관리자 주소를 몰아 부르지 않는다
    except tp.SessionExpired as e:
        print(f"::error::티스토리 쿠키가 만료됐다({e})", file=sys.stderr)
        return tp.EXIT_EXPIRED
    print(f"공개 글 {len(posts)}편 중 " + (f"{n}편 고쳤다" if a.apply else f"{seen}편이 옛 모양이다(고치지 않음)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
