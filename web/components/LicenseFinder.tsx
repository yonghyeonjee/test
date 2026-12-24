"use client";

import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { expandTerms } from "@/lib/thesaurus";

export type FinderItem = { code: string; name: string; series: string; field: string };

const MAX = 24;

/**
 * 자격증 이름으로 바로 찾기.
 *
 * 600개가 넘는 종목을 분야별로 접어 두면 "정보처리기사가 어느 분야지?" 부터
 * 막힌다. 화면에 들어온 사람은 대개 이름 하나를 들고 온다. 이름 한두 글자만
 * 쳐도 바로 좁혀지게 한다. 서버를 거치지 않고 손에 든 목록에서 거른다.
 */
export default function LicenseFinder({
  items,
  placeholder = "예: 정보처리, 지게차, 사회복지사",
  emptyNote = "이 이름의 종목이 없습니다. 국가전문자격은 따로 모아 두었으니 그 화면에서 찾아보세요.",
  initial = "",
}: { items: FinderItem[]; placeholder?: string; emptyNote?: string; initial?: string }) {
  // 채용 공고에서 "관련 자격증"을 누르면 검색어가 채워진 채로 온다.
  const [q, setQ] = useState(initial);
  // 적은 말을 주소에 남긴다(2026-12-24). 종목을 보고 돌아오면 찾던 말이 사라져 다시 적어야 했다.
  // 쪽을 새로 부르지 않게 주소만 바꾼다. 뒤로 왔을 때는 주소의 말로 채운다.
  const first = useRef(true);
  useEffect(() => {
    if (first.current) {
      first.current = false;
      const had = new URLSearchParams(window.location.search).get("q");
      if (had && !initial) setQ(had);
      return;
    }
    const t = setTimeout(() => {
      const u = new URL(window.location.href);
      if (q.trim()) u.searchParams.set("q", q.trim()); else u.searchParams.delete("q");
      if (u.href !== window.location.href) window.history.replaceState(null, "", u.pathname + u.search);
    }, 250);
    return () => clearTimeout(t);
  }, [q, initial]);
  const key = q.trim().replace(/\s+/g, "").toLowerCase();

  const hits = useMemo(() => {
    if (!key) return [];
    const out: FinderItem[] = [];
    // 앞글자가 맞는 것을 먼저, 그다음 중간에 들어 있는 것.
    for (const l of items) if (l.name.replace(/\s+/g, "").toLowerCase().startsWith(key)) out.push(l);
    for (const l of items) {
      const n = l.name.replace(/\s+/g, "").toLowerCase();
      if (!n.startsWith(key) && n.includes(key)) out.push(l);
    }
    return out;
  }, [items, key]);
  // 이름이 그대로 맞는 종목이 없으면 비슷한 말로 한 번 더(2026-12-09). 통합 검색이 "자격증 3건"이라 해 놓고
  // 여기서 "없습니다"가 뜨던 것(예: 간호사 → 보건). 통합 검색과 같은 연관어 목록을 쓴다.
  const near = useMemo(() => {
    if (!key || hits.length) return { list: [] as FinderItem[], also: [] as string[] };
    const words = q.trim().split(/\s+/).filter((w) => w.length >= 2);
    const also = Array.from(new Set(words.flatMap((w) => expandTerms(w).slice(1)).map((t) => t.replace(/\s+/g, "").toLowerCase()).filter((t) => t.length >= 2)));
    const list = items.filter((l) => {
      const n = l.name.replace(/\s+/g, "").toLowerCase();
      return also.some((t) => n.includes(t)) || words.some((w) => n.includes(w.toLowerCase()));
    });
    return { list, also };
  }, [items, key, q, hits.length]);
  const shown = hits.length ? hits : near.list;

  return (
    <div className="card mt-6 p-4 sm:p-5">
      <label htmlFor="license-q" className="block text-[14.5px] font-bold">
        자격증 이름으로 찾기
      </label>
      <input
        id="license-q"
        value={q}
        onChange={(e) => setQ(e.target.value)}
        placeholder={placeholder}
        className="field mt-2 w-full"
        autoComplete="off"
        inputMode="search"
      />
      {key && (
        <div className="mt-3" aria-live="polite">
          {shown.length === 0 ? (
            <p className="text-[13.5px] leading-relaxed text-muted">{emptyNote}</p>
          ) : (
            <>
              <p className="text-xs text-muted">
                {!hits.length && <>‘{q.trim()}’ 이름의 종목은 없어 비슷한 말로 찾았습니다 · </>}
                <span className="num font-bold text-ink2">{shown.length}</span>개 종목
                {shown.length > MAX && ` 중 ${MAX}개만 보입니다. 더 정확히 적어 보세요.`}
              </p>
              <ul className="mt-2 divide-y divide-line">
                {shown.slice(0, MAX).map((l) => (
                  <li key={l.code}>
                    <Link
                      href={`/license/${encodeURIComponent(l.code)}`}
                      className="flex items-baseline justify-between gap-3 py-2 hover:text-brand"
                    >
                      <span className="text-[14.5px] font-semibold">{l.name}</span>
                      <span className="shrink-0 text-xs text-muted">
                        {l.series} · {l.field}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </div>
  );
}
