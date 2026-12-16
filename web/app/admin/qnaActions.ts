"use server";

import { revalidatePath } from "next/cache";
import { isLoggedIn } from "@/lib/auth";
import { draftAnswer, saveDraft, updateQna } from "@/lib/qnaAi";

/**
 * 질문과 답 관리(2026-12-03, sql/025). 관리자 화면의 단추가 부르는 서버 액션 — 관리자 로그인만.
 * (API 경로 대신 서버 액션을 쓴다: 관리자 쿠키가 /admin 으로만 오가도록 다른 관리 기능과 같은 길을 탄다.)
 */

export type QnaResult = { ok: boolean; reason?: string };

export async function qnaDraft(question: string, terms: string, asked: number): Promise<QnaResult> {
  if (!isLoggedIn()) return { ok: false, reason: "auth" };
  const q = String(question ?? "").trim().slice(0, 120);
  const t = String(terms ?? "").trim().slice(0, 60);
  if (q.length < 2 || t.length < 2) return { ok: false, reason: "input" };
  const answer = await draftAnswer(q, t);
  if (!answer) return { ok: false, reason: "ai" };
  const r = await saveDraft(q, t, answer, Math.max(1, Math.floor(Number(asked) || 1)));
  if (r.ok) revalidatePath("/admin");
  return r.ok ? { ok: true } : { ok: false, reason: r.reason };
}

export async function qnaUpdate(slug: string, patch: { question?: string; answer?: string; status?: "draft" | "published" }): Promise<QnaResult> {
  if (!isLoggedIn()) return { ok: false, reason: "auth" };
  const p: { question?: string; answer?: string; status?: "draft" | "published" } = {};
  if (typeof patch?.question === "string" && patch.question.trim().length >= 2) p.question = patch.question.trim().slice(0, 120);
  if (typeof patch?.answer === "string" && patch.answer.trim().length >= 10) p.answer = patch.answer.trim().slice(0, 6000);
  if (patch?.status === "draft" || patch?.status === "published") p.status = patch.status;
  if (!slug || !Object.keys(p).length) return { ok: false, reason: "input" };
  const ok = await updateQna(String(slug), p);
  if (ok) {
    revalidatePath("/admin");
    revalidatePath("/qna");
    // 한글 주소는 인코딩 여부에 따라 경로가 둘로 보일 수 있어, 상세 쪽은 틀(route) 단위로 통째로 다시 만든다.
    revalidatePath("/qna/[slug]", "page");
  }
  return { ok };
}
