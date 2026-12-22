"use client";

import type { AffiliateLink } from "@/lib/affiliate";
import { track } from "./Gtm";

/** 제휴 링크 목록. 누른 것만 센다(affiliate_click). */
export default function AffiliateLinks({ name, links }: { name: string; links: AffiliateLink[] }) {
  return (
    <ul className="mt-3 divide-y divide-line rounded-card border border-line bg-surface">
      {links.map((l) => (
        <li key={l.url}>
          <a href={l.url} target="_blank" rel="sponsored nofollow noopener noreferrer"
             onClick={() => track("affiliate_click", { license: name, item: l.title })}
             className="flex items-center gap-3 px-4 py-3.5 hover:text-brand">
            <span className="min-w-0 flex-1">
              <span className="block break-keep text-[14.5px] font-semibold leading-snug">{l.title}</span>
              {l.note && <span className="mt-0.5 block text-[12.5px] text-muted">{l.note}</span>}
            </span>
            <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0 text-faint" fill="none" stroke="currentColor"
                 strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M7 17 17 7M9 7h8v8" /></svg>
            <span className="sr-only">(새 창)</span>
          </a>
        </li>
      ))}
    </ul>
  );
}
