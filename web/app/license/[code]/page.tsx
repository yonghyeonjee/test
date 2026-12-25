import type { Metadata } from "next";
import { IllusLicense } from "@/components/Illus";
import Link from "next/link";
import { notFound } from "next/navigation";

import AdSlot from "@/components/AdSlot";
import JsonLd from "@/components/JsonLd";
import MidAd from "@/components/MidAd";
import PageBanner from "@/components/PageBanner";
import RelatedLinks from "@/components/RelatedLinks";
import ExamInsight from "@/components/ExamInsight";
import LicenseRank from "@/components/LicenseRank";
import LicenseStudy from "@/components/LicenseStudy";
import { getLicenseRank } from "@/lib/licenseRank";
import ExamRoundsFor from "@/components/ExamRoundsFor";
import LicenseJobs from "@/components/LicenseJobs";
import { getLicenseJobs } from "@/lib/licenseJobs";
import { licenseIntro, seriesEligibility } from "@/lib/licenseText";
import { difficulty, getExamSite, peopleText, upcomingEvents, type ExamEvent } from "@/lib/examInsight";
import { getExamRounds, gradeOfSeries, upcomingForSeries } from "@/lib/qnetExam";
import { getLicenses, licenseApplicants, licenseIndexable, type License } from "@/lib/qnet";
import { GOOGLE_LICENSE_MIN, googleOnly } from "@/lib/googleIndex";
import { licenseRelated } from "@/lib/related";
import { pageGraph } from "@/lib/schema";
import { SITE_URL, withOg } from "@/lib/seo";

/** 하루에 한 번. 큐넷 일정·통계가 주마다 들어오니 일주일 캐시는 길다. 빌드 때 API 가 죽어 있으면 요청 때 만든다. */
export const revalidate = 86400;
export const dynamicParams = true;

/**
 * 빌드 때는 하나도 만들지 않는다.
 *
 * 종목이 600개가 넘어 전부 미리 만들면 배포가 몇 분씩 길어지고, 그동안
 * 공공 API 가 한 번이라도 흔들리면 배포 전체가 실패한다. 첫 요청 때 만들어
 * 캐시하면 사용자 한 명만 조금 기다리고 그다음부터는 똑같이 빠르다.
 */
export function generateStaticParams(): { code: string }[] {
  return [];
}

async function find(code: string): Promise<{ l: License; same: License[]; all: License[] } | null> {
  const b = await getLicenses();
  const l = b.all.find((x) => x.code === code);
  if (!l) return null;
  const same = b.all.filter((x) => x.field === l.field && x.code !== code).slice(0, 12);
  return { l, same, all: b.all };
}

const licenseDesc = (l: License) =>
  `${l.name}(${l.series}, ${l.field})의 응시 자격과 시험 준비 방법, 학원비·응시료를 지원하는 정부 제도, 이 자격으로 지원할 수 있는 채용을 정리했습니다.`;

/** 화면 머리(eyebrow)에 적는 자격 구분 그대로. */
const kindLabel = (l: License) => (l.kind === "T" ? "국가기술자격" : l.kindName || "국가자격");

