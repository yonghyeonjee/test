import { Fragment } from "react";
import Link from "next/link";
import PortalSearch from "@/components/PortalSearch";
import ProgramEntry from "@/components/ProgramEntry";
import RegionNarrow from "@/components/RegionNarrow";
import { agencyHref } from "@/lib/agencyStore";
import TopStripAd from "@/components/TopStripAd";
import { Box, HotRank } from "@/components/PortalHome";
import { SEARCH_SUGGEST, type JobHit, type SearchResult, type SectionKey } from "@/lib/search";

/**
 * 검색 결과 화면의 몸통. 통합 검색(/search)과 사업자 검색(/business/search)이
 * 같은 것을 쓴다 — 갈래의 차례와 보이는 갈래만 다르다.
 *
 *  - all: 복지 → 기업 → 채용 → 안내 글 → 자격증 → 공공기관
 *  - business: 기업 → 공공기관 → 안내 글. 복지·채용·자격증은 건수만 적고 통합 검색으로 보낸다.
 */
export type Scope = "all" | "business";

const H2 = "text-[1.0625rem] font-bold";

function Head({ title, n, href, hint }: { title: string; n: number; href: string; hint: string }) {
  return (
    <div className="mb-3 flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
      <h2 className={H2}>
        {title} <span className="num ml-1 text-sm font-semibold text-brand">{n.toLocaleString("ko-KR")}건</span>
      </h2>
      <Link href={href} className="text-[13px] text-muted underline underline-offset-4 hover:text-brand">
        {hint} →
      </Link>
    </div>
  );
}

/** 갈래 끝의 "모두 보기"(2026-12-24). 다섯 건을 다 읽은 자리에서 바로 이어 보게. 전에는 제목 옆 작은 글씨뿐이었다. */
function More({ href, n, what }: { href: string; n: number; what: string }) {
  return (
    <Link href={href} className="btn btn-ghost mt-3 w-full py-3 text-[14px]">
      {what} <span className="num mx-1 text-brand">{n.toLocaleString("ko-KR")}건</span> 모두 보기 ›
    </Link>
  );
}

function JobRow({ j }: { j: JobHit }) {
  return (
    <Link href={`/jobs/${encodeURIComponent(j.id)}`} className="card card-link block px-4 py-3">
      <div className="flex flex-wrap items-center gap-1.5 text-[12px]">
        <span className={`rounded-pill px-2 py-0.5 font-semibold ${j.open ? "bg-brandSoft text-brand" : "bg-ground text-muted"}`}>
          {j.open ? "접수 중" : "마감"}
        </span>
        {j.hire && <span className="text-muted">{j.hire}</span>}
        {j.end && <span className="num text-faint">~{j.end.slice(5).replace("-", ".")}</span>}
      </div>
      <b className="mt-1 block text-[15px] leading-snug">{j.title}</b>
      <p className="mt-0.5 text-[13px] text-muted">{[j.org, j.region].filter(Boolean).join(" · ")}</p>
    </Link>
  );
}

/** 연관 검색어 줄. 누르면 그 말로 다시 찾는다. */
function Related({ terms, base, label = "연관 검색어" }: { terms: string[]; base: string; label?: string }) {
  if (!terms.length) return null;
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <span className="mr-1 flex items-center gap-1 text-[12.5px] font-semibold text-muted">
        <svg viewBox="0 0 20 20" className="h-3.5 w-3.5 text-brand" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M4 10h12M11 5l5 5-5 5" />
        </svg>
        {label}
      </span>
      {terms.map((t) => (
        <Link key={t} href={`${base}?q=${encodeURIComponent(t)}`} className="chip !py-1 !text-[13px]">{t}</Link>
      ))}
    </div>
  );
}

