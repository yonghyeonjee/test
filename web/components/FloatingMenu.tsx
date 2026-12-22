"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { yfsPhase } from "@/lib/hotShared";

const ITEMS = [
  // 마감이 걸린 것을 맨 위에 둔다. 나머지와 달리 눈에 띄게 그린다.
  { href: "/blog/youth-future-savings", label: "HOT 정부지원", hot: true,
    d: "M12 3c1 3.5-1 5-2.5 6.5C8 11 7 12.5 7 14.5a5 5 0 0010 0c0-3-2-5-2.5-7-1.5 1-2 2.5-2.5 3 0-3 1-6 0-7.5z" },
  { href: "/search", label: "통합 검색", d: "M9 3a6 6 0 100 12A6 6 0 009 3zm5 11l5 5" },
  { href: "/ai-helper", label: "AI 정책 도우미", d: "M21 12a8 8 0 01-11.6 7.1L4 20l1-4.6A8 8 0 1121 12z" },
  { href: "/map", label: "정책지도", d: "M12 21s7-6.5 7-11.5a7 7 0 10-14 0C5 14.5 12 21 12 21z M12 7.5a2 2 0 100 4 2 2 0 000-4z" },
  { href: "/", label: "내 조건으로 찾기", d: "M4 6h16M8 12h8M11 18h2" },
  { href: "/policies", label: "전체 정책", d: "M4 5h16v14H4z M8 9h8M8 13h5" },
  { href: "/jobs", label: "채용·취업", d: "M3 8h18v12H3z M8 8V5h8v3" },
  { href: "/license", label: "자격증", d: "M12 3l3 6 6 1-4.5 4 1 6-5.5-3-5.5 3 1-6L3 10l6-1z" },
  { href: "/money", label: "생활금융", d: "M3 7h18v10H3z M12 9a3 3 0 100 6 3 3 0 000-6z" },
  { href: "/agency", label: "공공기관", d: "M3 10l9-6 9 6 M5 10v10h14V10 M9 20v-6h6v6" },
  { href: "/free", label: "무료 서비스", d: "M12 3l2.3 4.7 5.2.8-3.8 3.6.9 5.1-4.6-2.4-4.6 2.4.9-5.1L4.5 8.5l5.2-.8z" },
];

/**
 * 떠 있는 메뉴. 오른쪽 아래 단추 하나가 여섯 갈래로 펼쳐진다.
 *
 * 긴 화면을 읽다가 다른 곳으로 가려면 맨 위까지 올라가야 했다. 손이 닿는
 * 자리에 갈래를 둔다. 한 화면 넘게 내려갔을 때는 "맨 위로"도 같이 나온다.
 */
export default function FloatingMenu() {
  const [open, setOpen] = useState(false);
  const [deep, setDeep] = useState(false);
  useEffect(() => {
    const on = () => setDeep(window.scrollY > window.innerHeight * 0.8);
    on();
    window.addEventListener("scroll", on, { passive: true });
    return () => window.removeEventListener("scroll", on);
  }, []);
  // 펼쳐지면 갈래 줄이 왼쪽으로 길어져 옆의 도우미 단추(components/Helper)에 닿는다. 그동안 도우미 단추는 숨는다.
  useEffect(() => {
    window.dispatchEvent(new CustomEvent("fmenu", { detail: open }));
  }, [open]);
  useEffect(() => {
    if (!open) return;
    const k = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", k);
    return () => window.removeEventListener("keydown", k);
  }, [open]);

  return (
    // 이 상자는 접혀 있을 때도 갈래 여섯 개만큼(세로 300px 남짓) 자리를
    // 차지한다. 배경이 없어도 상자는 상자라, 그 위를 누르면 뒤에 있는 카드가
    // 아니라 이 상자가 받아 버린다 — 오른쪽 아래가 통째로 안 눌렸다.
    // 상자는 누름을 통과시키고, 실제로 누를 것들만 다시 받게 한다.
    // 휴대폰에서는 머리말이 붙어 따라오며 갈래 탭을 보인다. 넓은 화면에서만.
    <div className="pointer-events-none fixed bottom-5 right-5 z-40 hidden flex-col items-end gap-2 sm:flex">
      {/* 펼쳐진 갈래 */}
      <ul
        className={`flex flex-col items-end gap-1.5 transition-all duration-200 ${
          open ? "pointer-events-auto translate-y-0 opacity-100" : "pointer-events-none translate-y-2 opacity-0"}`}
        aria-hidden={!open}
      >
        {/* 청년미래적금 일정이 다 끝나면(11/27 뒤) HOT 칸을 뺀다(lib/hotShared yfsPhase). */}
        {ITEMS.filter((it) => !it.hot || yfsPhase() !== "done").map((it, i) => (
          <li key={it.href} style={{ transitionDelay: open ? `${i * 25}ms` : "0ms" }}
              className="transition-transform">
            <Link href={it.href} onClick={() => setOpen(false)}
                  className={`flex items-center gap-2 rounded-pill border py-2 pl-3.5 pr-4
                             text-[13.5px] font-semibold shadow-lift backdrop-blur transition-colors ${
                    "hot" in it && it.hot
                      ? "border-brand bg-brand text-white hover:bg-brandDeep"
                      : "border-line bg-surface/95 text-ink2 hover:border-line2 hover:text-ink"}`}>
              <svg viewBox="0 0 24 24"
                   className={`h-4 w-4 ${"hot" in it && it.hot ? "text-white" : "text-brand"}`}
                   fill="none" stroke="currentColor"
                   strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={it.d} /></svg>
              {it.label}
            </Link>
          </li>
        ))}
        {deep && (
          <li>
            <button type="button" onClick={() => { window.scrollTo({ top: 0 }); setOpen(false); }}
                    className="flex items-center gap-2 rounded-pill border border-line bg-surface/95 py-2 pl-3.5 pr-4
                               text-[13.5px] font-semibold text-ink2 shadow-lift backdrop-blur hover:border-line2 hover:text-ink">
              <svg viewBox="0 0 24 24" className="h-4 w-4 text-brand" fill="none" stroke="currentColor"
                   strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M12 19V5M5 12l7-7 7 7" /></svg>
              맨 위로
            </button>
          </li>
        )}
      </ul>

      <button
        type="button"
        aria-expanded={open}
        aria-label={open ? "메뉴 닫기" : "바로가기 메뉴"}
        onClick={() => setOpen((o) => !o)}
        className={`pointer-events-auto flex items-center justify-center rounded-pill border shadow-lift
                    transition-all duration-200
                    ${open ? "rotate-45 border-deep bg-deep text-white" : "border-line bg-surface text-brand hover:border-line2"}`}
        style={{ width: 48, height: 48 }}
      >
        <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="2.2"
             strokeLinecap="round" aria-hidden><path d="M12 5v14M5 12h14" /></svg>
      </button>
    </div>
  );
}