export async function generateMetadata({ params }: { params: { code: string } }): Promise<Metadata> {
  const r = await find(params.code);
  if (!r) return withOg({ title: "찾을 수 없는 종목" });
  const { l, all } = r;
  // 찾는 사람이 적은 종목은 색인하지 않는다(lib/qnet licenseIndexable, 2026-10-17). 응시자 통계를 못 읽으면
  // 색인을 끄지 않는다 — 잠깐의 DB 오류가 하루 캐시에 noindex 로 남으면 멀쩡한 종목이 색인에서 빠진다.
  // 제목·설명문에 이 종목만의 숫자(다음 시험일, 3년 합격률, 한 해 접수자)를 넣는다 — 같은 종목을 소개하는 다른 사이트와
  // 검색 결과에서부터 다르게(2026-10-30). getExamSite 는 쪽 본문도 읽지만 Next 가 같은 요청 안에서 fetch 를 겹치지는
  // 않으니 표 두 개를 한 번 더 읽는다(종목 쪽은 하루 캐시라 부담이 작다).
  const [applicants, site, jobs] = await Promise.all([
    licenseApplicants(l.code).catch(() => null),
    getExamSite(l.code).catch(() => ({ sched: [], stats: [] })),
    getLicenseJobs(l.name),
  ]);
  const next = upcomingEvents(site.sched)[0] ?? null;
  const diff = difficulty(site.stats);
  // 2026-11-10 시험 기간이 여러 날인 실기는 시작일이 지나도 끝날 때까지 upcomingEvents 에 남는다. 그때 시작일을
  // "다음 시험" 으로 쓰면 11월에 "다음 시험 10.24" 처럼 지난 날짜가 제목에 나간다. 진행 중이면 끝나는 날로 쓴다.
  const dot = (v: string) => v.slice(0, 10).replaceAll("-", ".");
  const today = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
  const nextText = !next ? null
    : next.examStart.slice(0, 10) < today && next.examEnd
      ? `${next.stageName} 시험 기간 ~${dot(next.examEnd).slice(5)}`
      : `다음 시험 ${next.stageName} ${dot(next.examStart)}`;
  const rate = diff ? diff.rate[diff.by] : null;
  const bits = [
    nextText,
    rate !== null && diff ? `${diff.by} 합격률 ${rate}%` : null,
    diff?.applicantsPerYear ? `한 해 ${diff.applicantsPerYear.toLocaleString("ko-KR")}명 접수` : null,
  ].filter(Boolean) as string[];
  const title = bits.length
    ? `${l.name} 자격증 — ${bits.slice(0, 2).join(" · ")} · 응시 자격·지원 제도`
    : `${l.name} 자격증 — 응시 자격, 시험 일정, 취득 지원 제도`;
  // 이 종목을 응시 자격·우대 사항에 적은 공공기관 채용 공고 수(본문 "…를 찾는 공공기관 채용" 상자와 같은 값, 3건 이상일 때만).
  const jobsText = jobs && jobs.total >= 3
    ? ` 공공기관 채용 공고 ${jobs.total.toLocaleString("ko-KR")}건이 이 자격을 요구·우대${jobs.openN > 0 ? `(지금 접수 중 ${jobs.openN.toLocaleString("ko-KR")}건)` : ""}.`
    : "";
  const description = bits.length
    ? `${l.name}(${l.series}, ${l.field}): ${bits.join(", ")}${diff ? `, 난이도 ${diff.level}` : ""}.${jobsText} 응시 자격과 학원비·응시료를 지원하는 정부 제도도 함께 봅니다.`
    : `${licenseDesc(l)}${jobsText}`;
  const thin = applicants !== null && !licenseIndexable(l, all, applicants);
  return withOg({
    title, description,
    keywords: [`${l.name}`, `${l.name} 자격증`, `${l.name} 응시자격`, `${l.name} 시험일정`, `${l.series} 자격증`],
    alternates: { canonical: `${SITE_URL}/license/${encodeURIComponent(l.code)}` },
    ...(thin ? { robots: { index: false, follow: true } } : {}),
    // 응시자 통계를 못 읽었으면 끄지 않는다.
    ...googleOnly(applicants === null || (applicants.get(l.code) ?? 0) >= GOOGLE_LICENSE_MIN),
  });
}

