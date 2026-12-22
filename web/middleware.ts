import { NextResponse, type NextRequest } from "next/server";
import { JOB_KEYS, JOBS_BASE, jobPath, jobPathAsGiven, parseJobPath } from "@/lib/jobRoute";

/**
 * 채용 목록 주소를 정본 하나로 모은다.
 *
 * 이 일을 왜 쪽(page.tsx) 이 아니라 미들웨어에서 하나:
 * force-dynamic 인 쪽은 응답을 흘려보내며 그린다. 그래서 그 안에서
 * redirect()·notFound() 를 불러도 이미 나간 200 을 되돌리지 못한다.
 * 실제로 /jobs/status/closed 가 404 화면을 200 으로 내보냈다 — 검색엔진이
 * 보기에는 "내용 있는 쪽"이라 없는 주소가 색인된다.
 *
 * 미들웨어는 그리기 전에 돈다. 여기서는 진짜 308 과 진짜 404 를 낼 수 있다.
 *
 * 하는 일 셋:
 *  1. 옛 주소(/jobs?region=서울&page=2) → 경로 주소로 308
 *  2. 순서가 다른 주소(/jobs/hire/국가/region/서울) → 정한 순서로 308
 *  3. 말이 안 되는 주소(/jobs/status/closed, /jobs/page/0) → 404
 */
export const config = {
  matcher: ["/jobs", "/jobs/:path*", "/jobsq", "/jobsq/:path*"],
};

/** 쪽 이름이 아니라 그 자체로 뜻이 있는 경로. 손대지 않는다. */
const PASS = new Set(["region", "org", "majors", "overseas", "search", "guide"]);

export function middleware(req: NextRequest) {
  const url = req.nextUrl;
  // 안쪽 경로(app/jobsq)는 아래에서 넘겨줄 때만 쓴다. 바깥에서 바로 오면 없는 주소다.
  if (url.pathname === "/jobsq" || url.pathname.startsWith("/jobsq/")) return notFound(req);
  const rest = url.pathname.slice(JOBS_BASE.length).replace(/^\//, "");
  const segs = rest ? rest.split("/") : [];

  // /jobs/search?q=… — 폼이 보낸 것을 경로 주소로 바꿔 준다. GET 폼은
  // 물음표로만 보낼 수 있어서, 받는 즉시 여기서 넘긴다.
  if (segs.length === 1 && segs[0] === "search") {
    return redirect308(req, fromQuery(url.searchParams));
  }

  // /jobs — 옛 주소로 들어온 것만 넘긴다.
  if (segs.length === 0) {
    const to = fromQuery(url.searchParams);
    return to === JOBS_BASE ? undefined : redirect308(req, to);
  }

  // /jobs/303444(상세) · /jobs/region(목차) · /jobs/majors … 는 그대로.
  if (segs.length === 1) return undefined;
  if (!(JOB_KEYS as readonly string[]).includes(segs[0])) {
    return PASS.has(segs[0]) ? undefined : notFound(req);
  }

  const route = parseJobPath(segs);
  if (!route) return notFound(req);

  const canonical = jobPath(route);
  if (jobPathAsGiven(segs) !== canonical) {
    return redirect308(req, canonical);
  }
  // 검색어가 붙은 목록은 캐시하지 않는 안쪽 경로에서 그린다(app/jobsq 설명 참고).
  // 쪽 안의 noindex 와 별도로 머리글에도 적는다 — 구글이 본문을 그리기 전에 읽는다.
  if (route.q) {
    const to = req.nextUrl.clone(); to.pathname = `/jobsq/${rest}`;
    const res = NextResponse.rewrite(to);
    res.headers.set("X-Robots-Tag", "noindex, follow");
    return res;
  }
  return undefined;
}

/**
 * 308 은 브라우저가 따라갈 공개 주소로 보낸다. 프록시(Caddy) 뒤에서 req.url 은
 * localhost:3000 이라 new URL(path, req.url) 로 만들면 브라우저를 localhost 로 보내 버린다.
 * 상대 Location 은 NextResponse 가 "Invalid URL" 로 거부하므로, 프록시가 넘겨 준
 * X-Forwarded-Host(없으면 Host)·X-Forwarded-Proto 로 절대 주소를 만든다.
 */
function redirect308(req: NextRequest, path: string) {
  const host = req.headers.get("x-forwarded-host") ?? req.headers.get("host") ?? req.nextUrl.host;
  const proto = req.headers.get("x-forwarded-proto") ?? (host.startsWith("localhost") || host.startsWith("127.") ? "http" : "https");
  return NextResponse.redirect(new URL(path, `${proto}://${host}`), 308);
}

const one = (v: string | null) => v?.trim() || undefined;
/** 거르기 창의 체크 상자는 같은 이름으로 여럿 온다(?field=행정·사무&field=전산·IT). 쉼표로 잇는다. */
const many = (q: URLSearchParams, k: string) => q.getAll(k).flatMap((v) => v.split(",")).map((v) => v.trim()).filter(Boolean).join(",") || undefined;

/** 옛 ?key=value 주소와 거르기 창이 보낸 것을 경로 주소로. */
function fromQuery(q: URLSearchParams) {
  const page = Number(one(q.get("page")) ?? 1);
  return jobPath({
    org: one(q.get("org")),
    region: one(q.get("region")),
    hire: many(q, "hire"),
    type: many(q, "type"),
    grade: many(q, "grade"),
    field: many(q, "field"),
    kind: one(q.get("kind")) === "result" ? "result" : undefined,
    open: one(q.get("open")) === "1",
    sort: one(q.get("sort")) === "new" ? "new" : undefined,
    q: one(q.get("q")),
    page: Number.isInteger(page) && page > 1 ? page : 1,
  });
}

/**
 * 없는 주소라고 답한다.
 *
 * 미들웨어는 화면을 그릴 수 없으니, 어느 쪽에도 걸리지 않는 주소로 넘겨
 * Next 가 제 404 화면을 제 응답 코드로 내보내게 한다. 빈 404 를 그냥
 * 돌려주면 사람에게는 흰 화면만 남는다.
 */
function notFound(req: NextRequest) {
  const nf = req.nextUrl.clone(); nf.pathname = "/_jobs-not-found"; nf.search = "";
  return NextResponse.rewrite(nf, { status: 404 });
}
