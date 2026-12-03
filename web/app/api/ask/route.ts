import { NextResponse } from "next/server";
import { HELPER_JOB_INTENT, HELPER_LICENSE_INTENT, HELPER_WELFARE_INTENT, HELPER_YIELD, helperTerms, matchFaq } from "@/lib/helperFaq";
import { aiAnswer, convOf, logQuestion, type AiItem } from "@/lib/helperAi";
import { findPublished, qnaHref } from "@/lib/qnaAi";
import { allow, ipOf } from "@/lib/rateLimit";
import { JOB_INTENT, unifiedSearch, type SectionKey } from "@/lib/search";

/**
 * 응답 도우미의 답(2026-11-27). 물어본 한 줄을 받아
 *   1) 정해진 질문에 가까우면 그 질문의 번호를 돌려주고(답 글은 화면이 갖고 있다),
 *   2) 아니면 군말을 떼고 통합 검색(lib/search)으로 찾아 갈래별로 몇 건씩 돌려준다.
 *   3) 2)에는 Claude 가 찾은 목록만 근거로 쓴 짧은 답(answer)을 붙인다(2026-12-01, lib/helperAi).
 *      설정이 없거나 실패하면 answer 없이 검색 결과만 — 화면은 전처럼 정해진 문장을 쓴다.
 * 들어온 질문은 모두 helper_question 에 모은다(안내 글·정해진 답을 만들 재료).
 */
export const dynamic = "force-dynamic";

type Item = { href: string; title: string; sub: string };
type Sec = { key: SectionKey; label: string; total: number; href: string; items: Item[] };

const PER = 4;
const AI_PER_MIN = 8;   // 한 사람(IP)이 1분에 받을 수 있는 Claude 답. 넘으면 검색 결과만.
const md = (d: string | null | undefined) => (d ? `${Number(d.slice(5, 7))}.${Number(d.slice(8, 10))} 마감` : null);
const join = (xs: (string | null | undefined | false)[]) => xs.filter(Boolean).join(" · ");
const HEAD = { "Cache-Control": "private, max-age=60", "X-Robots-Tag": "noindex" };

