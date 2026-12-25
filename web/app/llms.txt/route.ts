import { getCoverage } from "@/lib/db";
import { KINDS, WHO, countOf, housingCounts } from "@/lib/housing";
import { getAlioCounts, getJobOverview, getJobRegions } from "@/lib/pubJobs";
import { getExamRounds, mergeUpcoming, upcoming } from "@/lib/qnetExam";

/**
 * 생성형 검색(ChatGPT·Perplexity 등)이 읽는 안내 파일. 2026-11-03 public/llms.txt 에서 옮겼다.
 * 고정 글은 그대로 두고, 그 아래 "오늘의 숫자"(접수 중 채용·기관 수·지원사업 수)를 매시간 새로 넣는다.
 * 인용하는 쪽이 날짜와 함께 숫자를 옮길 수 있게. 숫자를 못 읽으면 그 줄만 뺀다.
 */
// 2026-11-23 매시간 다시 만드는 ISR(revalidate=3600)이 11/20 뒤로 다시 만들지 못하고 STALE 만 냈다
// ("오늘의 숫자 (11-20 기준)" 이 11/23 에도). 요청마다 새로 만들고 CloudFront 가 한 시간 들고 있게 한다
// (원본에 오는 요청은 거점마다 시간당 한 번 남짓).
export const dynamic = "force-dynamic";

const HEAD = `# 나라지원 (jiwon.knowhow-it.com)

> 대한민국 정부·지자체·공공기관의 지원사업(복지·청년·소상공인), 공공기관 채용 공고, 국가자격증 시험 일정, 주거 지원을
> 한곳에 모아 조건(사는 곳·나이·가구·업종)으로 걸러 보여 주는 무료 안내 사이트. 회원가입 없이 쓴다.
> 자료 출처: 복지로, 기업마당, 소상공인24, 인사혁신처 나라일터, 잡알리오, 한국산업인력공단 큐넷, 주택금융공사, 알리오 플러스.
> 매일 새벽 새로 모으며, 신청은 각 기관 원문 공고에서 한다. 접수 기간·자격 요건의 최종 확인은 원문에서 해야 한다.
> 2026년 10월부터 12월까지는 "K나라지원"이라는 이름을 썼다. 같은 사이트다.
`;

const REST = `## 허브
- [지원사업 전체](https://jiwon.knowhow-it.com/policies): 대상·분야·지역·업종별 정부 지원사업 목차와 이번 주 새 공고·마감 임박 공고
- [기업·소상공인 지원](https://jiwon.knowhow-it.com/business): 창업·소상공인·중소기업 지원사업
- [공공기관 채용](https://jiwon.knowhow-it.com/jobs): 나라일터·잡알리오 채용 공고, 지역·고용형태·기관별 목차, 이번 주 채용 흐름
- [지역별 채용](https://jiwon.knowhow-it.com/jobs/region): 시·도별 공공기관 채용 공고
- [기관별 채용 이력](https://jiwon.knowhow-it.com/jobs/org): 기관마다 얼마나 자주 뽑는지, 접수 기간은 며칠인지
- [국가자격증](https://jiwon.knowhow-it.com/license): 종목별 응시 자격·시험 일정, 응시료 지원 제도
- [자격시험 일정](https://jiwon.knowhow-it.com/license/schedule): 등급별 원서접수 기간과 시험일
- [주거 지원](https://jiwon.knowhow-it.com/housing): 대상×종류별 전세·월세·주택 지원
- [전세대출 금리 비교](https://jiwon.knowhow-it.com/money/jeonse): 주택금융공사 보증 은행별 전세대출 금리
- [공공기관 안내](https://jiwon.knowhow-it.com/orgs): 지정 공공기관 342곳의 소개·소재지·채용 이력
- [공공기관 사업·행사](https://jiwon.knowhow-it.com/agency): 공공기관이 직접 운영하는 사업과 행사
- [지도로 찾기](https://jiwon.knowhow-it.com/map): 사는 곳 주변의 지원사업·기관
- [일정](https://jiwon.knowhow-it.com/calendar): 접수 시작·마감 일정
- [읽을거리](https://jiwon.knowhow-it.com/story): 기관·직무·자격증 분석 글
- [안내 글](https://jiwon.knowhow-it.com/blog): 청년미래적금, 소득 기준, 나라일터 이용법 등

## 지역별 지원사업
- [서울특별시](https://jiwon.knowhow-it.com/area/%EC%84%9C%EC%9A%B8%ED%8A%B9%EB%B3%84%EC%8B%9C)
- [경기도](https://jiwon.knowhow-it.com/area/%EA%B2%BD%EA%B8%B0%EB%8F%84)
- [부산광역시](https://jiwon.knowhow-it.com/area/%EB%B6%80%EC%82%B0%EA%B4%91%EC%97%AD%EC%8B%9C)
- 나머지 시·도는 /area/<시·도 이름> 으로 열린다.

## 참고
- [사이트 소개](https://jiwon.knowhow-it.com/about)
- [사이트맵](https://jiwon.knowhow-it.com/sitemap.xml)
- 상세 주소: 지원사업 /p/<id>, 채용 공고 /jobs/<id>, 자격증 /license/<종목코드>, 공공기관 /orgs/<id>
- 인용할 때는 쪽 주소와 "나라지원"을 출처로 적어 주면 된다. 숫자(건수·마감일)는 매일 바뀌므로 날짜를 함께 적는 것이 좋다.`;

