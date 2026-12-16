import JobsIndexPage, { jobsIndexMetadata } from "@/components/JobsIndexPage";
import { peekJobRoute } from "@/lib/jobRoute";

/**
 * 검색어가 붙은 채용 목록(/jobs/…/q/…)을 그리는 안쪽 경로. 미들웨어가 이리로 넘긴다(주소창은 그대로).
 *
 * 2026-12-16 구글이 robots.txt 로 막아 둔 검색어 쪽을 링크만 보고 검색 결과에 올리고 있었다(설명 없이 뜨는 꼴).
 * 쪽에는 원래 noindex 가 붙어 있지만, 막아 두면 구글이 그 표시를 읽지 못해 색인에서 빼지 못한다. 그래서 Googlebot 에게만 연다.
 * 열면 쪽마다 ISR 캐시가 디스크에 쌓인다(2026-10-09 12시간에 3.3GB). 그래서 이 경로는 저장하지 않고 매번 그린다.
 * 직접 /jobsq/… 로 들어온 것은 미들웨어가 404 로 돌린다.
 */
export const dynamic = "force-dynamic";
export const fetchCache = "default-no-store";

type P = { params: { seg: string[] } };
export const generateMetadata = ({ params }: P) => jobsIndexMetadata(peekJobRoute([], params.seg));
export default ({ params }: P) => <JobsIndexPage seg={params.seg} />;
