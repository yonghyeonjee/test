import { NextResponse } from "next/server";
import { claimCover, coverConfigured, failCover, generateCover, readCover, takeDailySlot } from "@/lib/coverLetter";
import { detectRole, stageOf } from "@/lib/jobRole";
import { getJobSummary } from "@/lib/jobSummary";
import { getJob } from "@/lib/pubJobs";
import { allow, ipOf } from "@/lib/rateLimit";
import { svcConfigured } from "@/lib/svcDb";

/**
 * 기관·직무별 자기소개서 예시(2026-12-01, lib/coverLetter).
 *   GET ?job=<공고 번호>
 *     기관·직무는 서버가 공고에서 읽는다(바깥에서 기관 이름을 받지 않는다).
 *     ready   → { status: "ready", body }
 *     없음·실패·멈춤 → 만들기를 맡아 뒤에서 시작하고 { status: "pending" }. 화면이 몇 초마다 다시 묻는다.
 *     만드는 중 → { status: "pending" }
 * 만드는 데 1~2분이 걸려 요청 안에서 기다리지 않는다(사이트 앞단 CloudFront 가 30초에 끊는다).
 * 서버(Lightsail)는 계속 떠 있는 Node 라 응답을 보낸 뒤에도 만들기가 이어진다.
 */
export const dynamic = "force-dynamic";
const HEAD = { "Cache-Control": "no-store", "X-Robots-Tag": "noindex" };
const err = (status: number, error: string) => NextResponse.json({ status: "error", error }, { status, headers: HEAD });

export async function GET(req: Request) {
  const id = (new URL(req.url).searchParams.get("job") ?? "").trim();
  if (!/^[A-Za-z0-9_-]{1,40}$/.test(id)) return err(400, "공고 번호가 올바르지 않습니다.");
  if (!svcConfigured()) return NextResponse.json({ status: "unavailable" }, { headers: HEAD });
  if (!allow(`cover:${ipOf(req)}`, 40)) return err(429, "잠시 뒤 다시 눌러 주세요.");

  const job = await getJob(id).catch(() => null);
  if (!job) return err(404, "공고를 찾지 못했습니다.");
  const role = detectRole(job.title, job.org);
  const stage = stageOf(job.title);
  if (!role || stage === "final" || stage === "interview") return err(400, "이 공고에는 예시가 없습니다.");
  const org = job.org ?? "";

  let row;
  try { row = await readCover(role.key, org); } catch { return err(502, "지금은 불러오지 못했습니다."); }
  if (row?.status === "ready" && row.body) return NextResponse.json({ status: "ready", body: row.body }, { headers: HEAD });
  if (!coverConfigured()) return NextResponse.json({ status: "unavailable" }, { headers: HEAD });

  // 새로 만들기를 맡는 것은 한 사람이 분에 몇 번만, 사이트 전체로 하루 몇 편까지만(만들기마다 비용이 든다).
  if (!row || row.status !== "pending") {
    if (!allow(`cover-gen:${ipOf(req)}`, 3)) return err(429, "잠시 뒤 다시 눌러 주세요.");
    if (await claimCover(role, org, job.id, row)) {
      if (!takeDailySlot()) {
        await failCover(role.key, org, "하루 한도에 닿음");
        return NextResponse.json({ status: "busy" }, { headers: HEAD });
      }
      const sum = await getJobSummary(job.id);
      void generateCover(role, job, sum?.summary ?? null);
    }
  }
  return NextResponse.json({ status: "pending" }, { headers: HEAD });
}
