import { cache } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import GovText from "@/components/GovText";
import { sameGovText } from "@/lib/govText";
import { deadlineCaveat } from "@/lib/consts";
import JsonLd from "@/components/JsonLd";
import ApplyLink from "@/components/ApplyLink";
import ProgramEntry from "@/components/ProgramEntry";
import ProgramFacts from "@/components/ProgramFacts";
import AdSlot from "@/components/AdSlot";
import Faq from "@/components/Faq";
import MidAd from "@/components/MidAd";
import { StatusBadge, StatusNotice } from "@/components/LiveStatus";
import ProgramCompare from "@/components/ProgramCompare";
import { getProgramCompare } from "@/lib/programCompare";
import { korDate, programChecks, programFaq, programIntro, topicKeyword, programTagline } from "@/lib/faq";
import { manwon, standardFor, tableYear } from "@/lib/medianIncome";
import { ORG_ID, pageGraph } from "@/lib/schema";
import RelatedLinks from "@/components/RelatedLinks";
import ShareButton from "@/components/ShareButton";
import SaveItemButton from "@/components/SaveItemButton";
import MyFit from "@/components/MyFit";
import RecentTracker from "@/components/RecentTracker";
import TopicIcon from "@/components/TopicIcon";
import Glyph, { fileGlyph } from "@/components/Glyph";
import CalendarAdd from "@/components/CalendarAdd";
import TopStripAd from "@/components/TopStripAd";
import MiniMap from "@/components/MiniMap";
import PublicOrgCard, { eunNeun } from "@/components/PublicOrgCard";
import { programEvents } from "@/lib/calEvents";
import { locate } from "@/lib/geo";
import { TOPICS } from "@/lib/topics";
import {
  ageLabel,
  getProgram,
  getProgramFacts,
  getRelated,
  getTopSourceIds,
  isTagCriteria,
  KEEP_INDEXED,
  programIndexable,
  type Detail,
} from "@/lib/db";

// 사흘. 하루마다 새로 그리면 공고 수천 개 × 매일이라 캐시 저장(ISR Writes)이 무료 한도를 넘었다.
// 날짜에 따라 바뀌는 접수 상태는 브라우저가 다시 센다(StatusBadge·StatusNotice).
export const revalidate = 259200;
export const dynamicParams = true;

import { promoContextForProgram } from "@/lib/promo";
import { programRelated } from "@/lib/related";
import { findPublicOrg } from "@/lib/govData";
import { googleOnly } from "@/lib/googleIndex";
import { SITE_URL as SITE, withOg } from "@/lib/seo";

export async function generateStaticParams() {
  // 많이 보는 것만 미리 만든다. 400개를 미리 만들면 배포가 몇 분 길어지고,
  // 그 사이 DB 가 한 번 흔들리면 배포가 통째로 실패한다. 나머지는
  // dynamicParams 로 요청이 들어올 때 만들어진다.
  try {
    return (await getTopSourceIds(40)).map((r) => ({ id: r.id }));
  } catch {
    return [];
  }
}

/** 설명문과 본문이 같은 숫자를 한 번만 읽게. */
const factsOf = cache((id: string) => getProgramFacts(id));

/** 검색 결과에 그대로 노출되는 문장. 지역·대상을 앞쪽에 둔다. */
/** "대구 서구 통합돌봄 사업 — 대구 서구에서 지원하는 저소득·장애인 서비스 사업" */
function seoTitle(p: Detail) {
  return `${p.title} — ${programTagline(p)}`;
}

