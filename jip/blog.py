"""
blog.py — 집 구하는 법 블로그. 글은 jip/blog/*.json 에 있고, 글마다 적힌 날짜(date)가 되면 그날 만드는 사이트부터 나온다.
날마다 도는 수집 뒤에 사이트를 새로 만들므로(jip.yml) 따로 예약할 것이 없다. 날짜가 안 된 글은 쪽도, 고리도, 사이트맵도 만들지 않는다.

글 하나의 모양
  n        차례(1~)                     slug     주소(/블로그/<slug>/)
  date     공개하는 날(YYYY-MM-DD)       group    GROUPS 의 이름
  keyword  사람들이 찾는 말              title    제목(질문꼴)
  desc     검색 결과에 나올 설명         answer   맨 위에 적는 바로 답(2~3문장)
  figure   {"type": "flow"|"check"|"compare"|"time", "title", "items" 또는 "cols"·"rows"}
  sections [{"h", "p": [글], "list": [글]}]   faq [[물음, 답]]
  sources  [[이름, 주소]]               links    [사이트 안의 경로]
  alt      표지 그림에 보이는 것

표지 그림은 blog/img/<n 세 자리>.jpg(1200x675)와 목록에 쓰는 작은 <n 세 자리>.webp(640x360)다. 공개된 글의 것만 사이트에 나간다.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from email.utils import format_datetime
from html import escape as e
from pathlib import Path

HERE = Path(__file__).parent
PATH = "블로그"
# 집을 구하는 차례. 이름 → (그림, 한 줄)
GROUPS = {
    "전세냐 월세냐 매매냐": ("⚖️", "무엇이 나에게 맞을까"),
    "예산과 대출": ("💰", "얼마까지 가능할까"),
    "동네 고르기": ("🗺️", "어디에서 살까"),
    "집 보러 가기": ("🔎", "무엇을 살펴볼까"),
    "계약 전 서류": ("📄", "믿어도 되는 집일까"),
    "계약서와 특약": ("✍️", "무엇을 적어야 할까"),
    "이사·전입·보증보험": ("🚚", "이사한 날 무엇을 할까"),
    "사는 동안": ("🔧", "고장 나면 누가 고칠까"),
    "갱신과 이사 나가기": ("🔁", "더 살까 옮길까"),
    "보증금 못 받을 때": ("🛡️", "어떻게 돌려받을까"),
    "첫 자취·신혼·아이·부모님": ("👨‍👩‍👧", "우리 집에는 무엇이 중요할까"),
    "생애 첫 매수": ("🔑", "처음 살 때의 차례"),
}
TYPES = ("flow", "check", "compare", "time")


def load(folder: Path = HERE / "blog") -> list[dict]:
    posts = [p for f in sorted(folder.glob("*.json")) for p in json.loads(f.read_text(encoding="utf-8"))]
    return sorted(posts, key=lambda p: (p["date"], p["n"]))


def live(posts: list[dict], today: dt.date) -> list[dict]:
    return [p for p in posts if p["date"] <= today.isoformat()]


def path_of(post: dict) -> str:
    return f"{PATH}/{post['slug']}"


def cover_name(post: dict) -> str:
    return f"img/blog/{post['n']:03d}.jpg"


def thumb_name(post: dict) -> str:
    return f"img/blog/{post['n']:03d}.webp"


def images(posts: list[dict]) -> list[tuple[Path, str]]:
    """(저장소의 그림, 사이트의 자리)."""
    return [(HERE / "blog" / "img" / Path(name).name, name) for p in posts for name in (cover_name(p), thumb_name(p))]


def figure_html(fig: dict, pg) -> str:
    kind = fig["type"]
    title = pg.h2({"flow": "📋", "check": "📝", "compare": "⚖️", "time": "📅"}[kind], e(fig["title"]))
    if kind == "flow":
        inner = pg.flow([(e(a), e(b)) for a, b in fig["items"]])
    elif kind == "check":
        inner = '<ul class="checks">' + "".join(f"<li><b>{e(a)}</b><p>{e(b)}</p></li>" for a, b in fig["items"]) + "</ul>"
    elif kind == "time":
        inner = '<ol class="times">' + "".join(f"<li><span>{e(a)}</span><p>{e(b)}</p></li>" for a, b in fig["items"]) + "</ol>"
    else:
        inner = '<div class="cmp">' + pg.table([e(c) for c in fig["cols"]], [[e(x) for x in r] for r in fig["rows"]]) + "</div>"
    return pg.card(title + inner, "fig")


def tile(post: dict, pg, lazy: bool = True) -> str:
    return (f'<li><a href="{pg.href(path_of(post))}"><img src="/{thumb_name(post)}" alt="{e(post["alt"])}" width="640" height="360"{" loading=\"lazy\"" if lazy else ""} decoding="async">'
            f'<small>{e(post["group"])}</small><b>{e(post["title"])}</b><p>{e(post["desc"])}</p></a></li>')


def post_page(post: dict, shown: list[dict], pg) -> str:
    day = dt.date.fromisoformat(post["date"])
    icon, _ = GROUPS[post["group"]]
    body = (f'<article class="post"><header class="post-head"><p class="eyebrow-dark">{pg.ico(icon)}<span>{e(post["group"])}</span></p><h1>{e(post["title"])}</h1>'
            f'<p class="dim"><time datetime="{post["date"]}">{pg.day_ko(day)}</time> · 읽는 데 {max(1, round(sum(len(x) for s in post["sections"] for x in s["p"]) / 500))}분</p>'
            f'<img src="/{cover_name(post)}" srcset="/{thumb_name(post)} 640w, /{cover_name(post)} 1200w" sizes="(max-width: 700px) 100vw, 700px" alt="{e(post["alt"])}" width="1200" height="675" fetchpriority="high" decoding="async"></header>'
            f'<div class="answer"><b>바로 답하면</b><p>{e(post["answer"])}</p></div>')
    body += figure_html(post["figure"], pg)
    for s in post["sections"]:
        body += f'<section><h2>{e(s["h"])}</h2>' + "".join(f"<p>{e(x)}</p>" for x in s["p"])
        if s.get("list"):
            body += "<ul>" + "".join(f"<li>{e(x)}</li>" for x in s["list"]) + "</ul>"
        body += "</section>"
    links = [m for m in pg.MENU if m[0] in post["links"]]
    if links:
        body += pg.card(pg.h2("🧮", "내 집으로 바로 확인하기") + '<ul class="quick in">' + "".join(
            f'<li><a href="{pg.href(p)}">{pg.ico(i)}<span><b>{e(name)}</b><small>{e(sub)}</small></span></a></li>' for p, i, _, name, sub in links) + "</ul>")
    body += pg.card(pg.h2("🙋", "함께 많이 묻는 것") + "".join(f'<h3>{e(q)}</h3><p>{e(a)}</p>' for q, a in post["faq"]))
    body += ('<p class="dim srcs">참고한 곳: ' + ", ".join(f'<a href="{e(u)}" target="_blank" rel="noopener">{e(n)}</a>' for n, u in post["sources"])
             + '. 법과 대출 조건은 바뀔 수 있으니 계약하기 전에 다시 확인하세요.</p></article>')
    at = shown.index(post)
    same = [p for p in shown if p["group"] == post["group"] and p is not post]
    near = (same[::-1] + [p for p in shown[::-1] if p not in same and p is not post])[:4]
    if near:
        body += pg.card(pg.h2("📘", "이어서 읽기") + '<ul class="posts">' + "".join(tile(p, pg) for p in near) + "</ul>")
    step = ""
    if at > 0:
        step += f'<a class="btn" href="{pg.href(path_of(shown[at - 1]))}">이전 글</a>'
    if at < len(shown) - 1:
        step += f'<a class="btn" href="{pg.href(path_of(shown[at + 1]))}">다음 글</a>'
    body += f'<p class="more gos">{step}<a class="btn" href="{pg.href(PATH)}">글 모두 보기</a></p>'
    url = pg.SITE + pg.href(path_of(post))
    who = {"@type": "Organization", "@id": pg.SITE + "/#org"}
    main = [{"@type": "BlogPosting", "headline": post["title"], "description": post["desc"], "datePublished": post["date"], "dateModified": post.get("modified", post["date"]),
             "image": f"{pg.SITE}/{cover_name(post)}", "author": who, "publisher": who, "mainEntityOfPage": url, "keywords": post["keyword"], "articleSection": post["group"], "inLanguage": "ko"},
            {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in post["faq"]]}]
    return pg.page(f"{post['title']} | {pg.NAME}", post["desc"], path_of(post), body, [("집 구하는 법", PATH), (post["title"], path_of(post))],
                   updated=day, tab=PATH, cls="blog", main=main, photo=(cover_name(post), post["alt"]))


def index_page(shown: list[dict], today: dt.date, pg) -> str:
    """첫 쪽: 집 구하는 차례(묶음)대로 길을 보여 주고, 새 글부터 늘어놓는다."""
    got = {g: [p for p in shown if p["group"] == g] for g in GROUPS}
    got = {g: ps for g, ps in got.items() if ps}
    body = pg.head("집 구하는 법", "전세·월세·매매 계약 가이드", [("📘", f"글 {len(shown):,}편"), ("📅", f"{pg.day_ko(today)}")],
                   lead="집을 구할 때 많이들 하는 고민을 차례대로 풀었어요. 지금 내가 있는 단계를 골라 보세요.", pic=PATH)
    body += pg.card(pg.h2("📋", "어느 단계인가요") + '<ol class="road">' + "".join(
        f'<li><a href="#s{i}">{pg.ico(GROUPS[g][0])}<span><b>{e(g)}</b><small>{e(GROUPS[g][1])}</small></span></a></li>' for i, g in enumerate(got)) + "</ol>")
    body += pg.card(pg.h2("🔥", "새로 올라온 글") + '<ul class="posts">' + "".join(tile(p, pg, i > 1) for i, p in enumerate(shown[::-1][:6])) + "</ul>")
    for i, (g, ps) in enumerate(got.items()):
        body += pg.card(pg.h2("📘", e(g)) + '<ul class="links">' + "".join(
            f'<li><a href="{pg.href(path_of(p))}"><b>{e(p["title"])}</b></a></li>' for p in ps) + "</ul>", sid=f"s{i}")
    body += pg.quick(PATH)
    return pg.page(f"집 구하는 법 - 전세·월세·매매 계약 전 확인할 것 | {pg.NAME}",
                   "전세·월세·매매 집 구하는 법을 차례대로 정리했어요. 예산과 대출, 집 보러 갈 때 볼 것, 등기부등본, 계약서 특약, 전입신고와 확정일자, 보증금 돌려받는 법까지.",
                   PATH, body, [("집 구하는 법", PATH)], updated=today, kind="CollectionPage", main=pg.items_ld((p["title"], path_of(p)) for p in shown[::-1]))



def feed(shown: list[dict], pg) -> str:
    """새 글 목록(RSS). 검색엔진이 새 글을 빨리 찾게 한다."""
    def item(p):
        url = pg.SITE + pg.href(path_of(p))
        when = dt.datetime.fromisoformat(p["date"] + "T05:10:00+09:00")
        return f"<item><title>{e(p['title'])}</title><link>{e(url)}</link><guid>{e(url)}</guid><category>{e(p['group'])}</category><pubDate>{format_datetime(when)}</pubDate><description>{e(p['desc'])}</description></item>"
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
            f"<title>{pg.NAME} 집 구하는 법</title><link>{e(pg.SITE + pg.href(PATH))}</link><description>전세·월세·매매 집 구하는 법</description><language>ko</language>"
            + "".join(item(p) for p in shown[::-1][:50]) + "</channel></rss>\n")


def check(posts: list[dict]) -> list[str]:
    """글의 모양이 맞는지. 어긋난 것을 모두 적어 돌려준다(test_blog.py)."""
    bad = []
    seen: dict[str, set] = {"n": set(), "slug": set(), "title": set(), "keyword": set()}
    for p in posts:
        who = f"{p.get('n')} {p.get('slug')}"
        say = lambda ok, t: None if ok else bad.append(f"{who}: {t}")
        for k, got in seen.items():
            say(p[k] not in got, f"{k} 가 겹친다")
            got.add(p[k])
        dt.date.fromisoformat(p["date"])
        say(re.fullmatch(r"[가-힣a-zA-Z0-9]+(-[가-힣a-zA-Z0-9]+)*", p["slug"]), "slug")
        say(p["group"] in GROUPS, f"묶음 {p['group']}")
        say(12 <= len(p["title"]) <= 42, f"제목 길이 {len(p['title'])}")
        say(60 <= len(p["desc"]) <= 150, f"설명 길이 {len(p['desc'])}")
        say(10 <= len(p.get("alt", "")) <= 90, "그림 설명")
        say(40 <= len(p["answer"]) <= 260, f"답 길이 {len(p['answer'])}")
        fig = p["figure"]
        say(fig["type"] in TYPES and fig["title"], "그림 갈래")
        if fig["type"] == "compare":
            say(2 <= len(fig["rows"]) <= 7 and all(len(r) == len(fig["cols"]) for r in fig["rows"]), "비교표의 칸 수")
        else:
            say(3 <= len(fig["items"]) <= 7 and all(len(x) == 2 and x[0] and x[1] for x in fig["items"]), "그림의 차례")
        say(3 <= len(p["sections"]) <= 6 and all(s["h"] and s["p"] for s in p["sections"]), "본문 마디")
        say(sum(len(x) for s in p["sections"] for x in s["p"] + s.get("list", [])) >= 700, "본문이 짧다")
        say(2 <= len(p["faq"]) <= 4, "물음 수")
        say(p["sources"] and all(u.startswith("https://") for _, u in p["sources"]), "참고한 곳")
        text = json.dumps(p, ensure_ascii=False)
        say(not re.search(r"<[a-z/]|\*\*|\]\(|TODO|확인 못 함", text), "표시 글자가 남아 있다")
    return bad
