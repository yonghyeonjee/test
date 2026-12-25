import { NextResponse } from "next/server";
import { LAB_COLS, LAB_TABLE, type LabSrc, type LabWire } from "@/lib/adminLab";
import { isLoggedIn } from "@/lib/auth";
import { svcConfigured, svcDb } from "@/lib/svcDb";

export const dynamic = "force-dynamic";

/**
 * 관리자 분석 도구가 부르는 내려받기(2026-12-26). 고른 기간의 방문·검색 기록을 줄 단위로 준다.
 * 두 기준을 겹쳐 세는 일은 브라우저가 한다(lib/adminLab) — 여기는 "불러오기"를 누를 때만 일한다.
 * /admin 아래에 두는 이유는 /admin/stats 와 같다: 관리자 쿠키의 path 가 /admin 이다.
 *
 *   GET /admin/stats/extract?src=visit|search&from=ISO&to=ISO&after=<id>
 *   → { rows: [[UTC 초, ...LAB_COLS 순서의 값]], next: <다음 after> | null }
 *
 * 한 번에 4,000줄까지만 읽고 next 를 준다. 화면이 이어서 부른다 — 긴 기간도 응답 하나가 오래 걸리지 않고,
 * 서버가 큰 덩어리를 한꺼번에 쥐고 있지 않는다. 기록에는 사람을 가리키는 값이 없다.
 * 끝은 "빈 쪽이 나올 때"로 안다. 줄 수가 PAGE 보다 적다고 끝으로 보면, Supabase 의 한 번에 주는 줄 수 설정이
 * PAGE 보다 작을 때 앞쪽만 읽고 끝난 줄 알게 된다.
 */
const PAGE = 1000; // Supabase 가 한 번에 주는 줄 수의 위(기본값)
const PAGES = 4;

export async function GET(req: Request) {
  if (!isLoggedIn()) return NextResponse.json({ error: "로그인이 필요합니다." }, { status: 401 });
  if (!svcConfigured()) return NextResponse.json({ error: "SUPABASE_SERVICE_KEY 가 없습니다." }, { status: 503 });
  const q = new URL(req.url).searchParams;
  const src: LabSrc = q.get("src") === "search" ? "search" : "visit";
  const from = new Date(q.get("from") ?? "");
  const to = new Date(q.get("to") ?? "");
  if (Number.isNaN(from.getTime()) || Number.isNaN(to.getTime()) || from >= to)
    return NextResponse.json({ error: "기간이 올바르지 않습니다." }, { status: 400 });
  let after = Math.max(0, Math.floor(Number(q.get("after") ?? 0)) || 0);

  const cols = LAB_COLS[src];
  const db = svcDb();
  const out: LabWire[] = [];
  let more = true;
  for (let i = 0; i < PAGES && more; i++) {
    const { data, error } = await db
      .from(LAB_TABLE[src])
      .select(["id", "at", ...cols].join(","))
      .gte("at", from.toISOString())
      .lt("at", to.toISOString())
      .gt("id", after)
      .order("id", { ascending: true })
      .limit(PAGE);
    if (error) return NextResponse.json({ error: error.message }, { status: 500 });
    const rows = (data ?? []) as unknown as Record<string, string | number | null>[];
    for (const r of rows) {
      const line: LabWire = [Math.floor(new Date(String(r.at)).getTime() / 1000)];
      for (const c of cols) line.push(r[c] ?? null);
      out.push(line);
    }
    if (rows.length) after = Number(rows[rows.length - 1].id);
    more = rows.length > 0;
  }
  return NextResponse.json({ rows: out, next: more ? after : null }, { headers: { "Cache-Control": "no-store" } });
}