export default async function LicensePage({ params }: { params: { code: string } }) {
  const r = await find(params.code);
  if (!r) notFound();
  const { l, same } = r;
  // 일정은 못 읽어도 화면은 살린다. 자격증 설명이 주된 내용이다.
  const [rounds, site, jobs, rank] = await Promise.all([
    getExamRounds().then((rs) => upcomingForSeries(rs, l.series)).catch(() => []),
    getExamSite(l.code),
    getLicenseJobs(l.name),
    // 같은 등급 종목 사이의 자리(접수자 순위·합격률). 못 읽으면 칸만 빠진다.
    getLicenses().then((b) => getLicenseRank(l, b.all)).catch(() => null),
  ]);
  // 국가전문자격은 등급별 통합 회차가 없다. 큐넷 종목 안내에서 읽어 둔 올해 일정이 있으면 그것이 "시험 일정" 이다.
  const siteOnly = !gradeOfSeries(l.series) && site.sched.length > 0;
  const path = `/license/${encodeURIComponent(l.code)}`;

  // ── 첫 화면 요약(2026-12-26) ──
  // 검색에서 이 쪽으로 들어온 방문 열 가운데 아홉이 한 쪽만 보고 나갔다(11~12월 1,068건). 휴대폰에서는 찾던 답
  // (다음 접수·시험일·합격률)이 머리 띠와 소개 글 아래, 첫 화면 밖에 있었다. 이미 읽어 둔 값으로 답부터 보여 주고,
  // 아래 칸과 이웃 쪽(전체 일정·같은 분야 종목·채용)으로 건너가는 고리를 단다.
  const dot = (v: string) => v.slice(0, 10).replaceAll("-", ".");
  const today = new Date(Date.now() + 9 * 3600e3).toISOString().slice(0, 10);
  const nextExam = upcomingEvents(site.sched)[0] ?? null;
  const diff = difficulty(site.stats);
  const reg = siteOnly ? null : rounds[0] ?? null;
  const evName = (e: ExamEvent) => `${e.label}${/필기|실기|면접|차$/.test(e.label) ? "" : ` ${e.stageName}`}`;
  const glance: { k: string; v: string; s?: string; href: string }[] = [];
  if (reg) {
    glance.push({
      k: reg.state === "open" ? "지금 접수 중" : "다음 접수",
      v: reg.state === "open" ? `${dot(reg.stage.to)}까지` : `${dot(reg.stage.from)}부터`,
      s: `${reg.round.round} ${reg.stage.label}`, href: "#schedule",
    });
  } else if (nextExam?.regStart && (nextExam.regEnd ?? nextExam.regStart).slice(0, 10) >= today) {
    const open = nextExam.regStart.slice(0, 10) <= today;
    glance.push({
      k: open ? "지금 접수 중" : "다음 접수",
      v: open ? `${dot(nextExam.regEnd ?? nextExam.regStart)}까지` : `${dot(nextExam.regStart)}부터`,
      s: evName(nextExam), href: "#exam",
    });
  }
  if (nextExam) {
    // 시험 기간이 여러 날인 실기는 시작일이 지나도 끝날 때까지 남는다. 그때는 끝나는 날을 적는다(제목과 같은 규칙).
    const running = nextExam.examStart.slice(0, 10) < today && !!nextExam.examEnd;
    glance.push({
      k: running ? "시험 기간" : "다음 시험",
      v: running ? `${dot(nextExam.examEnd!)}까지` : dot(nextExam.examStart),
      s: evName(nextExam), href: "#exam",
    });
  }
  if (diff) {
    const rates = [
      diff.rate.필기 !== null ? `필기 ${diff.rate.필기}%` : null,
      diff.rate.실기 !== null ? `실기 ${diff.rate.실기}%` : null,
    ].filter(Boolean).join(" · ");
    if (rates) glance.push({ k: "합격률", v: rates, s: `최근 ${diff.years.length}년 · ${diff.level}`, href: "#exam" });
    if (diff.applicantsPerYear) glance.push({ k: "한 해 접수", v: peopleText(diff.applicantsPerYear), href: "#exam" });
  }
  const jumps = [
    !siteOnly && rounds.length > 0 ? { href: "#schedule", label: "시험 일정" }
      : site.sched.length > 0 ? { href: "#exam", label: "시험 일정" } : null,
    diff ? { href: "#exam", label: "난이도" } : null,
    { href: "#eligibility", label: "응시 자격" },
    jobs && jobs.total >= 3 ? { href: "#jobs", label: `채용 ${jobs.total.toLocaleString("ko-KR")}건` } : null,
    same.length > 0 ? { href: "#same", label: "같은 분야 종목" } : null,
  ].filter(Boolean) as { href: string; label: string }[];

  return (
    <div className="pb-4">
      <JsonLd
        data={pageGraph({
          path,
          name: `${l.name} 자격증`,
          description: licenseDesc(l),
          // 위 길잡이 그대로(자격증 / 등급). 마지막 칸은 이 종목.
          crumbs: [
            { name: "자격증", path: "/license" },
            { name: l.series, path: `/license?series=${encodeURIComponent(l.series)}` },
            { name: l.name },
          ],
          // 시행 기관 이름은 화면에 적지 않으므로 recognizedBy 는 두지 않는다.
          about: {
            "@type": "EducationalOccupationalCredential",
            "@id": `${SITE_URL}${path}#credential`,
            name: l.name,
            credentialCategory: kindLabel(l),
            description: licenseIntro(l),
            // 등급(기능사·기사 …)이 있는 자격만. 국가전문자격의 series 는 등급이 아니다.
            ...(gradeOfSeries(l.series) ? { educationalLevel: l.series } : {}),
            url: `${SITE_URL}${path}`,
          },
        })}
      />
      <nav className="mb-3 mt-2 text-xs text-muted">
        <Link href="/license" className="hover:text-brand">자격증</Link>
        {" / "}<Link href={`/license?series=${encodeURIComponent(l.series)}`} className="hover:text-brand">{l.series}</Link>
      </nav>
      <PageBanner tone="orange"
        eyebrow={`${kindLabel(l)} · ${l.series}`}
        title={`${l.name} 자격증`}
        sub={`${l.field}${l.subField ? ` › ${l.subField}` : ""} 분야`}
        art={<IllusLicense />}
      />

      {glance.length > 0 && (
        <ul className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-4">
          {glance.slice(0, 4).map((g) => (
            <li key={g.k}>
              <a href={g.href} className="card card-link block h-full px-3.5 py-3">
                <span className="block text-[12px] font-bold text-muted">{g.k}</span>
                <span className="num mt-0.5 block text-[15px] font-extrabold leading-snug text-ink">{g.v}</span>
                {g.s && <span className="mt-0.5 block truncate text-[12px] text-muted">{g.s}</span>}
              </a>
            </li>
          ))}
        </ul>
      )}
      <nav aria-label="이 화면에서 바로 가기" className="mt-3 flex flex-wrap gap-2">
        {jumps.map((j) => <a key={j.label} href={j.href} className="chip">{j.label}</a>)}
        <Link href="/license/schedule" className="chip">전체 시험 일정</Link>
      </nav>

      <p className="mt-6 text-[15.5px] leading-[1.85] text-ink2">{licenseIntro(l)}</p>

      {/* 종목 API 에는 날짜가 없고 일정 API 에는 종목이 없다. 등급으로 이어
          "내가 볼 자격증의 다음 접수일" 을 여기서 보여 준다. */}
      <div id="schedule" className="scroll-mt-28">
        {!siteOnly && <ExamRoundsFor series={l.series} name={l.name} list={rounds} />}
      </div>
      <div id="exam" className="scroll-mt-28">
        <ExamInsight name={l.name} code={l.code} site={site} title={siteOnly ? "시험 일정과 난이도" : undefined} />
      </div>
      <LicenseRank name={l.name} data={rank} />
      <LicenseStudy name={l.name} />
      <div id="jobs" className="scroll-mt-28">
        <LicenseJobs name={l.name} data={jobs} />
      </div>

      <section id="eligibility" className="mt-10 scroll-mt-28 rounded-card border border-line bg-surface2 p-5">
        <h2 className="text-sm font-bold">응시 자격 (일반 기준)</h2>
        <ul className="mt-3 grid gap-2 sm:grid-cols-2">
          {seriesEligibility(l.series).map((e) => (
            <li key={e} className="flex items-start gap-2 text-[14.5px] leading-snug">
              <svg viewBox="0 0 24 24" className="mt-0.5 h-4 w-4 shrink-0 text-brand" fill="none" stroke="currentColor"
                   strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M5 12l5 5 9-10" /></svg>
              {e}
            </li>
          ))}
        </ul>
        <p className="mt-3 text-xs text-muted">국가기술자격법 시행령의 등급별 일반 기준입니다. 종목별 예외와 인정 학과·경력 범위는 큐넷 종목 안내에서 최종 확인하세요.</p>
      </section>

      <MidAd name="detail_mid" context="job" seed={l.code} className="mt-10" />

      {/* "준비 순서" 세 칸과 "비용을 줄여 주는 제도" 카드, 자동 문답은 종목과 상관없이 600여 쪽에 글자 그대로 같아서
          뺐다(2026-11-17). 제도 안내는 고리 한 줄로만 남긴다. */}
      <p className="mt-10 text-[13.5px] leading-relaxed text-muted">
        학원비·응시료를 줄여 주는 제도:{" "}
        <Link href="/blog/vocational-training-card" className="underline underline-offset-4 hover:text-brand">국민내일배움카드</Link>{" · "}
        <Link href="/blog/national-employment-support" className="underline underline-offset-4 hover:text-brand">국민취업지원제도</Link>{" · "}
        <Link href="/?emp=구직중&via=license" rel="nofollow" className="underline underline-offset-4 hover:text-brand">지자체 응시료 지원 조회</Link>
      </p>

      <div className="mt-8 flex flex-wrap gap-2">
        <a href={`https://www.q-net.or.kr/crf005.do?id=crf00505&jmCd=${encodeURIComponent(l.code)}`} target="_blank" rel="noopener noreferrer" data-apply="큐넷 일정" className="btn btn-primary">
          큐넷에서 시험 일정 보기
        </a>
        <Link href={`/jobs/q/${encodeURIComponent(l.field)}`} className="btn btn-ghost">이 분야 공공기관 채용</Link>
      </div>

      {same.length > 0 && (
        <section id="same" className="mt-14 scroll-mt-28">
          <h2 className="sec-title text-[1.0625rem] font-extrabold">같은 분야의 다른 종목</h2>
          <div className="mt-4 flex flex-wrap gap-2">
            {same.map((x) => (
              <Link key={x.code} href={`/license/${encodeURIComponent(x.code)}`} className="chip">
                {x.name}<span className="text-[12px] text-faint">{x.series}</span>
              </Link>
            ))}
          </div>
        </section>
      )}

      <AdSlot name="detail_bottom" tall />

      <RelatedLinks items={licenseRelated()} />
      {/* 바깥 자료 홍보(PromoBanner)는 이 종목과 관계없는 묶음이라 상세 쪽에서 뺐다(2026-11-16). */}
    </div>
  );
}
