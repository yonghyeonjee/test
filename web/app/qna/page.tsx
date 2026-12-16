import type { Metadata } from "next";
import Link from "next/link";
import JsonLd from "@/components/JsonLd";
import PageBanner from "@/components/PageBanner";
import { IllusHelper } from "@/components/Illus";
import { qnaHref } from "@/lib/qnaAi";
import { pageGraph } from "@/lib/schema";
import { withOg } from "@/lib/seo";
import { svcConfigured, svcDb } from "@/lib/svcDb";

/** 질문과 답 목록(2026-12-03). 공개된 것만, 최근 고친 순. */
export const revalidate = 3600;

const DESC = "지원금·공공기관 채용·자격증을 두고 자주 묻는 질문과 답을 모았습니다. 질문마다 따로 답이 있어 필요한 것만 찾아볼 수 있습니다.";

async function load(): Promise<{ slug: string; question: string }[]> {
  if (!svcConfigured()) return [];
  const { data } = await svcDb().from("qna").select("slug, question")
    .eq("status", "published").order("updated_at", { ascending: false }).limit(200);
  return (data as { slug: string; question: string }[] | null) ?? [];
}

// 공개된 글이 하나도 없을 때는 빈 목록이 검색엔진에 잡히지 않게 한다.
export async function generateMetadata(): Promise<Metadata> {
  const rows = await load();
  return withOg({
    title: "질문과 답 — 지원금·채용·자격증 자주 묻는 것",
    description: DESC,
    alternates: { canonical: "/qna" },
    ...(rows.length ? {} : { robots: { index: false, follow: true } }),
  });
}

export default async function QnaIndexPage() {
  const rows = await load();
  return (
    <div className="pb-4">
      <JsonLd data={pageGraph({ path: "/qna", name: "질문과 답", description: DESC })} />
      <PageBanner tone="indigo" eyebrow="질문과 답" title="자주 묻는 것을 모았습니다" sub={DESC} art={<IllusHelper />} />
      <section className="mt-10">
        {rows.length === 0 ? (
          <p className="text-[14.5px] text-muted">아직 올라온 질문이 없습니다.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {rows.map((r) => (
              <li key={r.slug}>
                <Link href={qnaHref(r.slug)} className="card block px-4 py-3 text-[15px] font-semibold text-ink2 hover:text-brand">
                  {r.question}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
