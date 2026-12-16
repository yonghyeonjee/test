import Anthropic from "@anthropic-ai/sdk";
import { HELPER_MODEL } from "./helperAi";
import { svcConfigured, svcDb } from "./svcDb";
import { unifiedSearch } from "./search";

/**
 * 질문과 답 게시판(2026-12-03, sql/025).
 *
 * 도우미에 자주 들어온 질문을 관리자 화면에서 골라 "초안 만들기"를 누르면, 그 말로 사이트를 찾은 목록을 근거로
 * Claude 가 초안을 쓴다. 초안은 draft 로만 들어가고, 사람이 읽고 "공개"를 눌러야 /qna/<slug> 로 보인다.
 * 공개된 답은 도우미가 다시 쓴다 — 같은 찾는 말이 들어오면 Claude 를 다시 부르지 않고 그 답과 주소를 준다.
 */

const SYSTEM = `당신은 K나라지원 사이트의 "질문과 답" 글을 씁니다.
- 한국어 존댓말로, 쉬운 말로 씁니다. 첫 문단에서 질문에 대한 답을 한두 문장으로 먼저 말합니다.
- 근거는 아래 "사이트에서 찾은 것"뿐입니다. 거기에 없는 자격 요건·금액·날짜·절차를 지어내지 않습니다. 모르면 "공고 원문에서 확인하세요"라고 합니다.
- 찾은 것이 질문과 맞지 않거나 없으면 솔직히 그렇다고 쓰고, 이 사이트에서 다시 찾는 방법(직무 이름만 적기, 지역 + 직무, 지원금 이름)을 안내합니다.
- 주소(URL)는 쓰지 않습니다. 제목·목록·굵은 글씨 없이 문단으로만 씁니다. 문단 사이는 빈 줄 하나로 나눕니다.
- 3~5문단, 모두 8~14문장 안팎으로 씁니다.`;

export type QnaRow = { slug: string; question: string; answer: string | null; status: "draft" | "published"; terms: string | null; asked: number; updated_at: string };

/** 찾는 말 → 주소 조각. 한글·영문·숫자와 하이픈만 남긴다. 한 번 정하면 바꾸지 않는다. */
export function slugOf(terms: string): string {
  return terms.trim().toLowerCase().replace(/\s+/g, "-").replace(/[^가-힣a-z0-9-]/g, "").replace(/-+/g, "-").replace(/^-|-$/g, "").slice(0, 60);
}

export const qnaHref = (slug: string) => `/qna/${encodeURIComponent(slug)}`;

/** 찾은 것을 한 줄씩 적는다. 목록이 없으면 "(없음)". */
async function foundList(terms: string): Promise<string> {
  const r = await unifiedSearch(terms);
  const rows: string[] = [];
  for (const j of r.jobs.items.slice(0, 6)) rows.push(`[채용] ${j.title} (${[j.org, j.open ? "접수 중" : "마감"].filter(Boolean).join(", ")})`);
  for (const p of r.welfare.items.slice(0, 4)) rows.push(`[지원사업] ${p.title} (${p.sigungu || p.sido || "전국"})`);
  for (const p of r.business.items.slice(0, 3)) rows.push(`[기업 지원] ${p.title}${p.org_name ? ` (${p.org_name})` : ""}`);
  for (const l of r.licenses.items.slice(0, 4)) rows.push(`[자격증] ${l.name}${l.series ? ` (${l.series})` : ""}`);
  for (const g of r.guides.slice(0, 4)) rows.push(`[안내 글] ${g.title}`);
  return rows.length ? rows.join("\n") : "(없음)";
}

/** 질문 하나의 초안을 쓴다. Claude 설정이 없거나 실패하면 null. */
export async function draftAnswer(question: string, terms: string): Promise<string | null> {
  if (!(process.env.ANTHROPIC_API_KEY ?? "").trim()) return null;
  try {
    const client = new Anthropic({ apiKey: process.env.ANTHROPIC_API_KEY });
    const found = await foundList(terms);
    // 도우미(lib/helperAi)와 같은 꼴로 부른다. 관리자 화면 서버 액션은 60초 안에 끝나야 해서 effort 를 낮춘다.
    const res = await client.beta.messages.create({
      model: HELPER_MODEL,
      max_tokens: 2000,
      betas: ["server-side-fallback-2026-07-01"],
      fallbacks: "default",
      output_config: { effort: "low" },
      system: SYSTEM,
      messages: [{ role: "user", content: `질문: ${question}\n\n사이트에서 찾은 것:\n${found}` }],
    });
    const text = res.content.flatMap((b) => (b.type === "text" ? [b.text] : [])).join("").trim();
    return text || null;
  } catch (e) {
    console.warn("[qna-draft]", e instanceof Error ? e.message : e);
    return null;
  }
}

/** 초안을 표에 쓴다. 같은 주소가 이미 있으면 덮지 않는다(사람이 고친 글을 지킨다). */
export async function saveDraft(question: string, terms: string, answer: string, asked: number) {
  const slug = slugOf(terms);
  if (!svcConfigured() || !slug) return { ok: false as const, reason: "slug" };
  const db = svcDb();
  const { data: row } = await db.from("qna").select("slug").eq("slug", slug).maybeSingle();
  if (row) return { ok: false as const, reason: "exists", slug };
  const { error } = await db.from("qna").insert({ slug, question, answer, status: "draft", terms, asked });
  return error ? { ok: false as const, reason: "insert" } : { ok: true as const, slug };
}

/** 관리자가 고친 것(질문·본문·공개 여부)을 쓴다. */
export async function updateQna(slug: string, patch: { question?: string; answer?: string; status?: "draft" | "published" }) {
  if (!svcConfigured()) return false;
  const { error } = await svcDb().from("qna").update({ ...patch, updated_at: new Date().toISOString() }).eq("slug", slug);
  return !error;
}

/** 도우미가 다시 쓸 공개된 답. 찾는 말로 맞춘다. */
export async function findPublished(terms: string): Promise<Pick<QnaRow, "slug" | "question" | "answer"> | null> {
  const slug = slugOf(terms);
  if (!svcConfigured() || !slug) return null;
  const { data } = await svcDb().from("qna").select("slug, question, answer")
    .eq("slug", slug).eq("status", "published").maybeSingle();
  const row = data as Pick<QnaRow, "slug" | "question" | "answer"> | null;
  return row?.answer ? row : null;
}
