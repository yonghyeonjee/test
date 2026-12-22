"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { HELPER_CHIPS, HELPER_FAQ, type HelperLink } from "@/lib/helperFaq";

/**
 * 응답 도우미(2026-11-27). 오른쪽 아래 단추를 누르면 채팅 창이 열린다.
 *
 * 자주 묻는 질문은 정해진 답으로 바로 답하고, 그 밖에 적은 말은 군말을 떼고 사이트 검색으로 찾아
 * 공고 제목과 주소를 돌려준다(app/api/ask). 글을 지어내는 AI 가 아니다 — 공고의 자격·금액은 원문이 맞다.
 * 닫혀 있을 때는 단추 하나만 그린다. 대화는 창을 닫아도 그 화면에 있는 동안 남는다.
 */

type Item = { href: string; title: string; sub: string };
type Sec = { key: string; label: string; total: number; href: string; items: Item[] };
type Msg =
  | { role: "user"; text: string }
  | { role: "bot"; lines: string[]; links?: HelperLink[]; sections?: Sec[]; chips?: boolean; wait?: boolean };

type Ask =
  | { kind: "faq"; faq: string }
  | { kind: "search"; terms: string; bits: string[]; sections: Sec[]; more: string; answer?: string | null; qna?: HelperLink | null }
  | { kind: "none"; terms: string; bits: string[]; more: string; faq: string | null; answer?: string | null; qna?: HelperLink | null }
  | { kind: "error"; terms: string; more: string }
  | { kind: "empty" };

const faqMsg = (id: string): Msg | null => {
  const f = HELPER_FAQ.find((x) => x.id === id);
  return f ? { role: "bot", lines: f.a, links: f.links } : null;
};

/** Claude 가 쓴 답(있으면). 문단마다 한 줄로. */
const aiLines = (s?: string | null) => (s ?? "").split(/\n+/).map((x) => x.trim()).filter(Boolean);

function toMsg(a: Ask): Msg {
  if (a.kind === "faq") return faqMsg(a.faq) ?? { role: "bot", lines: ["답을 찾지 못했습니다."], chips: true };
  if (a.kind === "search") {
    const n = a.sections.reduce((s, x) => s + x.total, 0);
    const cond = a.bits.length ? ` (${a.bits.join(" · ")})` : "";
    const ai = aiLines(a.answer);
    return {
      role: "bot",
      lines: ai.length
        ? [...ai, `‘${a.terms}’${cond}로 찾은 ${n.toLocaleString("ko-KR")}건 가운데 앞의 것입니다.`]
        : [`‘${a.terms}’${cond}로 찾았습니다. 모두 ${n.toLocaleString("ko-KR")}건 가운데 앞의 것만 보여 드립니다.`,
           "자격과 금액, 접수 방법은 공고 원문에서 확인하세요."],
      sections: a.sections, links: [...(a.qna ? [a.qna] : []), { href: a.more, label: "검색 결과 전체 보기" }],
    };
  }
  if (a.kind === "none") {
    const ai = aiLines(a.answer);
    if (ai.length) {
      return { role: "bot", lines: ai,
               links: [...(a.qna ? [a.qna] : []), { href: a.more, label: "통합 검색에서 다시 찾기" }, { href: "/jobs", label: "채용 공고 전체" }, { href: "/policies", label: "전체 정책" }] };
    }
    const f = a.faq ? faqMsg(a.faq) : null;
    if (f && f.role === "bot") return { ...f, lines: [`‘${a.terms}’에 맞는 공고는 찾지 못했습니다.`, ...f.lines] };
    return {
      role: "bot",
      lines: [`‘${a.terms}’에 맞는 공고를 찾지 못했습니다.`, "낱말을 줄여서 다시 적어 보세요. 예: 간호사, 수원 공무직, 청년 월세"],
      links: [{ href: a.more, label: "통합 검색에서 다시 찾기" }, { href: "/jobs", label: "채용 공고 전체" }, { href: "/policies", label: "전체 정책" }],
    };
  }
  if (a.kind === "error") {
    return { role: "bot", lines: ["지금은 찾지 못했습니다. 잠시 뒤 다시 물어보시거나 통합 검색을 써 주세요."],
             links: [{ href: a.more, label: "통합 검색으로 가기" }] };
  }
  return { role: "bot", lines: ["찾는 직무·기관·지역이나 지원금 이름을 적어 주세요. 예: 간호사 채용, 수원 29세 월세, 정보처리기사"], chips: true };
}

