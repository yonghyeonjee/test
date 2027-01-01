import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import AdSlot from "@/components/AdSlot";
import JsonLd from "@/components/JsonLd";
import MidAd from "@/components/MidAd";
import RelatedLinks from "@/components/RelatedLinks";
import RecentTracker from "@/components/RecentTracker";
import SaveItemButton from "@/components/SaveItemButton";
import SaveOrgButton from "@/components/SaveOrgButton";
import CoverLetterSample from "@/components/CoverLetterSample";
import ShareButton from "@/components/ShareButton";
import OrgMark from "@/components/OrgMark";
import Glyph, { fileGlyph } from "@/components/Glyph";
import CalendarAdd from "@/components/CalendarAdd";
import TopStripAd from "@/components/TopStripAd";
import MiniMap from "@/components/MiniMap";
import PublicOrgCard from "@/components/PublicOrgCard";
import OrgPayCard from "@/components/OrgPayCard";
import { jobEvents } from "@/lib/calEvents";
import { locateJob } from "@/lib/geo";
import { STATUS_LABEL } from "@/lib/db";
import { findPublicOrg } from "@/lib/govData";
import { getGuideByOrg, guidePath } from "@/lib/guides";
import { getJobSummary, getJobSummaryStrict } from "@/lib/jobSummary";
import { dot, findJobSource, getJob, getJobAttach, getOrgStat, getRelatedJobs, peakMonths, type Job } from "@/lib/pubJobs";
import { factsLine, getJobFacts } from "@/lib/jobFacts";
import JobFactsBox from "@/components/JobFactsBox";
import JobInsights from "@/components/JobInsights";
import { getJobHistory, historyLine } from "@/lib/jobHistory";
import { getPayCompare } from "@/lib/jobPay";
import { jobSummary } from "@/lib/jobText";
import { STAGE_TEXT, detailOf, detectRole, stageOf } from "@/lib/jobRole";
import { josaOnly } from "@/lib/faq";
import { employmentFromTitle, jobLocation, salaryFromPay } from "@/lib/jobSchema";
import type { JobSummary } from "@/lib/jobSummary";
import { googleOnly } from "@/lib/googleIndex";
import { isAlioId } from "@/lib/jobTwins";
import { jobsRelated } from "@/lib/related";
import { pageGraph } from "@/lib/schema";
import { SITE_NAME, SITE_URL, withOg } from "@/lib/seo";
import { getStory } from "@/lib/stories";

// 공고는 수만 건이라 미리 만들지 않는다. 처음 열릴 때 만들고 하루 동안 쓴다.
export const dynamicParams = true;
// 사흘(예전 하루). 공고 수천 개를 매일 새로 그리면 캐시 저장(ISR Writes)이 무료 한도를 넘었다. 날짜는 절대 날짜로만 적는다.
export const revalidate = 259200;
export function generateStaticParams() {
  return [];
}

type P = { params: { id: string } };

/** "대법원 수원지방법원 안산지원" → "수원지방법원 안산지원". 상위 기관은 뺀다. */
function orgShort(org: string | null) {
  if (!org) return "";
  const t = org.trim().split(/\s+/);
  return t.length >= 3 ? t.slice(-2).join(" ") : org;
}

/**
 * 검색 결과 제목. 공고 이름을 그대로 쓰면 korea.kr·나라일터와 글자까지 같은
 * 제목이 되어 정부 사이트 아래로 밀린다. 사람이 치는 말(기관·직무·단계)로
 * 다시 짓고, 우리만 가진 것(접수 기간·다음 채용 시기)을 뒤에 붙인다.
 * 원래 공고 이름은 h1 과 설명문에 그대로 남긴다.
 */
function seoJobTitle(job: Job, role: ReturnType<typeof detectRole>, detail: string | null, stage: ReturnType<typeof stageOf>) {
  const org = orgShort(job.org);
  const subject = detail ?? role?.name ?? "";
  const kind = /공무직|무기계약/.test(job.title) ? "공무직" : /기간제/.test(job.title) ? "기간제" : /임기제/.test(job.title) ? "임기제"
    : /인턴/.test(job.title) ? "인턴" : /계약직/.test(job.title) ? "계약직" : "";
  // "공무직 공무직": 자리 이름이 곧 고용 형태인 공고가 있다. 이미 든 말은 다시 붙이지 않는다(2026-10-29).
  // "공군 공군제11전투비행단": 기관 이름 앞 낱말이 뒤 낱말에 포함되면 앞 낱말을 뺀다.
  const orgDedup = org.split(" ").filter((w, i, a) => !a.slice(i + 1).some((x) => x.includes(w))).join(" ");
  const head = [orgDedup, subject, kind].filter((w, i, a) => Boolean(w) && !a.slice(0, i).some((x) => x && x.includes(w!))).join(" ");
  if (!head) return `${job.title} — 공공기관 채용공고`;
  // "채용공고"로 적는다 — 유입 검색어가 "{기관} 채용"과 "{기관} 채용공고" 두 꼴이고, 뒤 꼴이 앞 꼴을 품는다(2026-10-29).
  const stageLabel = { final: "최종합격자 발표", interview: "면접·서류합격 안내", plan: "채용 계획", repost: "재공고", open: "채용공고" }[stage];
  // 뒤쪽은 이 공고만의 것: 지역 · 마감일. 모든 쪽에 같은 말("접수 방법과 자격")은 맨 뒤 한 번만.
  const hook =
    stage === "final" || stage === "interview" ? "제출서류와 다음 채용 시기"
    : [job.region, job.end ? `${dot(job.end)} 마감` : null, "자격·접수 방법"].filter(Boolean).join(" · ");
  return `${head} ${stageLabel} — ${hook}`.replace(/\s+/g, " ").trim();
}