export async function generateMetadata({
  params,
}: {
  params: { id: string };
}): Promise<Metadata> {
  const p = await getProgram(decodeURIComponent(params.id));
  if (!p) return withOg({ title: "찾을 수 없는 사업" });

  const where = p.sigungu || p.sido || "전국";
  const body = (p.summary || p.target_text || "").replace(/\s+/g, " ").trim();
  // 2026-11-09 설명문 앞쪽에 이 사이트만 센 숫자(같은 지역 접수 중 사업 수, 같은 이름 사업을 하는 시·도 수)를 둔다.
  // 예전에는 복지로 요약문 90자 + "…을 한눈에 정리했습니다." 였다 — 원문과 같은 문장에 모든 쪽이 같은 꼬리라,
  // 검색 결과 설명문부터 원문의 복사본으로 보였다(서치 콘솔 표본: 지원사업 20쪽 중 14쪽 "크롤링됨 - 색인 안 됨").
  const f = await factsOf(p.source_id);
  const facts = [
    f && f.same_area_n > 0 ? `${where}에서 지금 접수 중인 다른 사업 ${f.same_area_n.toLocaleString("ko-KR")}건` : null,
    f && f.sidos_with_title > 1 ? `같은 이름 사업을 하는 시·도 ${f.sidos_with_title}곳` : null,
  ].filter(Boolean).join(", ");
  // 설명문에도 사업 이름이 들어가야 한다. 요약문은 대개 이름 없이 시작한다.
  const desc = `${p.title}. ${programTagline(p)}. ` + (facts ? `${facts}. ` : "") + (
    body ? `${body.slice(0, 70)}${body.length > 70 ? "…" : ""}` : ""
  );

  return withOg({
    title: seoTitle(p),
    description: desc,
    alternates: { canonical: `${SITE}/p/${encodeURIComponent(p.source_id)}` },
    // 마감된 사업은 색인하지 않는다(lib/db programIndexable, 2026-10-17).
    // 쪽은 그대로 열리고 링크도 따라간다. 이미 읽은 사업 한 건으로만 정하니 DB 오류로 색인이 꺼지지 않는다.
    ...(programIndexable(p) ? {} : { robots: { index: false, follow: true } }),
    ...googleOnly(KEEP_INDEXED.has(p.source_id)),
    openGraph: { title: seoTitle(p), description: desc, type: "article" },
  });
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[5.5rem_1fr] gap-4 border-b border-line py-3.5">
      <dt className="text-sm text-muted">{label}</dt>
      <dd className="text-sm leading-relaxed">{children}</dd>
    </div>
  );
}

function Section({ id, title, body }: { id?: string; title: string; body: string | null }) {
  if (!body) return null;
  return (
    <>
      <h2 id={id} className="mt-9 scroll-mt-28 border-b-2 border-line2 pb-2 text-sm font-bold">{title}</h2>
      <GovText body={body} />
    </>
  );
}

