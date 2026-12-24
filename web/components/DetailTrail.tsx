"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { WRAP } from "@/lib/nav";
import { detailOfPath, landOnItem, readTrail, recordTrail, samePath, type Trail } from "@/lib/trail";

/**
 * 상세 쪽 머리말의 이동 줄(2026-12-24): ‹ 찾던 목록 · 앞뒤 항목 · 원문 보기.
 *
 * 휴대폰에서는 내려 읽는 동안 머리말이 숨지만 이 줄은 남는다(globals.css 의 tuck). 화면 아래에 두지 않은 까닭은
 * 앵커 광고가 아래 막대를 가렸기 때문이다(2026-10-13 에 아래 탭 막대를 치운 이유와 같다).
 *
 * 앞뒤 이동은 replace 다. 여러 건을 넘겨 본 뒤에도 브라우저의 뒤로 가기 한 번이면 목록이다.
 */
export default function DetailTrail({ onQ }: { onQ: (q: string) => void }) {
  const path = usePathname();
  const router = useRouter();
  const d = detailOfPath(path);
  const [trail, setTrail] = useState<Trail | null>(null);
  const [apply, setApply] = useState<string | null>(null);

  // 목록에서 상세 링크를 누르는 순간 적는다. 문서에 하나만 건다.
  useEffect(() => {
    const on = (e: MouseEvent) => {
      const a = (e.target as Element | null)?.closest?.<HTMLAnchorElement>("a[href]");
      if (a) recordTrail(a);
    };
    document.addEventListener("click", on, true);
    return () => document.removeEventListener("click", on, true);
  }, []);

  useEffect(() => {
    const t = d ? readTrail() : null;
    setTrail(t);
    onQ(t?.q ?? "");
  }, [path, d, onQ]);

  // 원문 단추는 내용을 한 화면쯤 읽은 뒤에 나타난다 — 열자마자 바깥으로 나가지 않게(본문의 단추를 맨 아래에 둔 뜻 그대로).
  // 본문의 단추가 화면에 보이면 겹치니 숨는다.
  useEffect(() => {
    setApply(null);
    if (!d) return;
    let raf = 0;
    const on = () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        const el = document.querySelector<HTMLElement>("#main [data-apply]");
        const r = el?.getBoundingClientRect();
        const seen = r && r.top < window.innerHeight && r.bottom > 0;
        setApply(el && !seen && window.scrollY > window.innerHeight * 0.6 ? el.dataset.apply || "원문 보기" : null);
      });
    };
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => { window.removeEventListener("scroll", on); cancelAnimationFrame(raf); };
  }, [path, d]);

  if (!d || !path) return null;
  const at = trail ? trail.items.findIndex((x) => samePath(x.h) === samePath(path)) : -1;
  const prev = trail && at > 0 ? trail.items[at - 1] : null;
  const next = trail && at >= 0 ? trail.items[at + 1] ?? null : null;
  const step = "flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-[20px] leading-none";
  const arrow = (it: { h: string; t: string } | null, label: string, sign: string) =>
    it ? (
      <Link href={it.h} replace prefetch={false} aria-label={`${label}: ${it.t}`} title={it.t}
            className={`${step} text-ink2 hover:bg-ground hover:text-brand`}>{sign}</Link>
    ) : (
      <span aria-hidden className={`${step} text-faint opacity-40`}>{sign}</span>
    );

  return (
    <div className="trail-bar border-t border-line">
      <nav aria-label="목록으로 돌아가기와 앞뒤 항목" className={`${WRAP} flex h-11 items-center gap-1 text-[14px]`}>
        {trail ? (
          <a href={trail.url}
             onClick={(e) => {
               if (e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
               e.preventDefault();
               router.push(trail.url, { scroll: false });
               void landOnItem(trail.url, path);
             }}
             className="-ml-2 flex h-9 min-w-0 items-center gap-1 rounded-pill px-2 font-bold text-brand hover:bg-ground">
            <span aria-hidden className="text-[18px] leading-none">‹</span>
            <span className="truncate">{trail.label}</span>
          </a>
        ) : (
          <Link href={d.href} className="-ml-2 flex h-9 min-w-0 items-center gap-1 rounded-pill px-2 font-bold text-brand hover:bg-ground">
            <span aria-hidden className="text-[18px] leading-none">‹</span>
            <span className="truncate">{d.label}</span>
          </Link>
        )}
        <span className="flex-1" />
        {at >= 0 && trail && trail.items.length > 1 && (
          <span className="flex shrink-0 items-center">
            {arrow(prev, "이전", "‹")}
            <span className="num text-[12.5px] text-muted">{trail.from + at + 1}/{trail.n}</span>
            {arrow(next, "다음", "›")}
          </span>
        )}
        {apply && (
          <button type="button" onClick={() => document.querySelector<HTMLElement>("#main [data-apply]")?.click()}
                  className="btn btn-primary ml-1 shrink-0 !px-3.5 !py-1.5 !text-[13px]">
            {apply}
          </button>
        )}
      </nav>
    </div>
  );
}
