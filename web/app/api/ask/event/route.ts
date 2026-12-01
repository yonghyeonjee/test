import { NextResponse } from "next/server";
import { isBot } from "@/lib/bot";
import { convOf, logQuestion } from "@/lib/helperAi";
import { HELPER_FAQ } from "@/lib/helperFaq";
import { allow, ipOf } from "@/lib/rateLimit";

export const dynamic = "force-dynamic";

/**
 * 도우미 이용 기록(2026-12-01, sql/024). 창을 연 것(open)과 첫 화면의 질문 단추를 누른 것(chip).
 * 단추는 답을 화면이 갖고 있어 /api/ask 를 부르지 않으므로 여기로 따로 알린다. 사람·기기를 가리키는 값은 적지 않는다.
 */
export async function POST(req: Request) {
  if (isBot(req.headers.get("user-agent")) || !req.headers.get("accept-language")) return NextResponse.json({ ok: true });
  if (!allow(`ask-ev:${ipOf(req)}`, 30)) return NextResponse.json({ ok: false }, { status: 429 });
  let b: Record<string, unknown>;
  try { b = await req.json(); } catch { return NextResponse.json({ ok: false }, { status: 400 }); }
  const conv = convOf(typeof b.c === "string" ? b.c : null);
  if (!conv) return NextResponse.json({ ok: false }, { status: 400 });
  if (b.t === "open") logQuestion({ question: null, kind: "open", conv });
  else if (b.t === "chip") {
    const f = HELPER_FAQ.find((x) => x.id === b.id);
    if (!f) return NextResponse.json({ ok: false }, { status: 400 });
    logQuestion({ question: f.q, kind: "chip", answer: f.id, conv });
  } else return NextResponse.json({ ok: false }, { status: 400 });
  return NextResponse.json({ ok: true });
}
