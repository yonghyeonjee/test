import { NextResponse } from "next/server";
import { claimCover, coverConfigured, generateCover, readCover } from "@/lib/coverLetter";
import { roleByKey } from "@/lib/jobRole";
import { allow, ipOf } from "@/lib/rateLimit";
import { svcConfigured } from "@/lib/svcDb";

/**
 * 직무별 자기소개서 예시(2026-12-01, lib/coverLetter).
 *   GET ?role=<직무 열쇠>
 *     ready   → { status: "ready", body }
 *     없음·실패·멈춤 → 만들기를 맡아 뒤에서 시작하고 { status: "pending" }. 화면이 몇 초마다 다시 묻는다.
 *     만드는 중 → { status: "pending" }
 * 만드는 데 수십 초가 걸려 요청 안에서 기다리지 않는다(사이트 앞단 CloudFront 가 30초에 끊는다).
 * 서버(Lightsail)는 계속 떠 있는 Node 라 응답을 보낸 뒤에도 만들기가 이어진다.
 */
export const dynamic = "force-dynamic";
const HEAD = { "Cache-Control": "no-store", "X-Robots-Tag": "noindex" };

export async function GET(req: Request) {
  const role = roleByKey(new URL(req.url).searchParams.get("role") ?? "");
  if (!role) return NextResponse.json({ status: "error", error: "모르는 직무입니다." }, { status: 400, headers: HEAD });
  if (!svcConfigured()) return NextResponse.json({ status: "unavailable" }, { headers: HEAD });
  if (!allow(`cover:${ipOf(req)}`, 40)) return NextResponse.json({ status: "error", error: "잠시 뒤 다시 눌러 주세요." }, { status: 429, headers: HEAD });

  let row;
  try { row = await readCover(role.key); } catch {
    return NextResponse.json({ status: "error", error: "지금은 불러오지 못했습니다." }, { status: 502, headers: HEAD });
  }
  if (row?.status === "ready" && row.body) return NextResponse.json({ status: "ready", role: role.name, body: row.body }, { headers: HEAD });
  if (!coverConfigured()) return NextResponse.json({ status: "unavailable" }, { headers: HEAD });

  // 새로 만들기를 맡는 것은 한 사람이 분에 몇 번만(만들기마다 비용이 든다).
  if (allow(`cover-gen:${ipOf(req)}`, 5) && (await claimCover(role, row))) void generateCover(role);
  return NextResponse.json({ status: "pending", role: role.name }, { headers: HEAD });
}