/**
 * inline: AI 정책 도우미 쪽(/ai-helper, 2026-12-02)에 본문으로 놓는 꼴. 늘 열려 있고 닫기 단추가 없다.
 * 떠 있는 꼴은 그 쪽에서는 그리지 않는다(같은 것이 둘).
 */
export default function Helper({ inline = false }: { inline?: boolean }) {
  const path = usePathname();
  const [opened, setOpened] = useState(false);
  const open = inline || opened;
  const setOpen = (v: boolean) => { if (!inline) setOpened(v); };
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  // 대화 번호(sql/024). 이 탭에서 처음 열 때 만들고 브라우저에 남기지 않는다 — 이용 횟수만 세고 사람은 가리키지 않는다.
  const conv = useRef("");
  const cid = () => (conv.current ||= Math.random().toString(36).slice(2, 12).padEnd(10, "0"));
  const note = (body: Record<string, string>) => {
    try {
      void fetch("/api/ask/event", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ c: cid(), ...body }), keepalive: true }).catch(() => {});
    } catch { /* 기록 실패는 무시 */ }
  };

  // 바로가기 메뉴(FloatingMenu)가 펼쳐진 동안은 단추를 숨긴다 — 펼친 갈래 줄과 겹친다.
  const [menuOpen, setMenuOpen] = useState(false);
  useEffect(() => {
    const on = (e: Event) => setMenuOpen(Boolean((e as CustomEvent).detail));
    window.addEventListener("fmenu", on);
    return () => window.removeEventListener("fmenu", on);
  }, []);

  useEffect(() => {
    // 쪽에 놓인 꼴은 쪽을 연 것만으로 "열었다"고 세지 않는다(질문하면 그때 /api/ask 가 센다).
    if (open && !inline) note({ t: "open" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [open]);
  // 새 답의 첫 줄이 보이게. 끝으로 내리면 긴 답(공고 목록)은 앞머리가 위로 넘어가 버린다.
  // 창 안만 굴린다 — scrollIntoView 는 쪽 전체까지 굴려, 쪽에 놓인 꼴(/ai-helper)에서는 답 첫머리가
  // 붙어 따라오는 머리말 밑으로 숨었다(2026-12-02). 쪽에 놓인 꼴은 창 전체가 화면에 들어오게 따로 맞춘다.
  useEffect(() => {
    const last = end.current?.previousElementSibling?.lastElementChild as HTMLElement | null | undefined;
    const box = end.current?.parentElement;
    if (!last || !box || !msgs.length) return;
    box.scrollTop = last.offsetTop - 12;   // box 가 relative 라 offsetTop 은 창 안 위치(쪽 배율과 상관없다)
    if (inline) box.closest("section")?.scrollIntoView({ block: "start", behavior: "smooth" });
  }, [msgs, open, inline]);

  const push = (m: Msg) => setMsgs((xs) => [...xs.filter((x) => !(x.role === "bot" && x.wait)), m]);

  const pick = (id: string, q: string) => {
    setMsgs((xs) => [...xs, { role: "user", text: q }]);
    note({ t: "chip", id });
    const m = faqMsg(id);
    if (m) push(m);
  };

  const ask = async (raw: string) => {
    const q = raw.trim().slice(0, 80);
    if (!q || busy) return;
    setText("");
    setBusy(true);
    setMsgs((xs) => [...xs, { role: "user", text: q }, { role: "bot", lines: ["찾아서 읽는 중입니다… 몇 초 걸립니다."], wait: true }]);
    try {
      const r = await fetch(`/api/ask?q=${encodeURIComponent(q)}&c=${cid()}`);
      push(toMsg(r.ok ? ((await r.json()) as Ask) : { kind: "error", terms: q, more: `/search?q=${encodeURIComponent(q)}` }));
    } catch {
      push(toMsg({ kind: "error", terms: q, more: `/search?q=${encodeURIComponent(q)}` }));
    } finally {
      setBusy(false);
      input.current?.focus();
    }
  };

  const chips = (
    <ul className="mt-3 flex flex-col items-start gap-2">
      {HELPER_CHIPS.map((f) => (
        <li key={f.id}>
          <button type="button" onClick={() => pick(f.id, f.q)}
                  className="rounded-pill border border-line bg-surface px-3.5 py-2 text-left text-[13.5px] font-semibold leading-snug text-brand shadow-sm transition-colors hover:border-brand">
            {f.q}
          </button>
        </li>
      ))}
    </ul>
  );

  if (!inline && (path === "/ai-helper" || path?.startsWith("/admin"))) return null;

  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} aria-label="AI 정책 도우미에게 물어보기"
              title="AI 정책 도우미에게 물어보기"
              tabIndex={menuOpen ? -1 : undefined} aria-hidden={menuOpen || undefined}
              className={`fixed bottom-4 right-4 z-40 flex h-11 w-11 items-center justify-center rounded-pill bg-brand text-white shadow-float ring-[3px] ring-white transition-[transform,opacity] duration-200 hover:-translate-y-0.5 hover:bg-brandDeep sm:bottom-[1.375rem] sm:right-[5.5rem] ${
                menuOpen ? "pointer-events-none scale-75 opacity-0" : ""}`}>
        {/* 2026-11-28 글자("물어보기")를 빼고 아이콘만. 이름은 aria-label·title 로 남긴다.
            같은 날 "자리를 너무 차지한다"는 말에 48→40px, 휴대폰은 맨 구석으로 내렸다.
            2026-12-02 "구석이라 잘 안 보인다" — 크기는 거의 그대로(44px) 두고, 파란 화면 위에서도 떨어져 보이게
            흰 테두리·짙은 그림자를 두르고, 쪽을 열 때 물결을 세 번 퍼뜨리고, 작은 "AI" 딱지를 붙였다.
            넓은 화면은 바로가기 메뉴 단추(48px, right-5·bottom-5) 왼쪽에 둔다. 같은 날 "두 단추가 붙어 있다" —
            테두리·AI 딱지까지 띄워 20px 남짓 사이를 두고(right 88px) 가운데 높이를 맞췄다(bottom 22px).
            바로가기 메뉴는 + 단추 위로만 펼쳐지므로 펼쳐도 이 단추를 덮지 않는다. */}
        <span aria-hidden className="pointer-events-none absolute inset-0 animate-ping rounded-pill bg-brand/50 [animation-iteration-count:3]" />
        <svg viewBox="0 0 24 24" className="relative h-[22px] w-[22px]" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M21 12a8 8 0 01-11.6 7.1L4 20l1-4.6A8 8 0 1121 12z" /><path d="M9 11h.01M12 11h.01M15 11h.01" />
        </svg>
        <span aria-hidden className="absolute -right-1 -top-1 rounded-pill bg-[#F59F00] px-[5px] py-px text-[9.5px] font-extrabold leading-[14px] text-white ring-2 ring-white">AI</span>
      </button>
    );
  }

  return (
    <section role={inline ? "region" : "dialog"} aria-label="AI 정책 도우미"
             /* 높이는 화면 높이를 쪽 배율(--zoom, body 를 1.2~1.54배로 키운다)로 나눠 잡는다. 나누지 않으면 키운 만큼
                화면보다 커져 휴대폰에서 창 위쪽(제목·닫기)이 잘렸다(2026-12-01 제보). */
             className={inline
               ? "flex h-[min(38rem,calc((100dvh_-_8.5rem)_/_var(--zoom,1)))] min-h-[24rem] scroll-mt-[6.5rem] flex-col overflow-hidden rounded-[22px] border border-line bg-surface shadow-lift"
               : `fixed inset-x-2 bottom-2 z-50 flex h-[calc((100dvh_-_4.5rem)_/_var(--zoom,1))] flex-col overflow-hidden rounded-[22px] border border-line bg-surface shadow-float
                  sm:inset-x-auto sm:bottom-5 sm:right-5 sm:h-[min(36rem,calc((100dvh_-_3rem)_/_var(--zoom,1)))] sm:w-[24rem]`}>
      <header className="flex items-center justify-between gap-2 bg-brandSoft px-4 py-3">
        <b className="text-[15px] font-extrabold text-ink">AI 정책 도우미</b>
        <span className="flex items-center gap-1">
          {msgs.length > 0 && (
            <button type="button" onClick={() => setMsgs([])} className="rounded-pill px-2.5 py-1 text-[13px] font-semibold text-muted hover:text-ink">처음으로</button>
          )}
          {!inline && (
            <Link href="/ai-helper" onClick={() => setOpen(false)} className="rounded-pill px-2.5 py-1 text-[13px] font-semibold text-muted hover:text-ink">사용법</Link>
          )}
          {!inline && (
            <button type="button" onClick={() => setOpen(false)} aria-label="도우미 닫기" className="flex h-8 w-8 items-center justify-center rounded-pill text-ink2 hover:bg-surface">
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden><path d="M6 6l12 12M18 6L6 18" /></svg>
            </button>
          )}
        </span>
      </header>

      <div className="relative min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-4" aria-live="polite">
        {msgs.length === 0 ? (
          <div>
            <p className="text-[17px] leading-snug text-ink">무엇이든 물어보세요</p>
            <p className="text-[18px] font-extrabold leading-snug tracking-[-.02em] text-ink">채용·지원금 찾기 도우미</p>
            <p className="mt-1.5 text-[12.5px] leading-relaxed text-muted">자주 묻는 질문 바로 답변 · 공고 찾아 드림 · 자격과 금액은 원문에서 확인</p>
            {chips}
          </div>
        ) : (
          <ol className="flex flex-col gap-3">
            {msgs.map((m, i) => m.role === "user" ? (
              <li key={i} className="ml-8 self-end rounded-[16px] rounded-br-[4px] bg-brand px-3.5 py-2 text-[14px] leading-relaxed text-white">{m.text}</li>
            ) : (
              <li key={i} className="mr-4 self-start rounded-[16px] rounded-bl-[4px] bg-ground px-3.5 py-2.5 text-[14px] leading-relaxed text-ink2">
                {m.lines.map((l, j) => <p key={j} className={j ? "mt-1.5" : ""}>{l}</p>)}
                {m.sections?.map((s) => (
                  <div key={s.key} className="mt-3">
                    <p className="flex items-baseline justify-between gap-2 text-[12.5px] font-bold text-muted">
                      <span>{s.label} <span className="num">{s.total.toLocaleString("ko-KR")}건</span></span>
                      {s.total > s.items.length && <Link href={s.href} onClick={() => setOpen(false)} className="shrink-0 text-brand hover:underline">더 보기 ›</Link>}
                    </p>
                    <ul className="mt-1.5 flex flex-col gap-1.5">
                      {s.items.map((it) => (
                        <li key={it.href}>
                          <Link href={it.href} onClick={() => setOpen(false)}
                                className="block rounded-[12px] border border-line bg-surface px-3 py-2 transition-colors hover:border-brand">
                            <b className="line-clamp-2 text-[13.5px] font-bold leading-snug text-ink break-keep">{it.title}</b>
                            {it.sub && <span className="num mt-0.5 block truncate text-[12px] text-muted">{it.sub}</span>}
                          </Link>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
                {m.links && m.links.length > 0 && (
                  <p className="mt-2.5 flex flex-wrap gap-1.5">
                    {m.links.map((l) => (
                      <Link key={l.href} href={l.href} onClick={() => setOpen(false)}
                            className="rounded-pill border border-line bg-surface px-2.5 py-1 text-[12.5px] font-bold text-brand hover:border-brand">{l.label} ›</Link>
                    ))}
                  </p>
                )}
                {m.chips && chips}
              </li>
            ))}
          </ol>
        )}
        <div ref={end} />
      </div>

      <form onSubmit={(e) => { e.preventDefault(); void ask(text); }} className="border-t border-line bg-surface px-3 pb-3 pt-2.5">
        <div className="flex items-center gap-2 rounded-pill border border-line2 bg-surface pl-4 pr-1.5 focus-within:border-brand">
          {/* 16px: 아이폰이 입력칸에 초점을 줄 때 화면을 확대하지 않게. */}
          <input ref={input} value={text} onChange={(e) => setText(e.target.value)} maxLength={80} enterKeyHint="send"
                 placeholder="직무·기관·지역이나 궁금한 점을 적어 주세요" aria-label="도우미에게 물어볼 말"
                 className="min-w-0 flex-1 bg-transparent py-2.5 text-[16px] text-ink outline-none placeholder:text-faint sm:text-[14.5px]" />
          <button type="submit" disabled={busy || !text.trim()} aria-label="보내기"
                  className="flex h-9 w-9 shrink-0 items-center justify-center rounded-pill bg-brand text-white disabled:opacity-40">
            <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M21 3L10 14M21 3l-7 18-4-8-8-4z" /></svg>
          </button>
        </div>
        <p className="mt-1.5 text-center text-[11.5px] text-faint">사이트 검색 결과를 AI가 읽고 답합니다 · 개인정보는 적지 마세요</p>
      </form>
    </section>
  );
}