export async function generateMetadata({ params }: P): Promise<Metadata> {
  const job = await getJob(decodeURIComponent(params.id));
  // 없는 번호. 쪽은 404(app/not-found.tsx)로 나간다.
  if (!job) return withOg({
    title: "내려간 채용 공고 — 지금 접수 중인 공공기관 채용",
    description: "이 공고는 마감되어 목록에서 내려갔거나 주소가 바뀌었습니다. 지금 접수 중인 공공기관 채용 공고를 대신 보여 드립니다.",
    robots: { index: false, follow: true },
  });
  const role = detectRole(job.title, job.org);
  const rawDetail = detailOf(job.title);
  const detail = rawDetail && rawDetail !== role?.name ? rawDetail : null;
  const stage = stageOf(job.title);
  // 요약은 엄격한 판으로 읽는다. 못 읽었으면(DB 오류) 요약이 있는 것으로 쳐서 색인을 남긴다 — 잠깐의 오류로
  // noindex 가 사흘 캐시에 남으면 안 된다(2026-10-17).
  const [attach, sumRead, facts, history] = await Promise.all([getJobAttach(job.id), getJobSummaryStrict(job.id).catch(() => "error" as const), getJobFacts(job), getJobHistory(job).catch(() => null)]);
  const sum = sumRead === "error" ? null : sumRead;
  // 2026-10-29 색인 규칙(사용자 결정): 지난 공고도 색인한다. 마감일·요약 유무로 noindex 하지 않는다.
  // 10/17~10/26 에 넣었던 "1년 넘은 것·마감 90일 넘은 것·요약 없는 것" noindex 를 걷었다. 지난 공고 쪽에는
  // 기관 이력·다음 채용 시기 같은 이 사이트만의 내용을 붙여 얇지 않게 한다.
  // 합격자 발표·면접 안내는 noindex,follow — 지원하는 공고가 아니고 같은 기관 모집 공고와 겹친다.
  // 2026-10-30 중간안(사용자 결정): 지난 공고 가운데 이 사이트만의 내용이 하나도 없는 것 — 공고 요약도 없고, 기관 공고가
  // 5건 미만이라 "이 공고를 숫자로" 상자도 비는 것 — 만 noindex,follow. 구글 쪽 설명으로는 같은 틀의 복사본 묶음에서
  // 빠져나오려면 쪽 내용이 크게 달라야 하는데, 그런 쪽은 제목·날짜뿐이라 다를 수가 없다. 요약을 못 읽었으면(DB 오류)
  // 요약이 있는 것으로 쳐서 색인을 남긴다(sumRead === "error").
  //
  // 2026-11-16 색인 규칙(사용자 결정, 10/29·10/30 규칙을 뒤집는다): 접수 중이고 공고 요약이 붙은 모집 공고만 색인한다.
  // 서치 콘솔에서 색인에 남은 461쪽은 전부 10/13 이전에 마지막으로 긁힌 쪽이었고, 그 뒤에 다시 긁힌 쪽은 홈까지 하나도
  // 남지 않았다 — 쪽 하나가 아니라 사이트 전체에 대한 판정이다. 그때 색인 대상으로 열려 있던 것은 마감 공고 23만여 쪽이고,
  // 그 쪽들에 이 공고만의 내용은 제목과 날짜뿐이었다(기관 숫자는 같은 기관의 모든 공고에 같다). 접수 중 + 요약은 1,260쪽쯤.
  // 마감 공고 쪽은 그대로 열리고(noindex,follow) 기관·지역 쪽으로 잇는다. 사이트맵(getTopJobIds)은 이미 같은 기준이다.
  const hasSummary = sumRead === "error" || sumRead !== null;
  const noindex = stage === "final" || stage === "interview" || job.status === "closed" || !hasSummary;
  // 설명문은 검색 결과에 160자쯤만 보인다. 요약 한 줄이 있으면 그것이 먼저, 파일 이름이 길면 앞의 것만.
  const names = attach ? attach.files.slice(0, 3).map((f) => f.name.replace(/\.[a-z0-9]+$/i, "")) : [];
  const fileNote = attach && attach.files.length
    ? ` 첨부 ${attach.files.length}개: ${names.join(", ").slice(0, 90)}${attach.files.length > 3 || names.join(", ").length > 90 ? " 등" : ""}.`
    : "";
  return withOg({
    ...(noindex ? { robots: { index: false, follow: true } } : {}),
    ...googleOnly(false),
    title: seoJobTitle(job, role, detail, stage),
    // 설명문은 공고 이름으로 시작한다 — 이름 그대로 치는 검색에도 걸리게.
    // 설명문은 공고 이름 → 요약 한 줄 → 이 사이트만 센 숫자(기관 최근 1년 공고 수·순위, 접수 기간 비교, 몰리는 달) 순.
    // 같은 공고를 실은 다른 사이트와 설명문부터 달라야 한다(2026-10-30). 첨부 이름은 자리가 남을 때만.
    description: (() => {
      const uniq = factsLine(job, facts);
      const base = `${job.title}. ${sum?.summary.one_line ? `${sum.summary.one_line}. ` : role ? `${role.name} 자리입니다. ` : ""}${uniq ? `${uniq} ` : ""}${jobSummary(job)}`;
      // 2026-11-16 이 자리의 모집 이력·발표까지 걸린 날(lib/jobHistory)은 이 공고에만 해당하는 내용이라 첨부 이름보다 먼저 붙인다.
      const hist = historyLine(history);
      const withHist = hist && base.length < 120 ? `${base} ${hist}` : base;
      return withHist.length < 150 ? `${withHist}${fileNote}` : withHist;
    })(),
    keywords: [
      job.org, job.region && `${job.region} 채용`, job.hire,
      role?.name, role && `${role.name} 채용`, detail && `${detail} 채용`,
      job.region && role && `${job.region} ${role.name}`,
      "공공기관 채용", "채용 공고",
    ].filter(Boolean) as string[],
    alternates: { canonical: `/jobs/${encodeURIComponent(job.id)}` },
  });
}

