"""
tistory_restyle.py — 공개됐거나 공개 예약된 티스토리 글에 읽기 편한 모양(tistory_publish.styled)을 입힌다.

  python pipeline/tistory_restyle.py                    # 고칠 글 목록만(아무것도 안 바꾼다)
  python pipeline/tistory_restyle.py --ids 239 --apply  # 그 글만 고친다
  python pipeline/tistory_restyle.py --apply            # 고칠 글 전부

대상은 자동 발행기가 올린 공개·공개 예약 글뿐이다: 본문에 style 도 편집기 표시(data-ke)도 없는 글.
사람이 편집기로 쓴 글은 자체 서식이 있어 건드리지 않고, 비공개 글도 건드리지 않는다.
예약 글은 예약 시각을 그대로 다시 보낸다. 나갈 시각이 코앞이면 건너뛴다(나간 뒤 다시 돌리면 된다).
한 번 입힌 글은 다음에 저절로 빠진다(두 번 돌려도 된다). 모양 규칙이 바뀌면 다시 대상이 된다.

글마다 고친 뒤 다시 읽어 제목·주소·발행 시각·카테고리·태그·사진·글자를 견주고, 하나라도 다르면 거기서 멈춘다.
사진 치환자가 짧은 꼴([##_Image|ref_##])이거나 첨부 목록에 없는 사진은 그대로 저장하면 티스토리가 지운다(2026-12-22, 186번).
그런 사진은 원본을 받아 다시 올리고 온전한 치환자로 바꾼다. 이미 그렇게 깨진 글도 대상에 든다.
원래 본문은 out/restyle-backup/<번호>.json 에 남긴다.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
import time

import requests

import tistory_publish as tp

# 온전한 꼴 …|CDM|1.3|{…}_##] · 짧은 꼴 …_##] · 저장하다 꼬리가 잘린 꼴 …</p>
IMAGE = re.compile(r"\[##_Image\|(kage@[^|<\]\s]+?)(?:\|CDM\|1\.3\|(\{[^\]]*\})_##\]|_##\]|(?=<))")
OUT = os.path.join("out", "restyle-backup")
KEEP = ("title", "slogan", "published", "orgPublished", "visibility", "category", "acceptComment")


def parse_editor(page: str) -> dict:
    """편집 화면 HTML 의 window.Config 에서 글 하나(post). 한 줄짜리 JSON 으로 들어 있다."""
    m = re.search(r"\n\s*post\s*:\s*(?=\{)", page)
    if not m:
        raise tp.TistoryError("편집 화면에서 글(post)을 못 찾았다")
    post, _ = json.JSONDecoder().raw_decode(page[m.end():])
    if not isinstance(post, dict) or not isinstance(post.get("content"), str):
        raise tp.TistoryError("편집 화면의 글에 본문이 없다")
    a = re.search(r"\n\s*attachmentRawData\s*:\s*(?=\[)", page)
    files = json.JSONDecoder().raw_decode(page[a.end():])[0] if a else []
    post["files"] = [image_key(str(f.get("name", ""))) for f in files if isinstance(f, dict)]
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


def image_key(ref: str) -> str:
    """kage@<a>/<b>/<서명>/img.png?… 에서 바뀌지 않는 앞부분 <a>/<b>."""
    return "/".join(ref.split("@", 1)[-1].split("?")[0].split("/")[:2])


def image_refs(content: str) -> list[str]:
    """본문 치환자의 사진 ref. 발행 body 의 attachments 에 같이 보내야 사진이 안 지워진다."""
    out: list[str] = []
    for m in IMAGE.finditer(content):
        ref = m.group(1).replace("&amp;", "&").replace("&", "&amp;")
        if ref not in out:
            out.append(ref)
    return out


def is_broken(m: re.Match, files: list[str]) -> bool:
    return not m.group(2) or image_key(m.group(1)) not in files


def broken_images(post: dict) -> int:
    return sum(is_broken(m, post["files"]) for m in IMAGE.finditer(post["content"]))


def reupload(t: tp.Tistory, m: re.Match) -> str:
    """사진 원본을 받아 다시 올리고 온전한 치환자를 돌려준다."""
    r = requests.get("https://blog.kakaocdn.net/dna/" + m.group(1).split("@", 1)[1].replace("&amp;", "&"),
                     timeout=60, headers={"User-Agent": tp.UA})
    w, h = tp.png_size(r.content)
    if r.status_code != 200 or not w:
        raise tp.TistoryError(f"사진 원본을 못 받았다({r.status_code}): {image_key(m.group(1))}")
    path = os.path.join(tempfile.mkdtemp(), "img.png")
    with open(path, "wb") as f:
        f.write(r.content)
    alt = json.loads(m.group(2)).get("alt", "") if m.group(2) else ""
    return t.upload_image(path, None, alt)[0]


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
    # 사진 ref 의 서명은 저장할 때 새로 붙어 앞쪽 키만 견준다
    key = lambda c: [image_key(m.group(1)) for m in IMAGE.finditer(c)]
    if key(b) != key(a) or broken_images(after):
        bad.append("사진")
    if bool(before.get("thumbnail")) != bool(after.get("thumbnail")):
        bad.append("대표 사진")
    if is_plain(a):
        bad.append("모양이 안 입혀졌다")
    return bad


def needs_work(post: dict) -> bool:
    """맨 글이거나, 우리가 모양을 입힌 글인데 사진·대표 사진이 빠졌거나 모양이 옛것이면 고친다."""
    c = post["content"]
    if is_plain(c):
        return True
    if tp.STYLES["p"] not in c or "data-ke" in c:      # 손으로 쓴 글
        return False
    return bool(broken_images(post) or tp.styled(c) != c or (image_refs(c) and not post.get("thumbnail")))


def too_close(post: dict, now: float) -> bool:
    """예약 글(visibility 음수)이 곧 나가거나 이미 나갈 시각이면 참 — 저장하는 사이에 발행과 겹치지 않게 한다."""
    return int(post["visibility"]) < 0 and int(post["published"]) - now < 300


def restyle(t: tp.Tistory, post_id: str, before: dict) -> list[str]:
    fixed = IMAGE.sub(lambda m: reupload(t, m) if is_broken(m, before["files"]) else m.group(0), before["content"])
    new = tp.styled(fixed)
    if plain_text(new) != plain_text(fixed) or links(new) != links(before["content"]):
        raise tp.TistoryError(f"{post_id}번: 모양만 입혔는데 글자나 링크가 달라진다")
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, f"{post_id}.json"), "w", encoding="utf-8") as f:
        json.dump({k: before.get(k) for k in ("id", *KEEP, "tags", "thumbnail", "files", "content")}, f, ensure_ascii=False)
    refs = image_refs(fixed)
    thumb = next((x for x in refs if image_key(x) == image_key(before.get("thumbnail") or "")), refs[0] if refs else "")
    # 예약 글의 published 는 예약 시각이라 그대로 보내면 예약이 유지된다. 공개 글의 published 는 0 = 발행일 그대로. 지난 시각을 보내면 몇 초 동안 예약 글이 된다
    t.publish(title=before["title"], content=new, category=int(before["category"]), tags=list(before.get("tags") or []),
              visibility="public", attachments=refs, update_id=post_id,
              slogan=before.get("slogan") or "", published=int(before["published"]), thumbnail=thumb)
    return differences({**before, "content": fixed, "thumbnail": thumb}, read_post(t, post_id))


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
        posts = [p for p in all_posts(t) if p["visibility"].upper() in ("PUBLIC", "RESERVED_PUBLIC") and (not ids or p["id"] in ids)]
        missing = [i for i in ids if i not in {p["id"] for p in posts}]
        if missing:
            print(f"::warning::공개·예약 글 목록에 없는 번호는 건너뛴다: {', '.join(missing)}")
        for p in posts:
            before = read_post(t, p["id"])
            lost = broken_images(before)
            if not needs_work(before):
                continue
            if too_close(before, time.time()):
                print(f"::warning::{p['id']}번은 곧 발행될 예약 글이라 건너뛴다. 나간 뒤 다시 돌린다")
                continue
            seen += 1
            line = f"{p['id']}번 사진 {len(IMAGE.findall(before['content']))}장{f'(다시 올릴 것 {lost})' if lost else ''} · {before['title'][:50]}"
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
    print(f"공개·예약 글 {len(posts)}편 중 " + (f"{n}편 고쳤다" if a.apply else f"{seen}편이 옛 모양이다(고치지 않음)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
