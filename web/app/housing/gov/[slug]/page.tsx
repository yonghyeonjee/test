import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

import AdSlot from "@/components/AdSlot";
import Faq from "@/components/Faq";
import HomeLoanRates from "@/components/HomeLoanRates";
import JsonLd from "@/components/JsonLd";
import MidAd from "@/components/MidAd";
import PromoBanner from "@/components/PromoBanner";
import ShareButton from "@/components/ShareButton";
import {
  GOV_SLUGS, KINDS, WHO, countOf, govBySlug, govPath, housingCounts, housingPath, type Count,
} from "@/lib/housing";
import { govDetail } from "@/lib/housingGov";
import { pageGraph } from "@/lib/schema";
import { withOg } from "@/lib/seo";

/**
 * 정부 주거 상품 상세(2027-01-01). 주거 지원 쪽의 정부 상품 카드가 요약 세 줄 뒤에 곧장 기관 누리집으로 나가던 것을,
 * 조건·한도·금리·신청 순서를 여기서 먼저 읽고 신청할 때만 나가게 한다.
 * 위에서부터: 숫자 넷 → 내가 되는지 → 한도·금리·우대 → 신청 순서 → 신청 버튼 → 같이 받는 지자체 지원 → 문답.
 */
export const revalidate = 21600;
export const dynamicParams = false;

export function generateStaticParams() {
  return GOV_SLUGS.map((slug) => ({ slug }));
}

export function generateMetadata({ params }: { params: { slug: string } }): Metadata {
  const d = govDetail(params.slug);
  if (!d) return withOg({ title: "찾을 수 없는 쪽" });
  return withOg({
    title: d.title,
    description: `${d.lead} ${d.facts.map((f) => `${f.label} ${f.value}`).join(", ")}.`,
    keywords: d.keywords,
    alternates: { canonical: govPath(params.slug) },
  });
}