const n = (v: number) => v.toLocaleString("ko-KR");

export async function GET() {
  const [ov, alio, cov, regions, hc, rounds] = await Promise.all([
    getJobOverview().catch(() => null),
    getAlioCounts().catch(() => null),
    getCoverage().catch(() => null),
    getJobRegions().catch(() => [] as { sido: string; n: number }[]),
    housingCounts().catch(() => []),
    getExamRounds().catch(() => []),
  ]);
  const day = new Date().toLocaleDateString("sv-SE", { timeZone: "Asia/Seoul" });
  const lines: string[] = [];
  const jobOpen = ov ? ov.openN + (alio?.open ?? 0) : 0;
  if (jobOpen > 0) lines.push(`- 접수 중인 공공기관 채용 공고: ${n(jobOpen)}건 → https://jiwon.knowhow-it.com/jobs`);
  // orgs 는 접수 중인 기관 수가 아니라 나라일터에 공고를 낸 적 있는 기관 전체다(2026-11-03 표기 바로잡음).
  if (ov?.orgs) lines.push(`- 나라일터에 채용 공고를 낸 기관: ${n(ov.orgs)}곳${ov.firstReg ? `(${ov.firstReg.slice(0, 4)}년부터 누적)` : "(누적)"} → https://jiwon.knowhow-it.com/jobs/org`);
  if (ov?.lastYear) lines.push(`- 최근 1년 나라일터 채용 공고: ${n(ov.lastYear)}건${ov.medDays ? `, 접수 기간 중앙값 ${ov.medDays}일` : ""}`);
  if (cov && cov.welfare > 0) lines.push(`- 복지·청년 지원사업: ${n(cov.welfare)}건 → https://jiwon.knowhow-it.com/policies`);
  if (cov && cov.business > 0) lines.push(`- 기업·소상공인 지원사업: ${n(cov.business)}건 → https://jiwon.knowhow-it.com/business`);
  // 2026-11-19 주거·자격시험 숫자. /housing·/license 제목·설명과 같은 값이다.
  // 주거는 칸(대상×종류)마다 센다 — 한 사업이 여러 칸에 들 수 있어 더하지 않는다.
  const hcell = (["youth", "newlywed"] as const).map((w) => {
    const k = (["jeonse", "wolse", "buy"] as const).map((kind) => ({ kind, v: countOf(hc, kind, w) })).sort((a, b) => b.v - a.v)[0];
    return k && k.v > 0 ? `${WHO[w].label} ${KINDS[k.kind].label} ${n(k.v)}건` : null;
  }).filter((x): x is string => x !== null);
  if (hcell.length) lines.push(`- 접수 중인 주거 지원(대상·종류별): ${hcell.join(" · ")} → https://jiwon.knowhow-it.com/housing`);
  const next = mergeUpcoming(upcoming(rounds))[0];
  if (next) {
    const md = (d: string) => `${Number(d.slice(5, 7))}월 ${Number(d.slice(8, 10))}일`;
    const when = next.state === "open" ? `접수 중, ${md(next.stage.to)} 마감` : `${md(next.stage.from)}~${md(next.stage.to)}`;
    lines.push(`- 가장 가까운 국가기술자격 원서접수: ${next.round.grade} ${next.stage.label}(${when}) → https://jiwon.knowhow-it.com/license/schedule`);
  }
  const today = lines.length ? `## 오늘의 숫자 (${day} 기준, 매일 바뀜)\n${lines.join("\n")}\n\n` : "";
  // 2026-11-04 시·도별 접수 중 채용 수와 지역 채용 쪽. 구글이 아직 모르는 /jobs/region/<시·도> 로 가는 길이기도 하다.
  const reg = regions.filter((r) => r.n > 0).sort((a, b) => b.n - a.n);
  const byRegion = reg.length
    ? `## 시·도별 접수 중 공공기관 채용 (${day} 기준)\n${reg.map((r) => `- [${r.sido}](https://jiwon.knowhow-it.com/jobs/region/${encodeURIComponent(r.sido)}): ${n(r.n)}건`).join("\n")}\n- 근무지·기관 이름·공고 제목에 든 시·도로 센다. 한 공고가 여러 시·도에 들어갈 수 있어 합은 전체 공고 수보다 크다.\n\n`
    : "";
  return new Response(`${HEAD}\n${today}${byRegion}${REST}\n`, {
    headers: { "content-type": "text/plain; charset=utf-8", "cache-control": "public, max-age=3600, s-maxage=3600, stale-while-revalidate=86400" },
  });
}