const Row = ({ k, v }: { k: string; v: React.ReactNode }) =>
  v ? (
    <div className="flex gap-3 border-b border-line py-2.5 last:border-b-0">
      <dt className="w-[5.5rem] shrink-0 text-[13px] text-muted">{k}</dt>
      <dd className="min-w-0 flex-1 text-[14.5px]">{v}</dd>
    </div>
  ) : null;

/**
 * 구글 채용 검색이 읽는 표시.
 *
 * 날짜와 기관만으로는 부족하다. 구글은 description 에 "직무·자격·근무조건"
 * 이 실제로 담기기를 요구하는데, 우리가 가진 것은 목록에서 긁은 몇 줄뿐이다.
 * 그래서 근무지·고용형태·모집인원 가운데 하나라도 있어 요약이 알맹이를
 * 갖출 때만 내보낸다. 빈 껍데기를 400건씩 내보내면 얻는 것보다 잃는 것이
 * 크다.
 */
/** 날짜는 기계가 읽는 꼴(<time datetime>)로. 화면에는 2026.10.15 처럼. */
const When = ({ iso }: { iso: string | null }) => (iso ? <time dateTime={iso.slice(0, 10)}>{dot(iso)}</time> : <>—</>);

/**
 * 공고 요약(첨부 공고문에서 뽑아 화면 "공고 요약"에 그린 것)을 구글이 읽는 설명 HTML 로.
 * 구글은 description 에 공고 전문을 원한다. 화면에 있는 것만 옮긴다.
 */
function summaryHtml(s: JobSummary, lead: string): string {
  const esc = (x: string) => x.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  const list = (h: string, xs: string[]) => (xs.length ? `<p><b>${h}</b></p><ul>${xs.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : "");
  const pos = s.positions.map((p) => [p.name, p.grade, p.type, p.headcount].filter(Boolean).join(" · "));
  const work = [["근무지", s.work.place], ["근무 시간", s.work.hours], ["보수", s.work.pay], ["근무 기간", s.work.term]]
    .filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`);
  const period = [s.period.start && `시작 ${s.period.start}`, s.period.end && `마감 ${s.period.end}`, s.period.how && `방법 ${s.period.how}`].filter(Boolean) as string[];
  return [
    `<p>${esc(s.one_line || lead)}</p>`,
    list("모집 분야", pos), list("자격 요건", s.requirements), list("우대 사항", s.preferred),
    list("근무 조건", work), list("접수", period), list("제출 서류", s.documents), list("전형 절차", s.process),
    s.contact ? `<p>문의: ${esc(s.contact)}</p>` : "",
    s.one_line ? `<p>${esc(lead)}</p>` : "",
  ].join("");
}

function jobNode(job: Job, sum?: JobSummary | null) {
  // 2026-10-17 접수 중이고 공고 요약이 있는 것만 구인으로 내보낸다. 요약이 없으면 description 이 틀 문장
  // 몇 줄뿐이라 구글이 요구하는 "공고 전문"에 못 미치고, 마감된 공고는 구인이 아니다. 빵부스러기 등 나머지 표시는 그대로.
  if (!sum || job.status === "closed") return null;
  if (!job.reg || !job.org) return null;
  if (!job.region && !job.hire && !job.headcount) return null;
  // 합격자 발표·면접 안내는 모집 공고가 아니다(색인도 하지 않는다). 구글에 구인으로 내보내지 않는다.
  const stage = stageOf(job.title);
  if (stage === "final" || stage === "interview") return null;
  const role = detectRole(job.title, job.org);
  const employment = role?.employment ?? employmentFromTitle(job.title)
    ?? employmentFromTitle(sum.positions.map((p) => p.type).join(" "));
  // 직무 일반 설명(role.does)은 같은 직무의 모든 공고에 같은 글이라 뺐다(2026-11-16).
  const lead = role ? `${role.name} 자리입니다. ${jobSummary(job)}` : jobSummary(job);
  // 급여·자격·근무 시간까지. 구글이 권하는 칸(baseSalary 등)이 여기서 찬다.
  const salary = salaryFromPay(sum.work.pay);
  const openings = job.headcount && /^\d+$/.test(job.headcount) ? Number(job.headcount)
    : sum.positions.reduce((n, p) => n + (Number((p.headcount.match(/\d+/) ?? ["0"])[0]) || 0), 0) || null;
  return {
    "@type": "JobPosting",
    "@id": `${SITE_URL}/jobs/${encodeURIComponent(job.id)}#posting`,
    title: job.title,
    description: summaryHtml(sum, lead),
    ...(sum.requirements.length ? { qualifications: sum.requirements.join("\n") } : {}),
    ...(sum.work.hours ? { workHours: sum.work.hours } : {}),
    ...(salary ? { baseSalary: salary } : {}),
    ...(role ? { occupationalCategory: role.name } : {}),
    ...(employment ? { employmentType: employment } : {}),
    datePosted: job.reg,
    ...(job.end ? { validThrough: job.end } : {}),
    hiringOrganization: { "@type": "Organization", name: job.org },
    // 지역이 비어도 근무지를 뺄 수 없다 — 구글이 공고 자체를 무효로 친다.
    jobLocation: jobLocation(job),
    url: `${SITE_URL}/jobs/${encodeURIComponent(job.id)}`,
    identifier: { "@type": "PropertyValue", name: sourceName(job.id), value: job.id },
    ...(openings ? { totalJobOpenings: openings } : {}),
    // 우리 쪽에서 바로 지원할 수 없다. 원문으로 가야 한다.
    directApply: false,
  };
}