export default async function Page({ params }: { params: { slug: string } }) {
  const found = govBySlug(params.slug);
  const d = govDetail(params.slug);
  if (!found || !d) notFound();
  const { gov, cells } = found;
  const counts = await housingCounts().catch(() => [] as Count[]);
  const isBuy = cells.some((c) => c.kind === "buy");
  const isJeonse = cells.some((c) => c.kind === "jeonse");
  const name = gov.name.replace(/\s*\(.*\)$/, "");
  const path = govPath(params.slug);
  const ld = pageGraph({
    path,
    name: d.title,
    description: d.lead,
    dateModified: d.checked,
    crumbs: [{ name: "주거 지원", path: "/housing" }, { name }],
  });

  return (
    <div className="pb-4">
      <JsonLd data={ld} />
      <nav aria-label="위치" className="mt-2 text-[13px] text-muted">
        <Link href="/housing" className="hover:text-brand">주거 지원</Link>
        {" · "}
        <Link href={housingPath(cells[0].kind, cells[0].who)} className="hover:text-brand">
          {WHO[cells[0].who].label} {KINDS[cells[0].kind].label}
        </Link>
        {" · "}<span className="text-ink2">{name}</span>
      </nav>

      <header className="mt-3">
        <h1 className="display text-[1.6rem] leading-tight">{d.title}</h1>
        <p className="num mt-2 text-xs text-faint">{d.checked} 기준</p>
        <p className="mt-3 text-[15.5px] leading-[1.85] text-ink2">{d.lead}</p>
      </header>

      {/* 숫자 넷 */}
      <section className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
        {d.facts.map((f) => (
          <div key={f.label} className="card p-4">
            <p className="text-[13px] text-muted"><span aria-hidden className="mr-1">{f.emoji}</span>{f.label}</p>
            <p className="num mt-1.5 text-[1.0625rem] font-extrabold leading-snug">{f.value}</p>
            {f.sub && <p className="mt-1 text-[12.5px] leading-snug text-muted">{f.sub}</p>}
          </div>
        ))}
      </section>

      <div className="mt-5 flex flex-wrap gap-3">
        <a href="#apply" className="btn btn-primary px-5 py-3">신청 방법 보기</a>
        <ShareButton title={d.title} />
      </div>

      {/* 내가 되는지 */}
      <section className="mt-10">
        <h2 className="sec-title text-[1.0625rem] font-extrabold">✅ 내가 받을 수 있나</h2>
        <ul className="rows mt-4 rounded-card border border-line bg-surface px-5">
          {d.checks.map((c) => (
            <li key={c} className="flex gap-3 py-3 text-[14.5px] leading-relaxed text-ink2">
              <span aria-hidden className="mt-[3px] grid h-[18px] w-[18px] shrink-0 place-items-center rounded-full bg-brandSoft text-[11px] font-bold text-brand">✓</span>
              <span>{c}</span>
            </li>
          ))}
        </ul>
        <div className="mt-3 flex flex-wrap gap-2">
          <Link href="/blog/income" className="chip !py-1.5 !text-[13px] font-semibold text-brand">내 소득이 중위소득 몇 %인지 계산 →</Link>
          {isBuy && <Link href="/money/home-loan" className="chip !py-1.5 !text-[13px] font-semibold text-brand">디딤돌·보금자리론 이번 달 금리 →</Link>}
          {isJeonse && <Link href="/money/jeonse" className="chip !py-1.5 !text-[13px] font-semibold text-brand">은행별 전세대출 금리 비교 →</Link>}
        </div>
      </section>

      {/* 요약 — 본문 블록이 없는 상품은 이 세 줄이 알맹이다 */}
      {d.blocks.length === 0 && (
        <section className="mt-10">
          <h2 className="sec-title text-[1.0625rem] font-extrabold">📋 대상과 내용</h2>
          <div className="card mt-4 p-5">
            <dl className="space-y-2 text-[14.5px] leading-relaxed">
              <div className="flex gap-3"><dt className="w-14 shrink-0 text-muted">대상</dt><dd className="text-ink2">{gov.who}</dd></div>
              <div className="flex gap-3"><dt className="w-14 shrink-0 text-muted">내용</dt><dd className="text-ink2">{gov.what}</dd></div>
              <div className="flex gap-3"><dt className="w-14 shrink-0 text-muted">조건</dt><dd className="text-ink2">{gov.cond.join(" · ")}</dd></div>
            </dl>
          </div>
        </section>
      )}

      {d.blocks.map((b, i) => (
        <section key={b.h} className="mt-10">
          <h2 className="sec-title text-[1.0625rem] font-extrabold"><span aria-hidden className="mr-1.5">{b.emoji}</span>{b.h}</h2>
          {b.kind === "table" && (
            <div className="card mt-4 overflow-x-auto">
              <table className="w-full min-w-[420px] text-[14px]">
                <thead>
                  <tr className="border-b border-line bg-ground text-left text-[12.5px] text-muted">
                    {b.head.map((h, j) => <th key={h} className={`px-4 py-2.5 font-semibold ${j > 0 ? "text-right" : ""}`}>{h}</th>)}
                  </tr>
                </thead>
                <tbody className="rows">
                  {b.rows.map((r) => (
                    <tr key={r[0]}>
                      {r.map((c, j) => (
                        <td key={j} className={`px-4 py-2.5 ${j > 0 ? "num text-right font-semibold" : "text-ink2"}`}>{c}</td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {/* 표 아래에 덧붙는 설명도 같은 목록으로 그린다(2027-01-01). */}
          {b.items && b.items.length > 0 && (
            <ul className={`card space-y-2.5 p-5 text-[14.5px] leading-relaxed text-ink2 ${b.kind === "table" ? "mt-3" : "mt-4"}`}>
              {b.items.map((t) => (
                <li key={t} className="flex gap-2.5"><span aria-hidden className="mt-[9px] h-1.5 w-1.5 shrink-0 rounded-full bg-brand" /><span>{t}</span></li>
              ))}
            </ul>
          )}
          {b.note && <p className="mt-2 text-xs leading-relaxed text-muted">{b.note}</p>}
          {i === 1 && <MidAd name="detail_mid" context="general" seed={`housing-gov-${params.slug}`} className="mt-10" />}
        </section>
      ))}

      {isBuy && (
        <section className="mt-10">
          <h2 className="sec-title text-[1.0625rem] font-extrabold">📅 이번 달 금리</h2>
          <div className="mt-4"><HomeLoanRates compact /></div>
        </section>
      )}

      {/* 신청 순서 */}
      <section id="apply" className="mt-12 scroll-mt-24">
        <h2 className="sec-title text-[1.0625rem] font-extrabold">📝 신청 순서</h2>
        <ol className="mt-4 grid gap-3">
          {d.steps.map((s, i) => (
            <li key={s.h} className="card flex gap-4 p-4">
              <span className="num grid h-8 w-8 shrink-0 place-items-center rounded-full bg-brand text-[14px] font-extrabold text-white">{i + 1}</span>
              <div>
                <p className="text-[15px] font-extrabold leading-snug">{s.h}</p>
                <p className="mt-1 text-[14.5px] leading-relaxed text-ink2">{s.p}</p>
              </div>
            </li>
          ))}
        </ol>

        <div className="card mt-4 p-5">
          <p className="text-[15px] font-extrabold">조건이 맞으면 여기서 신청합니다</p>
          <div className="mt-3 flex flex-wrap gap-3">
            <a href={d.apply.href} target="_blank" rel="noopener noreferrer" className="btn btn-primary px-5 py-3">
              {d.apply.label} ↗
            </a>
            <a href={gov.href} target="_blank" rel="noopener noreferrer" className="btn btn-ghost px-5 py-3">
              기관 안내 원문 자세히 보기 ↗
            </a>
          </div>
          {d.contacts && (
            <>
              <p className="mt-5 text-[13px] text-muted">창구에서 신청할 수 있는 은행</p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {d.contacts.map((c) => (
                  <a key={c.name} href={`tel:${c.tel}`} className="chip !py-1.5 !text-[13px]">
                    {c.name} <span className="num text-[12px] text-faint">{c.tel}</span>
                  </a>
                ))}
              </div>
            </>
          )}
          <p className="mt-4 text-xs leading-relaxed text-muted">
            금리와 한도는 정부 고시로 바뀝니다. 위 숫자는 {d.checked} 기준이니 신청 전에 기관 안내에서 한 번 더 확인하세요.
          </p>
        </div>
      </section>

      {/* 같이 받는 지자체 지원 */}
      <section className="mt-12">
        <h2 className="sec-title text-[1.0625rem] font-extrabold">🏘️ 같이 받을 수 있는 지자체 지원</h2>
        <p className="mt-2 text-[14.5px] leading-relaxed text-muted">
          시·군의 이자·월세 지원은 정부 상품과 함께 받는 경우가 많습니다. 지금 접수 중인 사업을 보세요.
        </p>
        <div className="mt-3 grid gap-2 sm:grid-cols-3">
          {cells.map((c) => {
            const n = countOf(counts, c.kind, c.who);
            return (
              <Link key={`${c.who}-${c.kind}`} href={housingPath(c.kind, c.who)}
                    className="card card-link flex items-center justify-between px-4 py-3 text-[14.5px]">
                <span><b>{WHO[c.who].label}</b> {KINDS[c.kind].title}</span>
                {counts.length > 0 && <span className="num text-xs text-muted">{n}건</span>}
              </Link>
            );
          })}
          <Link href="/housing" className="card card-link flex items-center justify-between px-4 py-3 text-[14.5px]">
            <span><b>주거 지원</b> 전체 보기</span><span aria-hidden className="text-muted">→</span>
          </Link>
        </div>
      </section>

      <Faq items={d.faq} />

      <AdSlot name="page_bottom" />
      <PromoBanner placement="housing-gov" context="general" />
    </div>
  );
}
