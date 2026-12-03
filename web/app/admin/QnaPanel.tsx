"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { qnaDraft, qnaUpdate } from "./qnaActions";

/**
 * 질문과 답 관리(2026-12-03). 위: 자주 들어온 질문 → "초안 만들기"(Claude). 아래: 초안·공개 글 → 읽고 고쳐 "공개".
 * 공개된 글은 /qna/<slug> 로 보이고, 도우미가 같은 찾는 말에 다시 쓴다.
 */

export type QnaCand = { terms: string; question: string; c: number };
export type QnaItem = { slug: string; question: string; answer: string | null; status: "draft" | "published"; asked: number };

const REASON: Record<string, string> = { ai: "AI 답을 받지 못했습니다", exists: "이미 있는 질문입니다", auth: "다시 로그인해 주세요", input: "질문이 너무 짧습니다" };

function Cand({ c }: { c: QnaCand }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  return (
    <li className="flex items-center justify-between gap-3 text-[13px]">
      <span className="min-w-0 break-keep">{c.question} <span className="text-xs text-faint">({c.terms} · {c.c}번)</span></span>
      <span className="flex shrink-0 items-center gap-2">
        {msg && <span className="text-xs text-red-600">{msg}</span>}
        <button type="button" disabled={busy}
          className="rounded-ctl border border-line px-2.5 py-1 text-xs font-semibold hover:border-brand disabled:opacity-50"
          onClick={async () => {
            setBusy(true); setMsg("");
            const r = await qnaDraft(c.question, c.terms, c.c).catch(() => ({ ok: false, reason: "ai" }));
            setBusy(false);
            if (r.ok) router.refresh(); else setMsg(REASON[r.reason ?? ""] ?? "실패");
          }}>
          {busy ? "쓰는 중…" : "초안 만들기"}
        </button>
      </span>
    </li>
  );
}

function Item({ q }: { q: QnaItem }) {
  const router = useRouter();
  const [question, setQuestion] = useState(q.question);
  const [answer, setAnswer] = useState(q.answer ?? "");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  const save = async (status?: "draft" | "published") => {
    setBusy(true); setMsg("");
    const r = await qnaUpdate(q.slug, { question, answer, ...(status ? { status } : {}) }).catch(() => ({ ok: false, reason: "" }));
    setBusy(false);
    if (r.ok) { setMsg("저장했습니다"); router.refresh(); } else setMsg(REASON[r.reason ?? ""] ?? "실패");
  };
  const pub = q.status === "published";
  return (
    <li className="rounded-ctl border border-line p-3">
      <div className="flex flex-wrap items-center gap-2 text-xs">
        <span className={`rounded-pill px-2 py-0.5 font-semibold ${pub ? "bg-brand text-white" : "bg-surface2 text-muted"}`}>{pub ? "공개" : "초안"}</span>
        {pub && <Link href={`/qna/${encodeURIComponent(q.slug)}`} className="text-brand underline underline-offset-2" target="_blank">/qna/{q.slug}</Link>}
        <span className="text-faint">{q.asked}번 물음</span>
      </div>
      <input value={question} onChange={(e) => setQuestion(e.target.value)}
        className="mt-2 w-full rounded-ctl border border-line px-2.5 py-1.5 text-[13.5px] font-semibold" />
      <textarea value={answer} onChange={(e) => setAnswer(e.target.value)} rows={8}
        className="mt-2 w-full rounded-ctl border border-line px-2.5 py-1.5 text-[13px] leading-relaxed" />
      <div className="mt-2 flex flex-wrap items-center gap-2">
        <button type="button" disabled={busy} onClick={() => save()}
          className="rounded-ctl border border-line px-2.5 py-1 text-xs font-semibold hover:border-brand disabled:opacity-50">저장</button>
        {pub
          ? <button type="button" disabled={busy} onClick={() => save("draft")}
              className="rounded-ctl border border-line px-2.5 py-1 text-xs font-semibold hover:border-red-500 disabled:opacity-50">내리기</button>
          : <button type="button" disabled={busy} onClick={() => save("published")}
              className="rounded-ctl bg-brand px-2.5 py-1 text-xs font-semibold text-white disabled:opacity-50">읽어 봤고 공개</button>}
        {msg && <span className="text-xs text-muted">{msg}</span>}
      </div>
    </li>
  );
}

export default function QnaPanel({ cands, items }: { cands: QnaCand[]; items: QnaItem[] }) {
  return (
    <div className="grid gap-5">
      <div>
        <h3 className="text-[13px] font-bold">글로 만들 질문 <span className="font-normal text-faint">— 최근 7일 자주 물은 것 중 아직 글이 없는 것</span></h3>
        {cands.length === 0 ? <p className="mt-2 text-[13px] text-muted">없습니다.</p> : (
          <ul className="mt-2 space-y-1.5">{cands.map((c) => <Cand key={c.terms} c={c} />)}</ul>
        )}
      </div>
      <div>
        <h3 className="text-[13px] font-bold">초안·공개 글 <span className="font-normal text-faint">— AI 초안은 꼭 읽고 고친 뒤 공개하세요</span></h3>
        {items.length === 0 ? <p className="mt-2 text-[13px] text-muted">아직 없습니다.</p> : (
          <ul className="mt-2 space-y-3">{items.map((q) => <Item key={q.slug} q={q} />)}</ul>
        )}
      </div>
    </div>
  );
}
