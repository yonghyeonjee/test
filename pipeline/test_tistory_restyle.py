"""tistory_restyle.py 점검(네트워크 없이). python pipeline/test_tistory_restyle.py"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import tistory_restyle as r  # noqa: E402

bad = 0


def ok(cond, msg):
    global bad
    if not cond:
        bad += 1
        print("✗", msg)


REF = "kage@abc/dJM1/AAA/img.png?credential=x&amp;expires=1&amp;signature=y%3D"
IMG = "[##_Image|" + REF + '|CDM|1.3|{"originWidth":"1200","alt":"설명"}_##]'
RAW = f'<p>들머리</p>\n<p>{IMG}</p><p><em>사진 설명</em></p>\n<h2>제목</h2>\n<p><a href="https://a.kr/?x=1&amp;y=2">링크</a></p><ul><li>가</li></ul>'
POST = {"id": "9", "title": "글 | 제목", "slogan": "글-제목", "published": 1700000000, "visibility": 20, "category": "77",
        "acceptComment": "1", "tags": ["가", "나"], "thumbnail": "kage@abc", "content": RAW, "password": "x"}


def page(p):
    return "window.Config = {\n    production: true,\n    post: " + json.dumps(p, ensure_ascii=False) + ",\n    postType: 'post',\n};"


ok(r.parse_editor(page(POST)) == POST, "편집 화면에서 글 읽기")
try:
    r.parse_editor("<html>로그인</html>"); ok(False, "글이 없으면 멈춰야 한다")
except r.tp.TistoryError:
    pass

ok(r.is_plain(RAW), "맨 글은 대상")
ok(not r.is_plain(r.tp.styled(RAW)), "이미 입힌 글은 빠진다")
ok(not r.is_plain('<p data-ke-size="size16">손으로 쓴 글</p><p>x</p>'), "편집기로 쓴 글은 빠진다")
ok(r.image_refs(RAW + IMG) == [REF], "사진 ref 는 한 번만, &amp; 그대로")
ok(r.image_refs(RAW.replace("&amp;", "&")) == [REF], "& 로 와도 &amp; 로 보낸다")


class Fake:
    """PUT 을 받아 그대로 저장하는 가짜 티스토리."""
    def __init__(self, post, spoil=None):
        self.post, self.spoil, self.sent = dict(post), spoil or {}, None

    def publish(self, **kw):
        self.sent = kw
        self.post.update({k: kw[k] for k in ("title", "content", "slogan", "published", "tags")}, category=str(kw["category"]))
        self.post.update(self.spoil)

    def _req(self, method, path, **kw):
        class R: pass
        R.text = page(self.post)
        return R


os.chdir(tempfile.mkdtemp())
f = Fake(POST)
ok(r.restyle(f, "9", dict(POST)) == [], "모양만 바뀌면 통과")
ok(f.sent["published"] == 1700000000 and f.sent["slogan"] == "글-제목" and f.sent["update_id"] == "9" and f.sent["visibility"] == "public"
   and f.sent["attachments"] == [REF] and f.sent["category"] == 77, "발행일·주소·사진을 그대로 보낸다")
ok("font-size:17px" in f.post["content"] and IMG in f.post["content"], "모양이 입혀지고 사진 치환자는 그대로")
with open(os.path.join(r.OUT, "9.json"), encoding="utf-8") as fh:
    _b = json.load(fh)
ok(_b["content"] == RAW and "password" not in _b, "원래 본문을 남긴다(비밀번호 칸은 빼고)")
ok(r.restyle(Fake(POST, {"slogan": "글-제목-1"}), "9", dict(POST)) == ["slogan"], "주소가 밀리면 잡는다")
ok(r.restyle(Fake(POST, {"published": 1}), "9", dict(POST)) == ["published"], "발행일이 바뀌면 잡는다")
ok("사진" in r.restyle(Fake(POST, {"content": r.tp.styled(RAW.replace(IMG, ""))}), "9", dict(POST)), "사진이 빠지면 잡는다")
ok("모양이 안 입혀졌다" in r.restyle(Fake(POST, {"content": RAW}), "9", dict(POST)), "저장이 안 되면 잡는다")

print("실패 %d" % bad if bad else "모두 통과")
sys.exit(1 if bad else 0)