export default async function ProgramPage({ params }: { params: { id: string } }) {
  const p = await getProgram(decodeURIComponent(params.id));
  if (!p) return notFound();
  // 올해 고시 표가 있을 때만 금액을 적는다. 없으면 퍼센트만 적고 만다 —
  // 낡은 금액을 보여 주는 것이 제일 나쁘다.
  const incomeYear = tableYear();

  const [related, porg, facts, compare] = await Promise.all([
    getRelated(p), findPublicOrg(p.org_name), factsOf(p.source_id), getProgramCompare(p).catch(() => null),
  ]);
  const where = p.sigungu || p.sido || "전국";
  const age = ageLabel(p);

  // 원문이 여러 칸에 같은 글을 넣어 온 사업은 한 번만 보인다(아래 본문과 바로 가기 줄이 같은 판단을 쓴다).
  const showCriteria = !!p.criteria_text && !sameGovText(p.criteria_text, p.target_text) && !isTagCriteria(p);
  const showBenefit = !!p.benefit_text && !sameGovText(p.benefit_text, p.target_text) && !sameGovText(p.benefit_text, p.criteria_text);
  const showHow = !!p.apply_method && !sameGovText(p.apply_method, p.target_text) && !sameGovText(p.apply_method, p.benefit_text);
  const fileN = (p.attach ?? []).filter((a) => a.kind === "file").length;
  // 바로 가기(2026-12-26). 휴대폰에서 신청 방법과 원문 단추는 화면 다섯 장 아래에 있다. 찾는 칸으로 바로 내려가게 하고,
  // 맞지 않는 사업이면 같은 지역의 다른 사업으로 건너가게 한다. 바깥으로 나가는 단추는 여전히 본문 끝 한 곳이다.
  const jumps = [
    { href: "#cond", label: "신청 조건" },
    showBenefit ? { href: "#benefit", label: "지원내용" } : null,
    showHow ? { href: "#how", label: "신청방법" } : p.detail_url ? { href: "#apply", label: "신청하기" } : null,
    fileN > 0 ? { href: "#files", label: `첨부 ${fileN}개` } : null,
    related.length > 0 ? { href: "#more", label: `${where}의 다른 사업` } : null,
  ].filter(Boolean) as { href: string; label: string }[];
  const mainTopic = TOPICS.find((t) => p.topics?.includes(t.key));
  // 마감한 공고에서 대신 볼 곳. 지역이 없는 전국 사업은 전체 목록으로.
  const closedAlt = [
    p.sido ? { href: `/area/${encodeURIComponent(p.sido)}`, label: `${p.sido} 지원사업 보기` } : { href: "/policies", label: "전체 지원사업 보기" },
    ...(mainTopic ? [{ href: `/topic/${mainTopic.slug}`, label: `${mainTopic.name} 분야 사업` }] : []),
  ];

  const path = `/p/${encodeURIComponent(p.source_id)}`;
  const jsonLd = pageGraph({
    path,
    name: p.title,
    description: p.summary,
    dateModified: p.updated_at ?? null,
    // 화면 위 길잡이와 같은 순서로. "지원 / 경기도" 가 그려져 있다.
    crumbs: [
      { name: "지원금 찾기", path: "/" },
      ...(p.sido ? [{ name: p.sido, path: `/area/${encodeURIComponent(p.sido)}` }] : []),
      { name: p.title },
    ],
    about: {
      "@type": "GovernmentService",
      "@id": `${SITE}${path}#service`,
      name: p.title,
      ...(p.summary ? { description: p.summary } : {}),
      serviceType: p.kind === "welfare" ? "복지서비스" : "기업지원사업",
      ...(p.org_name
        ? { provider: { "@type": "GovernmentOrganization", name: p.org_name } }
        : { provider: { "@id": ORG_ID } }),
      areaServed: p.sido
        ? { "@type": "AdministrativeArea", name: where }
        : { "@type": "Country", name: "대한민국" },
      url: `${SITE}${path}`,
      // 접수 창구가 온라인이면 그것까지 알려 준다.
      ...(p.detail_url
        ? {
            availableChannel: {
              "@type": "ServiceChannel",
              serviceUrl: p.detail_url,
              name: "공고 원문",
            },
          }
        : {}),
    },
  });

  return (
    <article>
      <JsonLd data={jsonLd} />

      <nav className="mb-6 text-xs text-muted">
        <Link href="/" className="inline-block py-1 hover:text-ink">지원</Link>
        {p.sido && (
          <>
            {" / "}
            <Link href={`/area/${encodeURIComponent(p.sido)}`} className="inline-block py-1 hover:text-ink">
              {p.sido}
            </Link>
          </>
        )}
      </nav>

      {(() => {
        const topic = TOPICS.find((t) => p.topics?.includes(t.key));
        return (
          <p className="flex flex-wrap items-center gap-2 text-sm font-bold">
            {topic && (
              <Link href={`/topic/${topic.slug}`} title={`${topic.long} 사업 모아 보기`}
                    className="inline-flex items-center gap-1.5 rounded-pill py-0.5 pl-0.5 pr-2.5 text-[13px] transition-opacity hover:opacity-80"
                    style={{ background: topic.soft, color: topic.color }}>
                <TopicIcon slug={topic.slug} color={topic.color} soft="transparent" size={24} />
                {topic.name}
              </Link>
            )}
            <span>{where}</span>
          </p>
        );
      })()}
      <h1 className="mt-1.5 text-[1.75rem] font-extrabold leading-tight">
        {p.title}
        <span className="mt-1.5 block text-[1.05rem] font-semibold leading-snug text-ink2">{programTagline(p)}</span>
      </h1>

      {/* 필드로 만든 요약. 표보다 먼저 "나한테 해당되나, 언제까지"를 말한다.
          한 덩어리로 이어 붙이면 열 줄짜리 벽이 되어 아무도 안 읽는다.
          문장 단위로 끊어 문단으로 놓는다. */}
      <div className="mt-4 space-y-2.5 text-[15.5px] leading-[1.8] text-ink2">
        {programIntro(p).map((t) => (
          <p key={t.slice(0, 24)} className="break-keep">{t}</p>
        ))}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <StatusBadge apply_start={p.apply_start} apply_end={p.apply_end} is_always_on={p.is_always_on} />
        <SaveItemButton kind="p" id={p.source_id} title={p.title} sub={where} endDate={p.is_always_on ? null : p.apply_end} />
        <ShareButton title={p.title} text={`${where} · ${p.title}`} />
        <RecentTracker kind="p" id={p.source_id} title={p.title} sub={where} />
      </div>

      <nav aria-label="이 화면에서 바로 가기" className="mt-3 flex flex-wrap gap-2">
        {jumps.map((j) => <a key={j.href} href={j.href} className="chip">{j.label}</a>)}
      </nav>

      <TopStripAd className="mt-5" />

      {/* 접수 상태는 보는 날 기준으로 다시 센다(components/LiveStatus). 쪽은 사흘에 한 번만 새로 그린다. */}
      <StatusNotice apply_start={p.apply_start} apply_end={p.apply_end} is_always_on={p.is_always_on}
                    startLabel={p.apply_start ? korDate(p.apply_start) : ""} alt={closedAlt}
                    quiet={deadlineCaveat(p, [p.target_text, p.criteria_text, p.benefit_text, p.apply_method].join(" "))?.kind === "period"} />
      {/* 2026-11-26 마감일을 그대로 믿기 어려운 공고(사업 기간일 수 있음·선착순·예산 소진)는 여기서 분명히 알린다. */}
      {(() => {
        const c = deadlineCaveat(p, [p.target_text, p.criteria_text, p.benefit_text, p.apply_method].join(" "));
        return c ? (
          <p className="mt-3 rounded-card border border-accent/30 bg-accentSoft px-4 py-3 text-[14px] leading-relaxed text-ink2">
            <b className="mr-1.5 rounded-pill bg-accent px-2 py-0.5 text-[12.5px] font-extrabold text-white">{c.label}</b>
            {c.note}
          </p>
        ) : null;
      })()}

      {programChecks(p).length > 0 && (
        <section className="mt-9 rounded-card border border-line bg-surface2 p-5">
          <h2 className="text-sm font-bold">{p.title}, 이런 분이 해당됩니다</h2>
          <ul className="mt-3 grid gap-2 sm:grid-cols-2">
            {programChecks(p).map((c) => (
              <li key={c} className="flex items-start gap-2 text-[14.5px] leading-snug">
                <svg viewBox="0 0 24 24" className="mt-0.5 h-4 w-4 shrink-0 text-brand" fill="none" stroke="currentColor"
                     strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M5 12l5 5 9-10" /></svg>
                {c}
              </li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-muted">전부 해당되면 신청 자격이 있을 가능성이 높습니다. 최종 판단은 원문 기준입니다.</p>
          {/* 지난번에 넣은 내 조건으로 바로 대본다. 조건을 넣은 적이 없으면 안 보인다. */}
          <MyFit sido={p.sido} sigungu={p.sigungu} ageMin={p.age_min} ageMax={p.age_max} household={p.household} />
        </section>
      )}

      <ProgramFacts p={p} f={facts} />
      <ProgramCompare p={p} data={compare} />

      <h2 id="cond" className="mt-11 scroll-mt-28 border-b-2 border-line2 pb-2 text-sm font-bold">
        {p.title} 신청 조건 한눈에
      </h2>
      <dl className="mt-1">
        <Row label="지역">{where}</Row>
        {age && <Row label="나이">{age}</Row>}
        {p.income_pct && (
          <Row label="소득">
            기준 중위소득 {p.income_pct}% 이하
            {/* 퍼센트만 적혀 있으면 내가 되는지 알 수 없다. 금액으로 같이 적는다. */}
            {incomeYear !== null && (
              <>
                <span className="mt-1 block text-[13px] text-muted">
                  {[1, 2, 4].map((n) => {
                    const m = standardFor(n, p.income_pct!, incomeYear);
                    return m === null ? null : (
                      <span key={n} className="mr-2.5 inline-block whitespace-nowrap">
                        {n}인 <b className="num font-semibold text-ink2">월 {manwon(m)}</b>
                      </span>
                    );
                  })}
                </span>
                <Link href="/blog/income"
                      className="mt-1 inline-block text-[13px] text-brand hover:underline">
                  우리 집 기준 계산해 보기 →
                </Link>
              </>
            )}
          </Row>
        )}
        {!!p.employment?.length && <Row label="취업상태">{p.employment.join(", ")}</Row>}
        {!!p.household?.length && <Row label="해당 가구">{p.household.join(", ")}</Row>}
        {!!p.biz_target?.length && <Row label="사업체">{p.biz_target.join(", ")}</Row>}
        {!!p.biz_field?.length && <Row label="지원분야">{p.biz_field.join(", ")}</Row>}
        {p.support_type && p.support_type !== "기타" && (
          <Row label="지원형태">{p.support_type}</Row>
        )}
        <Row label="접수기간">
          {p.is_always_on || !p.apply_end
            ? "상시 접수"
            : `${p.apply_start ? korDate(p.apply_start) + " ~ " : "~ "}${korDate(p.apply_end)}`}
        </Row>
        {p.org_name && <Row label="담당">{p.dept_name || p.org_name}</Row>}
        {p.contact && <Row label="문의">{p.contact}</Row>}
      </dl>

      {/* 마감을 캘린더에, 자리는 지도에. 찾아가야 하는 사업이 많다. */}
      {(() => {
        const events = programEvents(p);
        const place = locate(p.sido, p.sigungu);
        if (!events.length && !place) return null;
        return (
          <section className="mt-5 grid gap-3">
            {events.length > 0 && (
              <div className="card flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-4">
                <span className="min-w-0 flex-1 text-[14px] leading-snug">
                  <b>마감 {korDate(p.apply_end!)}</b>
                  <span className="text-muted"> — 잊지 않게 내 캘린더에 담아 두세요.</span>
                </span>
                <CalendarAdd events={events} file={p.title} />
              </div>
            )}
            {place && (
              <MiniMap lat={place.lat} lng={place.lng} label={place.label} approx={place.approx}
                       query={place.sigungu ? `${place.sigungu}청` : (p.dept_name || p.org_name || place.sido)} kind="programs" />
            )}
          </section>
        );
      })()}

      <MidAd name="detail_mid" context={promoContextForProgram(p)} seed={p.source_id} />

      <Section title="지원대상" body={p.target_text} />
      {/* 기업마당의 선정기준 칸은 쉼표로 이은 꼬리표뿐이라 읽을 거리가 아니다(2026-10-17). 그때는 그리지 않는다. */}
      {/* 2026-11-26 원문이 세 칸에 같은 글을 넣어 온 사업은 한 번만 보인다(띄어쓰기만 다른 것도 같은 글로 본다).
          같은 문단이 세 번 서 있으면 읽는 사람에게도 검색엔진에도 채워 넣은 글로 보인다. */}
      {showCriteria && <Section title="선정기준" body={p.criteria_text} />}
      {showBenefit && <Section id="benefit" title="지원내용" body={p.benefit_text} />}
      {showHow && <Section id="how" title="신청방법" body={p.apply_method} />}

      {(() => {
        const files = (p.attach ?? []).filter((a) => a.kind === "file");
        const sites = (p.attach ?? []).filter((a) => a.kind === "site");
        if (!files.length && !sites.length) return null;
        return (
          <section className="card mt-8 scroll-mt-28 p-5" id="files">
            {files.length > 0 && (
              <>
                <h2 className="text-[15px] font-extrabold">
                  첨부파일·서식 <span className="num ml-1 text-[13px] font-semibold text-muted">{files.length}개</span>
                </h2>
                <ol className="mt-3 divide-y divide-line">
                  {files.map((f, i) => (
                    <li key={f.url} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-2.5">
                      <span className={`inline-flex h-7 items-center gap-1 rounded-[8px] px-1.5 text-[11px] font-extrabold uppercase ${
                  f.ext === "pdf" ? "bg-alertSoft text-alert" : f.ext === "hwp" || f.ext === "hwpx" ? "bg-brandSoft text-brand" : "bg-surface2 text-muted"}`}>
                  <Glyph name={fileGlyph(f.ext)} className="h-4 w-4" strokeWidth={2.2} />{f.ext || "파일"}
                </span>
                      <span className="min-w-0 flex-1 break-all text-[14px] leading-snug text-ink">
                        <span className="num mr-1 text-muted">{i + 1}.</span>{f.name}
                      </span>
                      <a href={f.url} target="_blank" rel="noopener noreferrer nofollow" className="btn btn-primary shrink-0 px-3 py-1.5 text-[13px]">내려받기</a>
                    </li>
                  ))}
                </ol>
              </>
            )}
            {sites.length > 0 && (
              <p className={`text-[13.5px] leading-relaxed text-ink2 ${files.length ? "mt-3" : ""}`}>
                <b className="font-bold">관련 누리집.</b>{" "}
                {sites.map((a, i) => (
                  <span key={a.url}>
                    {i > 0 && " · "}
                    <a href={a.url} target="_blank" rel="noopener noreferrer nofollow" className="underline underline-offset-4 hover:text-brand">{a.name}</a>
                  </span>
                ))}
              </p>
            )}
            <p className="mt-3 text-xs leading-relaxed text-faint">
              파일은 {p.source.startsWith("bokjiro") ? "복지로" : "기업마당"}에 기관이 올린 원본으로 바로 이어집니다. HWP 는 한글 또는 한컴 뷰어로 엽니다.
            </p>
          </section>
        );
      })()}

      {/* "신청 전에 확인할 것" 목록은 사업과 상관없이 모든 쪽에 같은 네 줄이라 뺐다(2026-11-17). */}

      {p.detail_url && (
        <div id="apply" className="scroll-mt-28">
          <ApplyLink
            href={p.detail_url}
            source={p.source}
            title={p.title}
            region={where}
          />
        </div>
      )}

      {/* 2026-12-26 "자동으로 추려낸 것이라"는 만드는 쪽 사정이다. 방문자에게 필요한 말(여기 없는 요건·확인할 곳·출처)만 남긴다. */}
      <p className="mt-4 text-xs leading-relaxed text-muted">
        재산 기준이나 중복 수급 제한처럼 여기 없는 요건이 있을 수 있습니다.
        신청 전에 원문이나 관할 주민센터에서 확인하세요.{" "}
        출처:{" "}
        {p.source.startsWith("bokjiro")
          ? "복지로(한국사회보장정보원)"
          : p.source === "sbiz24"
            ? "소상공인24(소상공인시장진흥공단)"
            : "기업마당(중소벤처기업부)"}
      </p>

      {porg && <PublicOrgCard org={porg} heading={`이 사업을 하는 ${porg.name.replace(/^\((사|재|주|특|학)\)\s*/, "")}${eunNeun(porg.name)} 어떤 곳인가`} />}

      <Faq items={programFaq(p)} schema={false} />

      {related.length > 0 && (
        <section id="more" className="mt-16 scroll-mt-28">
          <h2 className="border-b-2 border-line2 pb-2 text-sm font-bold">
            {where}의 다른 지원사업
          </h2>
          <div className="mt-3 grid gap-3">
            {related.map((r) => (
              <ProgramEntry key={r.id} p={r} />
            ))}
          </div>
          {p.sido && (
            <Link
              href={`/area/${encodeURIComponent(p.sido)}`}
              className="mt-6 inline-block border-b-2 border-line pb-0.5 text-sm font-bold hover:border-ink"
            >
              {p.sido} 전체 보기
            </Link>
          )}
        </section>
      )}
      <AdSlot name="detail_bottom" tall />

      <RelatedLinks items={programRelated(p.sido)} />
      {/* 바깥 자료 홍보(PromoBanner)는 이 사업과 관계없는 묶음이라 상세 쪽에서 뺐다(2026-11-16). */}
    </article>
  );
}