export async function GET(req: Request) {
  const url = new URL(req.url);
  const text = (url.searchParams.get("q") ?? "").trim().slice(0, 80);
  const conv = convOf(url.searchParams.get("c"));
  if (text.length < 2) return NextResponse.json({ kind: "empty" }, { headers: HEAD });

  const faq = matchFaq(text);
  const terms = helperTerms(text);
  if (faq && !(HELPER_YIELD.has(faq.id) && terms)) {
    logQuestion({ question: text, terms, kind: "faq", answer: faq.id, conv });
    return NextResponse.json({ kind: "faq", faq: faq.id }, { headers: HEAD });
  }
  if (!terms) {
    logQuestion({ question: text, kind: "empty", conv });
    return NextResponse.json({ kind: "empty" }, { headers: HEAD });
  }

  const more = `/search?q=${encodeURIComponent(terms)}`;
  try {
    const r = await unifiedSearch(terms);
    const all: Record<SectionKey, Sec> = {
      jobs: {
        key: "jobs", label: r.jobs.items.some((j) => j.open) ? "접수 중인 채용 공고" : "지난 채용 공고", total: r.jobs.total || r.jobs.items.length, href: r.jobs.href,
        items: r.jobs.items.slice(0, PER).map((j) => ({
          href: `/jobs/${encodeURIComponent(j.id)}`, title: j.title, sub: join([j.org, j.open ? md(j.end) : "마감"]),
        })),
      },
      welfare: {
        key: "welfare", label: "지원사업", total: r.welfare.total, href: r.welfare.href,
        items: r.welfare.items.slice(0, PER).map((p) => ({
          href: `/p/${encodeURIComponent(p.source_id)}`, title: p.title,
          sub: join([p.sigungu || p.sido || "전국", p.is_always_on ? "상시 접수" : md(p.apply_end)]),
        })),
      },
      business: {
        key: "business", label: "기업·창업 지원사업", total: r.business.total, href: r.business.href,
        items: r.business.items.slice(0, PER).map((p) => ({
          href: `/p/${encodeURIComponent(p.source_id)}`, title: p.title,
          sub: join([p.org_name, p.is_always_on ? "상시 접수" : md(p.apply_end)]),
        })),
      },
      licenses: {
        key: "licenses", label: "자격증", total: r.licenses.total, href: r.licenses.href,
        items: r.licenses.items.slice(0, PER).map((l) => ({
          href: `/license/${encodeURIComponent(l.code)}`, title: l.name, sub: join([l.series, l.field]),
        })),
      },
      guides: {
        key: "guides", label: "안내 글", total: r.guides.length, href: more,
        items: r.guides.slice(0, PER).map((g) => ({ href: g.href, title: g.title, sub: g.tag })),
      },
      agency: { key: "agency", label: "공공기관 사업", total: 0, href: r.agency.href, items: [] },
    };
    // 물은 갈래만 답한다. 검색은 모든 갈래를 찾지만, "간호사 채용"에 지원사업이, "청년 월세 지원금"에 채용 공고가
    // 섞여 나오면 엉뚱한 답으로 읽힌다. 갈래를 알 수 없는 말은 검색이 정한 순서 그대로.
    // 직업 이름만 적어도("경비", "간호사") 채용으로 답한다. 전에는 "경비"에 "어린이집 필요경비"·"이사비용" 같은
    // 지원사업이 섞였다(2026-12-01 제보). 지원금·자격증을 묻는 말이 같이 있으면 그쪽이 먼저다.
    const welfare = HELPER_WELFARE_INTENT.test(text), license = HELPER_LICENSE_INTENT.test(text);
    const order: SectionKey[] = HELPER_JOB_INTENT.test(text) ? ["jobs", "licenses", "guides"]
      : license ? ["licenses", "guides", "jobs"]
      : welfare ? (r.welfare.items.length ? ["welfare", "guides"] : ["business", "guides"])
      : JOB_INTENT.test(terms) ? ["jobs", "licenses", "guides"]
      : r.order;
    const sections = order.map((k) => all[k]).filter((s) => s.items.length > 0).slice(0, 3);
    const n = sections.reduce((a, s) => a + s.total, 0);

    const items: AiItem[] = sections.flatMap((s) => s.items.map((x) => ({ section: s.label, title: x.title, sub: x.sub })));
    // 질문과 답(sql/025)에 공개된 글이 있으면 그 답을 다시 쓴다 — Claude 를 부르지 않고, 글 주소를 함께 준다.
    const saved = await findPublished(terms).catch(() => null);
    const qna = saved ? { href: qnaHref(saved.slug), label: "정리된 답 전체 보기" } : null;
    const ai = saved?.answer ? { text: saved.answer.slice(0, 1200), model: "qna" }
      : allow(`ask-ai:${ipOf(req)}`, AI_PER_MIN) ? await aiAnswer(text, terms, r.bits, items, n) : null;
    const kind = sections.length ? "search" : "none";
    logQuestion({ question: text, terms, kind, n, answer: ai?.text, model: ai?.model, conv });

    if (!sections.length) return NextResponse.json({ kind, terms, bits: r.bits, more, faq: faq?.id ?? null, answer: ai?.text ?? null, qna }, { headers: HEAD });
    return NextResponse.json({ kind, terms, bits: r.bits, sections, more, answer: ai?.text ?? null, qna }, { headers: HEAD });
  } catch (e) {
    console.warn("[ask]", e instanceof Error ? e.message : e);
    logQuestion({ question: text, terms, kind: "error", conv });
    return NextResponse.json({ kind: "error", terms, more }, { headers: HEAD });
  }
}
