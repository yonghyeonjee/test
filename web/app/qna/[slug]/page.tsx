import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import JsonLd from "@/components/JsonLd";
import PageBanner from "@/components/PageBanner";
import { IllusHelper } from "@/components/Illus";
import { qnaHref, type QnaRow } from "@/lib/qnaAi";
import { pageGraph } from "@/lib/schema";
import { withOg } from "@/lib/seo";
import { svcConfigured, svcDb } from "@/lib/svcDb";

/** 질문과 답 한 편(2026-12-03, sql/025). 공개된(published) 것만 보인다. 관리자가 고치면 바로 다시 만든다(api/qna/update). */
export const revalidate = 3600;

type Row = Pick<QnaRow, "slug" | "question" | "answer" | "updated_at">;

async function load(raw: string): Promise<Row | null> {
  if (!svcConfigured()) return null;
  let slug = raw;
  try { slug = decodeURIComponent(raw); } catch { /* 이미 풀린 값 */ }
  const { data } = await svcDb().from("qna").select("slug, question, answer, updated_at")
    .eq("slug", slug).eq("status", "published").maybeSingle();
  const row = data as Row | null;
  return row?.answer ? row : null;
}

const parasOf = (s: string | null) => (s ?? "").split(/\n{2,}/).map((p) => p.trim()).filter(Boolean);

export async function generateMetadata({ params }: { params: { slug: string } }): Promise<Metadata> {
  const row = await load(params.slug);
  if (!row) return { title: "질문과 답", robots: { index: false, follow: true } };
  return withOg({
    title: `${row.question} — 질문과 답`,
    description: parasOf(row.answer).join(" ").replace(/\s+/g, " ").slice(0, 150),
    alternates: { canonical: qnaHref(row.slug) },
  });
}

export default async function QnaPage({ params }: { params: { slug: string } }) {
  const row = await load(params.slug);
  if (!row) notFound();
  const paras = parasOf(row.answer);
  return (
    <div className="pb-4">
      <JsonLd data={pageGraph({ path: qnaHref(row.slug), name: row.question, description: paras[0] ?? row.question })} />
      <PageBanner tone="indigo" eyebrow="질문과 답" title={row.question} sub={paras[0] ?? ""} art={<IllusHelper />} />
      <article className="mt-8 max-w-[44rem]">
        {paras.slice(1).map((p, i) => (
          <p key={i} className="mt-4 text-[15px] leading-[1.85] text-ink2 first:mt-0">{p}</p>
        ))}
        <p className="mt-8 text-[12.5px] leading-relaxed text-faint">
          사이트에 모인 공고와 안내를 바탕으로 AI가 쓰고 사람이 확인한 답입니다. 자격·금액·마감일은 공고 원문에서 다시 확인하세요.
          {" "}최종 수정 {new Date(row.updated_at).toLocaleDateString("ko-KR", { timeZone: "Asia/Seoul" })}.
        </p>
        <div className="mt-6 flex flex-wrap gap-x-5 gap-y-2 text-[14px]">
          <Link href="/qna" className="font-semibold text-brand underline underline-offset-4">질문과 답 목록</Link>
          <Link href="/ai-helper" className="font-semibold text-brand underline underline-offset-4">AI 정책 도우미에게 더 묻기</Link>
        </div>
      </article>
    </div>
  );
}