export default function SearchView({
  q, r, idx, scope, eyebrow, title, sub, placeholder, placeholderNarrow, hot,
}: {
  q: string;
  r: SearchResult;
  idx: Record<string, { sido: string; full: string }>;
  scope: Scope;
  /** 많이 찾는 말(lib/hotTerms). 빈 검색창 아래와 빈 결과에 쓴다. */
  hot: string[];
  eyebrow: string;
  title: React.ReactNode;
  sub: string;
  placeholder?: string;
  placeholderNarrow?: string;
}) {
  const biz = scope === "business";
  const base = biz ? "/business/search" : "/search";
  const counts = (biz
    ? [
        ["기업", r.business.total, "business"],
        ["공공기관", r.agency.total, "agency"],
        ["안내 글", r.guides.length, "guides"],
      ]
    : ([
        ["복지", r.welfare.total, "welfare"],
        ["기업", r.business.total, "business"],
        ["채용", r.jobs.total, "jobs"],
        ["안내 글", r.guides.length, "guides"],
        ["자격증", r.licenses.total, "licenses"],
        ["공공기관", r.agency.total, "agency"],
      ] as [string, number, string][]).sort((a, b) => r.order.indexOf(a[2] as SectionKey) - r.order.indexOf(b[2] as SectionKey))
    ) as readonly (readonly [string, number, string])[];
  const grand = counts.reduce((a, c) => a + c[1], 0);
  // 사업자 검색에서 빼 둔 갈래. 건수만 적고 통합 검색으로 보낸다.
  const elsewhere = biz ? r.welfare.total + r.jobs.total + r.licenses.total : 0;
  // describe() 는 낱말도 "‘경비’ 포함" 으로 끼워 준다. 여기서는 낱말을 따로 적으므로 뺀다.
  const conds = r.bits.filter((b) => !b.endsWith(" 포함"));

  const welfare = r.welfare.total > 0 && !biz && (
    <section id="welfare" className="mt-10 scroll-mt-24">
      <Head title="개인·가구 복지" n={r.welfare.total} href={r.welfare.href} hint="지역·나이·상태 조건으로 상세 검색" />
      <div className="grid gap-3">
        {r.welfare.items.map((p) => <ProgramEntry key={p.id} p={p} myAge={r.parsed.age} compact />)}
      </div>
      {r.welfare.total > r.welfare.items.length && <More href={r.welfare.href} n={r.welfare.total} what="복지" />}
    </section>
  );
  const business = r.business.total > 0 && (
    <section id="business" className="mt-10 scroll-mt-24">
      <Head title="기업·소상공인 지원" n={r.business.total} href={r.business.href} hint="업종·업력·분야 조건으로 상세 검색" />
      <div className="grid gap-3">
        {r.business.items.map((p) => <ProgramEntry key={p.id} p={p} compact />)}
      </div>
      {r.business.total > r.business.items.length && <More href={r.business.href} n={r.business.total} what="기업 지원" />}
    </section>
  );
  const jobs = !biz && (r.jobs.total > 0 || r.jobs.items.length > 0) && (
    <section id="jobs" className="mt-10 scroll-mt-24">
      <Head title="공공기관 채용" n={r.jobs.total} href={r.jobs.href}
            hint={r.jobs.openOnly ? "지난 공고까지 보기 · 지역·고용형태로 상세 검색" : "지역·고용형태로 상세 검색"} />
      <p className="-mt-1 mb-3 text-[12.5px] text-faint">
        접수 중인 공고 기준입니다.
        {r.jobs.allTotal !== null && r.jobs.allTotal > r.jobs.total && ` 지난 공고까지 ${r.jobs.allTotal.toLocaleString("ko-KR")}건.`}
        {r.jobs.also.length > 0 && ` 연관어(${r.jobs.also.slice(0, 5).join("·")})도 같이 찾았습니다.`}
      </p>
      <div className="grid gap-2">
        {r.jobs.items.map((j) => <JobRow key={j.id} j={j} />)}
      </div>
      {r.jobs.total > r.jobs.items.length && <More href={r.jobs.href} n={r.jobs.total} what="채용 공고" />}
    </section>
  );
  const guides = r.guides.length > 0 && (
    <section id="guides" className="mt-10 scroll-mt-24">
      <Head title="안내 글·바로가기" n={r.guides.length} href="/blog" hint="안내 글 전체" />
      <div className="grid gap-2">
        {r.guides.map((g) => (
          <Link key={g.href} href={g.href} className="card card-link block px-4 py-3">
            <span className="text-[12px] font-semibold text-brand">{g.tag}</span>
            <b className="mt-0.5 block text-[15px] leading-snug">{g.title}</b>
            <p className="mt-0.5 text-[13px] leading-relaxed text-muted">{g.desc}</p>
          </Link>
        ))}
      </div>
    </section>
  );
  const licenses = !biz && r.licenses.total > 0 && (
    <section id="licenses" className="mt-10 scroll-mt-24">
      <Head title="국가자격" n={r.licenses.total} href={r.licenses.href} hint="계열·분야로 상세 검색" />
      <ul className="card divide-y divide-line">
        {r.licenses.items.map((l) => (
          <li key={l.code}>
            <Link href={`/license/${encodeURIComponent(l.code)}`} className="flex items-center justify-between gap-3 px-4 py-3 hover:text-brand">
              <span className="font-semibold">{l.name}</span>
              <span className="shrink-0 text-[12.5px] text-muted">{l.series}</span>
            </Link>
          </li>
        ))}
      </ul>
      {r.licenses.total > r.licenses.items.length && <More href={r.licenses.href} n={r.licenses.total} what="자격증" />}
    </section>
  );
  const agency = r.agency.total > 0 && (
    <section id="agency" className="mt-10 scroll-mt-24">
      <Head title="공공기관 사업" n={r.agency.total} href={r.agency.href} hint="생애주기·분야로 상세 검색" />
      <ul className="card divide-y divide-line">
        {r.agency.items.map((a) => (
          <li key={a.id} className="px-4 py-3">
            {/* 바깥 원문이 아니라 우리 상세 쪽으로(2026-11-15, /agency/{slug}). */}
            <Link href={agencyHref("business", a.id)} className="font-semibold hover:text-brand">{a.title}</Link>
            <p className="mt-0.5 text-[13px] text-muted">{[a.org, a.cate].filter(Boolean).join(" · ")}</p>
          </li>
        ))}
      </ul>
      {r.agency.total > r.agency.items.length && <More href={r.agency.href} n={r.agency.total} what="공공기관 사업" />}
    </section>
  );

  // 상세 검색: 지금 적은 말을 들고 조건을 더 거는 화면으로.
  const detail: [string, string][] = biz
    ? [["기업 — 지역·업종·업력·분야", r.business.href], ["공공기관 — 생애주기·분야", r.agency.href], ["통합 검색에서 전부 보기", `/search?q=${encodeURIComponent(q)}`]]
    : [["복지 — 지역·나이·고용·가구", r.welfare.href], ["기업 — 업종·업력·분야", r.business.href], ["채용 — 지역·고용형태·접수 중", r.jobs.href],
       ["자격증 — 계열·분야", r.licenses.href], ["공공기관 — 생애주기·분야", r.agency.href]];

  return (
    <div className="pb-4">
      {/* 검색창이 주인공. 머리말 검색창은 이 화면에서 숨긴다(두 개가 겹쳐 보였다). */}
      <section className="pt-5 sm:pt-8">
        <p className="eyebrow">{eyebrow}</p>
        <h1 className="display mt-1.5 text-[1.45rem] leading-tight sm:text-[1.7rem]">{title}</h1>
        {!q && <p className="mt-1.5 text-[13.5px] text-muted">{sub}</p>}
        <div className="mt-4 max-w-[46rem]">
          <PortalSearch index={idx} initial={q} scope={scope} hot={q ? [] : hot}
                        placeholder={placeholder} placeholderNarrow={placeholderNarrow} />
        </div>
      </section>

      <TopStripAd />

      {q ? (
        <>
          {/* 갈래 탭(네이버 결과 쪽의 통합·이미지·뉴스 줄 자리). 누르면 그 갈래로 내려간다. */}
          <nav aria-label="갈래" className="-mx-5 mt-3 flex overflow-x-auto border-b border-line px-5 text-[14.5px]
                                          [scrollbar-width:none] sm:mx-0 sm:px-0 [&::-webkit-scrollbar]:hidden">
            <span aria-current="page" className="relative shrink-0 px-3 py-2.5 font-extrabold text-ink
                                                 after:absolute after:inset-x-3 after:bottom-0 after:h-[3px] after:rounded-t after:bg-brand">
              통합 <span className="num ml-0.5 text-[12.5px] font-bold text-brand">{grand.toLocaleString("ko-KR")}</span>
            </span>
            {/* 0건인 갈래는 탭에서 뺀다(2026-11-15). 눌리지도 않는 회색 글자가 줄을 차지해 있는 갈래가 밀려났다. */}
            {counts.filter(([, n]) => n > 0).map(([label, n, id]) => (
              <a key={id} href={`#${id}`} className="shrink-0 px-3 py-2.5 font-semibold text-ink2 transition-colors hover:text-ink">
                {label} <span className="num ml-0.5 text-[12.5px] font-medium text-faint">{n.toLocaleString("ko-KR")}</span>
              </a>
            ))}
            {biz && elsewhere > 0 && (
              <Link href={`/search?q=${encodeURIComponent(q)}`} className="shrink-0 px-3 py-2.5 font-semibold text-ink2 hover:text-ink">
                개인 복지·채용·자격증 <span className="num ml-0.5 text-[12.5px] font-medium text-faint">{elsewhere.toLocaleString("ko-KR")}</span>
              </Link>
            )}
          </nav>

          <div className="mt-4 grid gap-6 lg:grid-cols-[minmax(0,1fr)_300px] lg:items-start">
            <div className="min-w-0">
              {/* 검색 조건 영역(2026-11-15): 무엇으로 찾았는지 · 연관어 켜기/끄기 · 지역으로 좁히기 · 갈래별 상세 검색을 한 칸에.
                  채용 목록(components/JobList)과 같은 틀이다.
                  2026-12-24 휴대폰에서 첫 결과가 두 화면 아래(1,520px)에 있었다. 결과 앞에는 알아들은 조건과 지역만 두고,
                  갈래별 조건·연관 검색어는 결과 뒤로 보냈다. 전체 건수는 바로 위 "통합" 탭에 있다. */}
              <section aria-labelledby="search-cond" className="card p-3.5 sm:p-5">
                <h2 id="search-cond" className="sr-only">검색 조건</h2>
                <div className="flex flex-wrap items-center gap-1.5 text-[13px]">
                  {conds.map((c) => (
                    <span key={c} className="rounded-pill bg-brandSoft px-2.5 py-1 font-semibold text-brand">{c}</span>
                  ))}
                  {r.term && (
                    <span className="rounded-pill bg-surface2 px-2.5 py-1 font-semibold text-ink2 ring-1 ring-inset ring-line">
                      낱말 ‘{r.term}’{r.exact && " · 연관어 끔"}
                    </span>
                  )}
                  {r.mapHref && !biz && (
                    <Link href={r.mapHref} className="font-semibold text-brand underline underline-offset-4">
                      {r.parsed.sigungu?.split(/\s+/).pop() ?? r.parsed.sido} 지도에서 보기
                    </Link>
                  )}
                </div>
                {r.expanded.length > 0 && (
                  <p className="mt-2.5 text-[13px] leading-relaxed text-muted">
                    {r.expanded.map((e) => (
                      <span key={e.word} className="mr-3 inline-block">
                        ‘{e.word}’의 연관어 <b className="text-ink2">{e.also.slice(0, 5).join("·")}</b>도 함께 찾았습니다.
                      </span>
                    ))}
                    {/* 연관어 끄기: 낱말을 따옴표로 감싼 주소로(lib/keywords). */}
                    <Link href={`${base}?q=${encodeURIComponent(r.exactQ)}`} rel="nofollow"
                          className="inline-block font-semibold text-brand underline underline-offset-4">
                      연관어 빼고 ‘{r.term}’만 찾기
                    </Link>
                  </p>
                )}
                {r.exact && (
                  <p className="mt-2.5 text-[13px] leading-relaxed text-muted">
                    ‘{r.term}’가 들어간 것만 찾았습니다(연관어 끔).{" "}
                    <Link href={`${base}?q=${encodeURIComponent(r.looseQ)}`} rel="nofollow"
                          className="font-semibold text-brand underline underline-offset-4">
                      연관어도 함께 찾기
                    </Link>
                  </p>
                )}
                {/* 지역을 적지 않고 찾았으면 사는 곳으로 좁히는 단추(2026-11-15). */}
                {!r.parsed.sido && grand > 0 && <RegionNarrow q={q} base={base} />}
              </section>

              {r.failed.length > 0 && (
                <p className="mt-4 rounded-card bg-brandSoft px-4 py-3 text-sm text-brand">
                  {r.failed.join("·")} 결과를 불러오지 못했습니다. 잠시 뒤 다시 찾아 주세요.
                </p>
              )}

              {grand === 0 && r.failed.length === 0 && (
                <div className="card mt-6 p-8 text-center">
                  <p className="leading-relaxed text-muted">
                    ‘{q}’에 맞는 결과가 없습니다. 다른 말로 바꾸거나 더 짧게 적어 보세요.
                  </p>
                  {r.related.length > 0 && (
                    <p className="mt-2 text-[13.5px] text-muted">
                      비슷한 말로 다시 찾아보세요 — {r.related.slice(0, 4).map((t, i) => (
                        <span key={t}>{i > 0 && ", "}<Link href={`${base}?q=${encodeURIComponent(t)}`} className="font-semibold text-brand underline underline-offset-4">{t}</Link></span>
                      ))}
                    </p>
                  )}
                  {biz && elsewhere > 0 && (
                    <p className="mt-2 text-[13.5px] text-muted">
                      개인 복지·채용·자격증에는 <Link href={`/search?q=${encodeURIComponent(q)}`} className="font-semibold text-brand underline underline-offset-4">{elsewhere.toLocaleString("ko-KR")}건</Link>이 있습니다.
                    </p>
                  )}
                  <div className="mt-4 flex flex-wrap justify-center gap-1.5">
                    {(biz ? hot : SEARCH_SUGGEST).map((s) => (
                      <Link key={s} href={`${base}?q=${encodeURIComponent(s)}`} className="chip">{s}</Link>
                    ))}
                  </div>
                  {/* 2026-12-26 결과가 없을 때 갈 곳. 지원금 검색의 절반, 기업 검색의 셋 중 하나가 0건으로 끝났다(11~12월).
                      낱말이 안 맞아도 조건을 눌러 고르는 목록에서는 찾을 수 있다. */}
                  <p className="mt-6 text-[12.5px] font-semibold text-muted">목록에서 직접 찾기</p>
                  <div className="mt-2 flex flex-wrap justify-center gap-1.5">
                    {(biz
                      ? [["기업·창업 지원 전체", "/business"], ["공공기관 사업", "/agency"], ["분야별 지원사업", "/topic"]]
                      : [["내 조건으로 지원금 찾기", "/#find"], ["분야별 지원사업", "/topic"], ["공공기관 채용", "/jobs"], ["자격증 종목", "/license"], ["AI 정책 도우미", "/ai-helper"]]
                    ).map(([label, href]) => (
                      <Link key={href} href={href} className="chip">{label}</Link>
                    ))}
                  </div>
                </div>
              )}

              {/* 갈래 순서는 찾는 말에 맞춰(lib/search orderSections). "경비" 면 채용이 먼저. */}
              {biz ? (<>{business}{agency}{guides}</>) : r.order.map((k) => <Fragment key={k}>{({ welfare, business, jobs, guides, licenses, agency })[k]}</Fragment>)}

              <section aria-label="더 찾아보기" className="mt-10 space-y-4 rounded-card border border-line bg-surface px-4 py-4">
                <div>
                  <p className="mb-1.5 text-[12.5px] font-semibold text-muted">갈래별로 조건 더 걸기</p>
                  <div className="flex flex-wrap gap-1.5">
                    {detail.map(([label, href]) => <Link key={label} href={href} className="chip !py-1 !text-[13px]">{label}</Link>)}
                  </div>
                </div>
                {/* 넓은 화면은 오른쪽 기둥에 있다. */}
                {r.related.length > 0 && <div className="lg:hidden"><Related terms={r.related} base={base} /></div>}
              </section>

            </div>

            <aside aria-label="검색 도움" className="hidden min-w-0 space-y-4 lg:block">
              {r.related.length > 0 && (
                <Box title="연관 검색어">
                  <div className="flex flex-wrap gap-1.5">
                    {r.related.map((t) => (
                      <Link key={t} href={`${base}?q=${encodeURIComponent(t)}`}
                            className="rounded-pill bg-surface2 px-3 py-1.5 text-[13px] font-semibold text-ink2 ring-1 ring-inset ring-line hover:text-brand">
                        {t}
                      </Link>
                    ))}
                  </div>
                </Box>
              )}
              <HotRank terms={hot} base={base} sub="자주 찾는 말" />
            </aside>
          </div>
        </>
      ) : (
        <section className="mt-8 grid gap-4 sm:grid-cols-3">
          {(biz
            ? [
                ["업종·업력을 섞어 적어도 됩니다", "“경남 제조업 3년차 수출” 처럼 지역·업종을 섞어 적으면 지역은 조건으로, 나머지는 낱말로 찾습니다."],
                ["비슷한 말도 같이 찾습니다", "‘수출’을 치면 해외진출·해외판로 공고도 나옵니다. 무엇을 같이 찾았는지 결과 위에 적어 둡니다."],
                ["공공기관 사업까지 한 번에", "기업마당·소상공인24 공고와 공공기관이 직접 여는 사업을 같이 보고, 상세 검색으로 업종·업력 조건을 더 겁니다."],
              ]
            : [
                ["한 줄로 적으면 조건으로 알아듣습니다", "“충북 35세 육아” 처럼 지역·나이·상황을 섞어 적어도 됩니다. 지역과 나이는 조건으로, 나머지는 낱말로 찾습니다."],
                ["비슷한 말도 같이 찾습니다", "‘경비’를 치면 경호·보안·방호 공고도 나옵니다. 무엇을 같이 찾았는지 결과 위에 적어 둡니다."],
                ["갈래마다 상세 검색으로 이어집니다", "복지는 지역·나이·가구, 채용은 지역·고용형태, 자격증은 계열처럼 갈래마다 다른 조건을 더 걸 수 있습니다."],
              ]
          ).map(([h, b]) => (
            <div key={h} className="card p-5">
              <b className="block text-[15px] font-bold">{h}</b>
              <p className="mt-1.5 text-[13.5px] leading-relaxed text-muted">{b}</p>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