export default async function JobDetail({ params }: P) {
  const id = decodeURIComponent(params.id);
  const job = await getJob(id);
  if (!job) {
    // 해외채용(월드잡) 번호로 들어온 것은 그쪽 목록으로. 나머지는 진짜 404(app/not-found.tsx).
    // 전에는 200 + noindex 로 냈는데, 구글은 그것을 소프트 404 로 센다. 10/24 에 loading.tsx 를
    // 빼서 응답이 스트리밍되지 않으니 이제 notFound() 가 404 머리글로 나간다(/jobs/org 와 같다).
    // 이 폴더에 not-found.tsx 를 두어 봤지만(#294) 운영에서 HTML 은 늘 전역 404 였고, 그 내용은
    // 모든 공고 쪽 응답에 미리 그려져 실렸다(DB 조회 하나가 쪽마다 더 돎). 그래서 뺐다(2026-10-29).
    // getJob 은 DB 오류면 예외를 던지므로(10/16) 오류가 404 로 굳는 일은 없다.
    const src = await findJobSource(id).catch(() => null);
    if (src === "worldjob") redirect("/jobs/overseas");
    notFound();
  }
  const [related, stat, attach, guide, sum, porg, facts] = await Promise.all([
    getRelatedJobs(job),
    job.org ? getOrgStat(job.org) : Promise.resolve(null),
    getJobAttach(job.id),
    getGuideByOrg(job.org),
    getJobSummary(job.id),
    findPublicOrg(job.org),
    getJobFacts(job),
  ]);
  // 이 공고에만 해당하는 자료(2026-11-16): 같은 자리의 모집 이력·발표까지 걸린 날, 접수 중 공고와 견준 보수. 못 읽으면 그 칸만 빠진다.
  const [history, pay] = await Promise.all([
    getJobHistory(job).catch(() => null),
    getPayCompare(job, sum?.summary).catch(() => null),
  ]);
  const story = job.org ? await getStory(`org-${job.org.replace(/[^0-9A-Za-z가-힣]+/g, "-").replace(/^-|-$/g, "")}`) : null;
  const peak = stat ? peakMonths(stat.months) : null;
  // 기관 쪽(/jobs/org)은 2026-10-17 부터 잡알리오 공고도 목록에 올리므로 잡알리오에만 내는 기관도 쪽이 있다. 늘 잇는다.
  const orgLink = Boolean(job.org);
  const role = detectRole(job.title, job.org);
  const stage = stageOf(job.title);
  // 마감 공고에서 대신 볼 것: 같은 기관(없으면 같은 지역)의 공고 가운데 지금 접수 중인 모집 공고 세 건까지.
  const openNow = job.status === "closed"
    ? related.filter((r) => (r.status === "ongoing" || r.status === "always") && stageOf(r.title) === "open").slice(0, 3)
    : [];
  const ld = pageGraph({
    path: `/jobs/${encodeURIComponent(job.id)}`,
    name: job.title,
    description: jobSummary(job),
    dateModified: job.checked ?? job.reg,
    // 화면 위 길잡이 그대로: 채용 · {지역}
    crumbs: [
      { name: "채용", path: "/jobs" },
      ...(job.region
        ? [{ name: job.region, path: `/jobs/region/${encodeURIComponent(job.region)}` }]
        : []),
      { name: job.title },
    ],
    about: jobNode(job, sum?.summary),
  });

  return (
    <article className="pb-4">
      <JsonLd data={ld} />
      <RecentTracker kind="job" id={job.id} title={job.title} sub={orgShort(job.org) || job.region || undefined} />

      <nav aria-label="위치" className="mt-6 text-[13px] text-muted">
        <Link href="/jobs" className="inline-block py-1 hover:text-brand">채용</Link>
        {job.region && (
          <>
            {" · "}
            <Link href={`/jobs/region/${encodeURIComponent(job.region)}`} className="inline-block py-1 hover:text-brand">
              {job.region}
            </Link>
          </>
        )}
      </nav>

      <header className="mt-2 flex items-start gap-4">
        <OrgMark org={job.org} hire={job.hire} size="lg" />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5">
            {/* 합격자 발표·면접 안내는 지원할 수 없는 공고다. 게시 기간만 보고 "진행 중"이라 적으면 접수 중으로 읽힌다. */}
            {stage === "final" ? <span className="badge">합격자 발표</span>
              : stage === "interview" ? <span className="badge">면접 안내</span>
              : (job.start || job.end) && <span className="badge">{STATUS_LABEL[job.status]}</span>}
            {job.reg && <span className="num badge badge-quiet">{dot(job.reg)} 등록</span>}
            {job.hire && <span className="badge badge-quiet">{job.hire}</span>}
          </div>
          <h1 className="display mt-3 text-[1.5rem] leading-tight">{job.title}</h1>
          <p className="mt-2 text-[14.5px] leading-relaxed text-muted">{jobSummary(job)}</p>
          {/* 저장(즐겨찾기)과 공유. 다시 찾아올 사람이 많다 — 접수 기간이 긴 공고는 특히. */}
          <div className="mt-3 flex flex-wrap items-center gap-2">
            <SaveItemButton kind="job" id={job.id} title={job.title} sub={orgShort(job.org) || job.region || null} endDate={job.end} />
            <ShareButton title={job.title} text={`${orgShort(job.org) || ""} ${job.title}`.trim()} />
            {/* 이 공고 하나만 보고 나가는 사람(ChatGPT·검색 유입)이 같은 기관의 다음 공고를 챙기게. */}
            {job.org && <SaveOrgButton org={job.org} />}
          </div>
        </div>
      </header>

      {/* 마감한 모집 공고(2026-10-29 부터 지난 공고도 색인한다). 지난 공고로 들어온 사람이 찾는 것은
          "다음은 언제, 지금 열린 것은 무엇"이다 — 이 기관의 채용 시기와 지금 접수 중인 공고로 잇는다.
          2026-12-26 기본 정보·지도 아래(휴대폰에서 화면 두 장 밑)에 있던 것을 머리글 바로 아래로 올리고, 지금 접수 중인
          공고를 제목으로 바로 보여 준다. 공고 상세로 들어온 방문 열 가운데 셋이 마감 공고였고 아홉이 한 쪽만 보고 나갔다. */}
      {job.status === "closed" && stage === "open" && (
        <section className="mt-5 rounded-card border-l-[3px] border-muted bg-surface2/60 px-4 py-3" aria-label="마감 안내">
          <b className="block text-[14px] font-bold">
            {job.end ? `${dot(job.end)}에 접수가 끝난 공고입니다` : "접수가 끝난 공고입니다"}
          </b>
          <p className="mt-1 text-[13.5px] leading-relaxed text-ink2">
            {facts.peak
              ? <>{orgShort(job.org)} 공고는 주로 <strong>{facts.peak.label}</strong>에 올라옵니다({facts.peak.share}%). </>
              : facts.orgTotal >= 5 ? <>{orgShort(job.org)} 공고는 특정 달에 몰리지 않고 연중 올라옵니다. </> : null}
            {facts.orgOpen > 0
              ? <>지금 접수 중인 공고가 <strong className="num">{facts.orgOpen}건</strong> 있습니다.</>
              : stat?.lastReg ? <>가장 최근 공고는 {dot(stat.lastReg)}에 올라왔습니다.</> : <>같은 자리를 다시 뽑는 일이 많으니 기관 이력과 지역의 접수 중 공고를 함께 보세요.</>}
          </p>
          {openNow.length > 0 && (
            <ul className="mt-2.5 grid gap-1.5">
              {openNow.map((r) => (
                <li key={r.id}>
                  <Link href={`/jobs/${encodeURIComponent(r.id)}`} className="card card-link flex items-center justify-between gap-3 px-3.5 py-2.5">
                    <span className="min-w-0">
                      <b className="block truncate text-[14px] leading-snug">{r.title}</b>
                      <span className="block truncate text-[12.5px] text-muted">
                        {[orgShort(r.org), r.region, r.end && `${dot(r.end)} 마감`].filter(Boolean).join(" · ")}
                      </span>
                    </span>
                    <span aria-hidden className="shrink-0 text-faint">›</span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-2.5 flex flex-wrap gap-2">
            {job.org && <Link href={`/jobs/org/${encodeURIComponent(job.org)}`} className="chip">{orgShort(job.org)} 채용 이력·접수 중 공고</Link>}
            {job.region && <Link href={`/jobs/region/${encodeURIComponent(job.region)}`} className="chip">{job.region} 접수 중 공고</Link>}
          </div>
        </section>
      )}

      <TopStripAd className="mt-5" />

      <dl className="card mt-6 p-5">
        <Row k="기관" v={job.org} />
        <Row k="근무 지역" v={job.region} />
        <Row k="고용 형태" v={job.hire} />
        <Row k="채용 구분" v={job.recruit} />
        <Row k="분야" v={job.sectors} />
        <Row k="모집 인원" v={job.headcount ? `${job.headcount}명` : null} />
        <Row k="접수 기간" v={job.start || job.end ? <><When iso={job.start} /> ~ <When iso={job.end} /></> : null} />
        <Row k="등록일" v={job.reg ? <When iso={job.reg} /> : null} />
        {/* 원천에서 마지막으로 확인한 날. "언제 자료인지"가 보이게(2026-10-30). */}
        <Row k="자료 확인" v={job.checked ? <><When iso={job.checked} /> <span className="text-muted">{sourceName(job.id)}에서 확인</span></> : null} />
      </dl>

      {/* 기관·직무별 자기소개서 예시(2026-12-01). 기본 정보 바로 아래(12-01 "더 위로"). 버튼을 눌러야 받아 오므로
          쪽 HTML(검색엔진이 읽는 본문)에는 들어가지 않는다. 지원할 수 없는 공고(합격자 발표·면접 안내)에는 내지 않는다. */}
      {role && stage !== "final" && stage !== "interview" && <CoverLetterSample jobId={job.id} roleName={role.name} orgName={orgShort(job.org) || null} />}

      {/* 이 사이트만 센 숫자. 원문 복사본과 다른 점이 HTML 앞쪽에 오게 기본 정보 바로 아래(2026-10-30). */}
      <JobFactsBox job={job} f={facts} />

      {/* 접수 마감을 캘린더에, 기관 자리는 지도에. 합격자 발표·면접 공고에는 마감이 없다. */}
      {(() => {
        // 마감한 공고는 캘린더에 담을 날이 없다(2026-10-29).
        const events = stage === "final" || stage === "interview" || job.status === "closed" ? [] : jobEvents(job);
        const place = locateJob(job);
        if (!events.length && !place) return null;
        return (
          <section className="mt-5 grid gap-3">
            {events.length > 0 && (
              <div className="card flex flex-wrap items-center gap-x-4 gap-y-2 px-5 py-4">
                <span className="min-w-0 flex-1 text-[14px] leading-snug">
                  <b>{job.end ? `접수 마감 ${dot(job.end)}` : `접수 ${dot(job.start)}`}</b>
                  <span className="text-muted"> — 내 캘린더에 담아 두면 놓치지 않습니다.</span>
                </span>
                <CalendarAdd events={events} file={job.title} />
              </div>
            )}
            {place && (
              <MiniMap lat={place.lat} lng={place.lng} label={place.label} approx={place.approx}
                       query={job.org ?? job.title} kind="jobs" />
            )}
          </section>
        );
      })()}

      {/* 마감 안내는 2026-12-26 머리글 바로 아래로 올렸다(위 참고). */}

      {/* 모집이 아닌 공고(합격자 발표·면접 안내)는 지원할 수 없다. 제일 먼저 말한다. */}
      {stage !== "open" && (
        <div className={`mt-5 rounded-card border-l-[3px] px-4 py-3 ${
          stage === "final" || stage === "interview"
            ? "border-alert bg-alertSoft/60" : "border-brand bg-brandSoft/50"}`}>
          <b className="block text-[14px] font-bold">{STAGE_TEXT[stage].label}</b>
          <p className="mt-1 text-[13.5px] leading-relaxed text-ink2">{STAGE_TEXT[stage].body}</p>
        </div>
      )}

      {/* 첨부(공고문·양식). 정책브리핑 또는 나라일터 상세에서 읽어 둔 것. 사람이 제일 먼저 찾는 것이라 위에 둔다.
          바깥으로 나가는 "원문 보기" 는 맨 아래 — 읽기 전에 나가지 않게. */}
      {attach && (attach.files.length > 0 || attach.grade || attach.workArea) && (
        <section className="card mt-6 p-5" id="files">
          <h2 className="text-[15px] font-extrabold">
            첨부파일 <span className="num ml-1 text-[13px] font-semibold text-muted">{attach.files.length}개</span>
          </h2>
          {(attach.grade || attach.workArea) && (
            <p className="mt-2 text-[13.5px] text-ink2">
              {attach.grade && <>채용직급 <b>{attach.grade}</b></>}
              {attach.grade && attach.workArea && " · "}
              {attach.workArea && <>근무지역 <b>{attach.workArea}</b></>}
            </p>
          )}
          <ol className="mt-3 divide-y divide-line">
            {attach.files.map((f, i) => (
              <li key={f.dl} className="flex flex-wrap items-center gap-x-3 gap-y-2 py-2.5">
                <span className={`inline-flex h-7 items-center gap-1 rounded-[8px] px-1.5 text-[11px] font-extrabold uppercase ${
                  f.ext === "pdf" ? "bg-alertSoft text-alert" : f.ext === "hwp" || f.ext === "hwpx" ? "bg-brandSoft text-brand" : "bg-surface2 text-muted"}`}>
                  <Glyph name={fileGlyph(f.ext)} className="h-4 w-4" strokeWidth={2.2} />{f.ext || "파일"}
                </span>
                {/* 휴대폰에서는 이름이 단추 사이에 끼어 한두 글자씩 세로로 꺾였다(2026-12-01). 이름에 최소 너비를 주어
                    단추가 다음 줄로 내려가게 하고, 그 줄에서는 오른쪽에 붙인다. */}
                <span className="min-w-[11rem] flex-1 break-keep text-[14px] leading-snug text-ink [overflow-wrap:anywhere] sm:min-w-0">
                  <span className="num mr-1 text-muted">{i + 1}.</span>{f.name}
                </span>
                <span className="ml-auto flex shrink-0 gap-1.5">
                  {f.view && <a href={f.view} target="_blank" rel="noopener noreferrer nofollow" className="btn btn-ghost px-3 py-1.5 text-[13px]">바로보기</a>}
                  <a href={f.dl} target="_blank" rel="noopener noreferrer nofollow" className="btn btn-primary px-3 py-1.5 text-[13px]">내려받기</a>
                </span>
              </li>
            ))}
          </ol>
          <p className="mt-3 text-xs leading-relaxed text-faint">
            {attach.from === "korea" ? (
              <>파일은 <a href={attach.url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 hover:text-brand">대한민국 정책브리핑(korea.kr)</a>에 기관이 올린 원본으로 바로 이어집니다.</>
            ) : (
              <>파일은 <a href={attach.url} target="_blank" rel="noopener noreferrer" className="underline underline-offset-2 hover:text-brand">나라일터 원문 공고</a>에 기관이 올린 원본으로 바로 이어집니다.</>
            )}
            {" "}HWP 는 한글 또는 한컴 뷰어로 엽니다.
          </p>
        </section>
      )}

      {/* 공고 요약. 첨부 공고문을 읽어 뽑은 이 공고의 사실. 원문을 옮기지 않고 항목으로만 적고, 원문이 기준이라고 매번 적는다. */}
      {sum && (
        <section className="mt-10" aria-labelledby="job-sum-h">
          <h2 id="job-sum-h" className="sec-title text-[1.0625rem] font-extrabold">공고 요약</h2>
          {sum.summary.one_line && <p className="mt-3 text-[15.5px] font-semibold leading-relaxed text-ink">{sum.summary.one_line}</p>}
          {sum.summary.positions.length > 0 && (
            <div className="mt-4 overflow-x-auto rounded-card border border-line">
              <table className="w-full text-[14px]">
                <thead><tr className="bg-surface2 text-left text-[13px] text-muted">
                  <th className="px-3 py-2 font-semibold">모집 분야</th><th className="px-3 py-2 font-semibold">인원</th><th className="px-3 py-2 font-semibold">직급·형태</th>
                </tr></thead>
                <tbody>
                  {sum.summary.positions.map((p, i) => (
                    <tr key={i} className="border-t border-line">
                      <td className="px-3 py-2">{p.name}</td>
                      <td className="num px-3 py-2">{p.headcount || "—"}</td>
                      <td className="px-3 py-2 text-muted">{[p.grade, p.type].filter(Boolean).join(" · ") || "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <dl className="mt-4 grid gap-x-6 gap-y-3 text-[14.5px] leading-relaxed sm:grid-cols-2">
            {(sum.summary.period.end || sum.summary.period.start) && (
              <div><dt className="text-[12.5px] font-bold text-muted">접수 기간</dt><dd className="num mt-0.5">{[sum.summary.period.start, sum.summary.period.end].filter(Boolean).join(" ~ ")}</dd></div>
            )}
            {sum.summary.period.how && <div><dt className="text-[12.5px] font-bold text-muted">접수 방법</dt><dd className="mt-0.5">{sum.summary.period.how}</dd></div>}
            {sum.summary.work.place && <div><dt className="text-[12.5px] font-bold text-muted">근무지</dt><dd className="mt-0.5">{sum.summary.work.place}</dd></div>}
            {sum.summary.work.hours && <div><dt className="text-[12.5px] font-bold text-muted">근무 시간</dt><dd className="mt-0.5">{sum.summary.work.hours}</dd></div>}
            {sum.summary.work.pay && <div><dt className="text-[12.5px] font-bold text-muted">보수</dt><dd className="mt-0.5">{sum.summary.work.pay}</dd></div>}
            {sum.summary.work.term && <div><dt className="text-[12.5px] font-bold text-muted">근무 기간</dt><dd className="mt-0.5">{sum.summary.work.term}</dd></div>}
            {sum.summary.contact && <div><dt className="text-[12.5px] font-bold text-muted">문의</dt><dd className="mt-0.5">{sum.summary.contact}</dd></div>}
          </dl>
          {([["응시 자격", sum.summary.requirements], ["우대 사항", sum.summary.preferred], ["제출 서류", sum.summary.documents], ["전형 절차", sum.summary.process], ["유의사항", sum.summary.notes]] as [string, string[]][])
            .filter(([, xs]) => xs.length > 0).map(([h, xs]) => (
            <div key={h} className="mt-4">
              <h3 className="text-[14px] font-bold">{h}</h3>
              <ul className="mt-1.5 space-y-1 text-[14.5px] leading-relaxed text-ink2">
                {xs.map((x) => (
                  <li key={x} className="flex gap-2.5"><span className="mt-[10px] h-1.5 w-1.5 shrink-0 rounded-full bg-brand" aria-hidden /><span>{x}</span></li>
                ))}
              </ul>
            </div>
          ))}
          <p className="mt-3 text-xs leading-relaxed text-muted">
            {isAlioId(job.id) ? "출처: 알리오 채용공시. 빠진 조건이 있을 수 있으니 접수 전에 원문으로 확인하세요." : <>
            첨부 공고문{sum.files.length ? `(${sum.files.map((f) => f.replace(/\.[a-z0-9]+$/i, "")).join(", ")})` : ""} 요약입니다. 빠진 조건이 있을 수 있으니 접수 전에 원문으로 확인하세요.</>}
          </p>
        </section>
      )}

      <JobInsights job={job} history={history} pay={pay} />

      {/* 2026-11-16 "{직무}, 어떤 일인가"(직무의 통례·대개 요구하는 것·고용 형태별 절차)를 뺐다. 같은 직무의 모든 공고에
          글자 그대로 같은 글이었고, 쪽이 스스로 "이 공고의 사실이 아니다"라고 적고 있었다. 제목에서 읽은 직무와 이어지는
          자격증 링크만 남긴다. */}
      {role?.licenses && role.licenses.length > 0 && (
        <p className="mt-8 text-[13.5px] leading-relaxed text-muted">
          {role.name} 관련 국가자격:{" "}
          {role.licenses.map((q, i) => (
            <span key={q}>
              {i > 0 && " · "}
              <Link href={`/license?q=${encodeURIComponent(q)}`}
                    className="underline underline-offset-4 hover:text-brand">{q}</Link>
            </span>
          ))}
        </p>
      )}
      {/* 본문 중간 광고. 공고 요약·첨부·직무 설명을 읽은 다음, 읽는 길 가운데에 하나만 둔다.
          예전엔 맨 아래 광고(detail_bottom) 바로 위에 있어, 켜면 둘이 붙었다(2026-10-08 옮김). */}
      <MidAd name="detail_mid" seed={job.id} context="job" className="mt-12" />

      {/* "이 공고, 이렇게 보세요" 문단(기관·지역·접수 기간을 문장으로 다시 적은 것)은 머리글·기본 정보 표와 같은 내용이라
          뺐다(2026-11-16). 기관별 작성 가이드로 가는 길만 남긴다. */}
      {guide && (
        <Link href={guidePath(guide.slug)} className="card card-link mt-10 flex items-center justify-between gap-3 border-brand/30 bg-brandSoft/40 px-5 py-4">
          <span>
            <span className="text-[12px] font-bold text-brand">작성 가이드</span>
            <b className="mt-0.5 block text-[15px] leading-snug">{guide.org} 자기소개서·직무수행계획서 작성법</b>
          </span>
          <span aria-hidden className="text-faint">›</span>
        </Link>
      )}
      {/* 이 기관이 언제·얼마나 뽑는지. 공고 원문을 그대로 실은 사이트에는 없는
          것이라 이 쪽이 따로 설 자리가 된다. 합격자 발표 쪽에서는 "다음 공고는
          언제쯤"이 곧 답이다. */}
      {stat && stat.n >= 5 && (
        <section className="mt-12">
          <h2 className="sec-title text-[1.0625rem] font-extrabold">
            {orgShort(job.org)}{stage === "final" || stage === "interview" ? ", 다음 채용은 언제쯤" : `${josaOnly(orgShort(job.org), "은는")} 얼마나 자주 뽑나`}
          </h2>
          <p className="mt-4 text-[15px] leading-[1.85] text-ink2">
            <strong>{job.org}</strong>{josaOnly(job.org ?? "", "은는")}{stat.firstReg ? ` ${stat.firstReg.slice(0, 4)}년부터 지금까지` : ""} 나라일터에
            공고 <strong className="num">{stat.n.toLocaleString("ko-KR")}건</strong>을 올렸습니다.
            {stat.avgDays !== null && <> 접수 기간은 평균 <strong className="num">{stat.avgDays}일</strong>입니다.</>}
            {peak ? <> 공고는 <strong>{peak.label}</strong>에 {peak.share}%가 몰립니다.</> : " 특정 달에 몰리지 않고 연중 올라옵니다."}
            {stat.openN > 0 && <> 지금 접수 중인 공고가 <strong className="num">{stat.openN}건</strong> 있습니다.</>}
            {stat.lastReg && <> 마지막 공고는 {dot(stat.lastReg)}에 올라왔습니다.</>}
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            <Link href={`/jobs/org/${encodeURIComponent(job.org!)}`} className="chip">{orgShort(job.org)} 채용 이력 전체</Link>
            {story && <Link href={`/story/${encodeURIComponent(story.slug)}`} className="chip">{orgShort(job.org)} 채용 시기 분석 글</Link>}
            {role && <Link href={`/jobs/q/${encodeURIComponent(role.name.split("·")[0])}`} className="chip">다른 기관의 {role.name} 채용</Link>}
          </div>
        </section>
      )}

      {/* 공공기관이면 어떤 곳인지(주무부처·유형·소재지·소개). 공고 원문에는 없는 내용이다(2026-10-21). */}
      {porg && <PublicOrgCard org={porg} />}
      {/* 그 기관의 직원 수·입사·퇴사·추정 월급(국민연금 가입 기준, 2027-01-01). 공공기관에만. */}
      {porg && job.org && <OrgPayCard org={job.org} alt={porg.name} className="mt-4" />}

      {/* 바깥으로 나가는 단추는 읽을 것을 다 읽은 뒤에. 위에 두면 읽기 전에 나간다. */}
      <div className="mt-8 flex flex-wrap gap-2">
        <a
          href={job.url ?? "https://www.gojobs.go.kr"}
          target="_blank"
          rel="noopener noreferrer"
          data-apply="원문 보기"
          className="btn btn-primary px-5 py-2.5"
        >
          {job.url ? `원문 공고 보기(${sourceName(job.id)})` : "나라일터에서 찾아보기"}
        </a>
        {job.region && (
          <Link href={`/jobs/region/${encodeURIComponent(job.region)}`} className="btn btn-ghost px-5 py-2.5">
            {job.region} 공고 더 보기
          </Link>
        )}
        {orgLink && job.org && (
          <Link href={`/jobs/org/${encodeURIComponent(job.org)}`} className="btn btn-ghost px-5 py-2.5">
            {job.org} 채용 이력
          </Link>
        )}
      </div>
      {/* 안내는 한 문단으로. 2026-10-17 공식 사이트로 오해하지 않게 민간 사이트임을 같이 적는다. */}
      <p className="mt-2 text-xs leading-relaxed text-muted">
        {/* 요약이 있으면 요약 상자 아래에 이미 "원문으로 확인" 안내가 있다. */}
        {!sum && "접수 방법·제출 서류·자격 요건은 기관이 올린 원문에만 있습니다. "}
        마감일이 바뀔 수 있으니 신청 전에 원문을 확인하세요. {SITE_NAME}은 인사혁신처나 각 기관이 운영하는 공식 사이트가 아닙니다.
      </p>

      {/* 자동으로 만든 "자주 묻는 질문"과 그 FAQPage 표시를 뺐다(2026-11-16). 답이 공고 요약·기관 숫자 상자에 이미 있는
          내용을 문답 꼴로 한 번 더 적은 것이었고, 공고 수천 쪽에 같은 질문이 구조화 데이터로 붙어 있었다. */}

      {related.length > 0 && (
        <section className="mt-14">
          <h2 className="sec-title text-[1.0625rem] font-extrabold">
            {orgLink && job.org ? (
              <Link href={`/jobs/org/${encodeURIComponent(job.org)}`} className="inline-block py-1 hover:text-brand">
                {job.org}의 다른 공고
              </Link>
            ) : (
              "함께 보면 좋은 공고"
            )}
          </h2>
          <ul className="mt-4 grid gap-3">
            {related.map((r) => (
              <li key={r.id}>
                <Link href={`/jobs/${encodeURIComponent(r.id)}`} className="card card-link block p-4">
                  <b className="block text-[14.5px] leading-snug">{r.title}</b>
                  <span className="mt-1 block text-[13px] text-muted">
                    {[r.org, r.region, r.end && `${dot(r.end)} 마감`].filter(Boolean).join(" · ")}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}

      <AdSlot name="detail_bottom" tall />

      {/* 사이트 안내 띠(GuideBanner)와 바깥 자료 홍보(PromoBanner)는 공고와 관계없는 묶음이라 공고 쪽에서 뺐다(2026-11-16). */}
      <RelatedLinks items={jobsRelated()} />
    </article>
  );
}

/** 공고를 가져온 곳. 잡알리오 공고는 번호가 a 로 시작한다(lib/alioJobs). */
function sourceName(id: string): string {
  return id.startsWith("a") ? "잡알리오" : "나라일터";
}
