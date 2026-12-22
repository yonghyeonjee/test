import { DEFAULT_SEO, getSiteConfig } from "@/lib/settings";

/**
 * robots.txt 를 직접 쓴다.
 *
 * 예전에는 Next 의 MetadataRoute.Robots 로 만들었는데, 그 방식은 규칙만
 * 내보내고 주석 줄을 넣을 수가 없다. 다음(Daum) 웹마스터도구는 소유 확인을
 * meta 가 아니라 robots.txt 안의 주석 한 줄로 받는다. 그래서 직접 쓴다.
 *
 * 값은 관리자 SEO 설정에서 바꾼다 — 코드를 고치러 오지 않아도 되게.
 */
export const revalidate = 3600;

const SITE = process.env.NEXT_PUBLIC_SITE_URL || "https://jiwon.knowhow-it.com";

/**
 * 색인할 쪽이 아닌 경로. 검색 결과·지도 조회는 조합이 무한해 긁게 두면 서버만 먹는다.
 * 채용 목록의 검색어 조합(/jobs/…/q/…)은 원래 noindex 인데도 봇이 긁어, 쪽마다 서버 디스크에 저장돼
 * 배포 폴더가 12시간 만에 3.3GB 가 됐다(2026-10-09). 긁는 것 자체를 막는다. 별표(*)는 구글·빙·퍼플렉시티가 따른다.
 */
const HIDDEN = ["/admin", "/account", "/saved", "/api/", "/search", "/find", "/jobs/q/", "/jobs/*/q/"];

/** 검색어 조합 목록. 공통 규칙은 막고, Googlebot 에게만 연다(아래 GOOGLE). */
const QUERY = ["/jobs/q/", "/jobs/*/q/"];

/**
 * 2026-12-16 Googlebot 에게는 검색어 조합(/jobs/…/q/…)을 연다.
 * 막아 둔 사이 구글이 이 주소들을 링크만 보고 검색 결과에 올렸다(12월 구글 유입의 상당수가 이 주소). 쪽에는 noindex 가
 * 있지만 robots.txt 로 막으면 구글이 그 표시를 읽지 못해 빼지 못한다. 열어 두면 읽고 색인에서 뺀다.
 * 디스크가 차던 일(10-09)은 이 쪽들을 캐시하지 않는 경로로 그려 막는다(app/jobsq). Caddy 도 Googlebot 만 통과시킨다.
 * robots.txt 는 봇에 맞는 무리 하나만 따르므로 나머지 숨김 경로를 같이 적는다.
 */
const GOOGLE = ["Googlebot"];

/**
 * 통째로 막는 봇. 손님을 보내지 않으면서 쪽을 긁어 가는 것들 — SEO 업체 크롤러(Ahrefs·Semrush·MJ12 등)와
 * 접속 기록으로 서버를 실제로 흔든 수집기.
 *
 * 2026-12-16 AI 수집기(GPTBot·ClaudeBot·CCBot 등)는 사용자 결정으로 막지 않는다(GEO — AI 답변에 우리 쪽이 쓰이게).
 * 아래 AI_BOTS 로 옮겼다. 검색엔진(Googlebot·Yeti·Daum·bingbot)과 AdSense(Mediapartners-Google)는 건드리지 않는다.
 * robots.txt 는 지키는 봇에게만 듣는다. 안 지키는 스캐너는 Caddy 에서 따로 막아야 한다.
 */
const BLOCKED = [
  "ImagesiftBot",
  "AhrefsBot", "SemrushBot", "MJ12bot", "DotBot", "DataForSeoBot", "BLEXBot", "serpstatbot", "Barkrowler", "ZoominfoBot",
  // Meta AI 검색 수집기. 2026-10-14 접속 기록: IP 96개로 나눠 초당 2건, 공통 규칙이 막은 /jobs/…/q/ 까지 긁어
  // Supabase 요청이 평소의 15배가 됐다. 지난 30일 Meta 쪽에서 온 손님은 0명. Caddy 도 403 으로 막는다.
  "meta-webindexer",
  // reflection.ai 수집기. 2026-10-15 접속 기록: IP 80개로 13시간에 737건. 손님을 보내는 검색 서비스가 아니다(사용자 결정으로 막음).
  "Reflectionbot",
];

/**
 * AI 검색·답변 봇과 AI 수집기. 쪽은 읽게 두되, 공유 그림(/og)과 공통 숨김 경로는 막는다.
 * 2026-10-09 PerplexityBot 이 쪽마다 /og 그림을 그려 가 Next 프로세스 CPU 가 평소 7배, 메모리가 553MB 까지 올랐다.
 * 그림 그리기(글꼴 내려받기·렌더링)는 힙 밖 메모리를 써서 힙 상한(384MB)으로 묶이지 않는다.
 * 2026-12-16 학습·색인용 AI 수집기도 여기로 옮겼다(GEO). Caddy 의 @badbot·@restbot·@ogbot 목록과 같이 고친다.
 */
const AI_BOTS = [
  // 답변에 출처로 달아 손님을 보내는 봇(2026-10-08부터 열어 둠)
  "PerplexityBot", "OAI-SearchBot", "ChatGPT-User", "Google-Extended", "Claude-SearchBot", "Claude-User", "Claude-Web",
  // 모델 학습·지식 수집기(2026-12-16 엶)
  "GPTBot", "ClaudeBot", "anthropic-ai", "CCBot", "Applebot-Extended", "meta-externalagent", "FacebookBot", "cohere-ai",
  "YouBot", "Amazonbot", "Bytespider", "PetalBot", "Diffbot", "Timpibot", "Omgilibot",
];

export async function GET() {
  // DB 를 못 읽어도 확인 줄은 나가야 한다. 사라지면 소유 확인이 풀린다.
  const { seo } = await getSiteConfig().catch(() => ({ seo: DEFAULT_SEO }));
  const daum = (seo.daum ?? "").trim();

  const lines = [
    ...(daum ? [daum.startsWith("#") ? daum : `#DaumWebMasterTool:${daum}`] : []),
    // 검색엔진과 광고(AdSense) 봇은 들어온다. 관리자·계정·API·검색 결과·지도 조회 같은 "쪽이 아닌 것"만 막는다.
    "User-agent: *",
    ...(seo.index ? ["Allow: /", ...HIDDEN.map((p) => `Disallow: ${p}`)] : ["Disallow: /"]),
    "",
    ...(seo.index ? GOOGLE.flatMap((ua) => [`User-agent: ${ua}`, "Allow: /", ...HIDDEN.filter((p) => !QUERY.includes(p)).map((p) => `Disallow: ${p}`), ""]) : []),
    ...(seo.index ? AI_BOTS.flatMap((ua) => [`User-agent: ${ua}`, "Allow: /", ...[...HIDDEN, "/og"].map((p) => `Disallow: ${p}`), ""]) : []),
    // 글을 긁어 가기만 하고 손님을 보내지 않는 봇. SEO 업체 크롤러와 서버를 흔든 수집기.
    ...BLOCKED.flatMap((ua) => [`User-agent: ${ua}`, "Disallow: /", ""]),
    `Sitemap: ${SITE}/sitemap.xml`,
    "",
  ];

  return new Response(lines.join("\n"), {
    headers: { "Content-Type": "text/plain; charset=utf-8" },
  });
}
