"use client";

import { useState, useTransition } from "react";
import { AFFILIATE_MAX, AFFILIATE_SHOW, affiliateFor, affiliateUrl, parseAffiliate, type Affiliate, type AffiliateLink } from "@/lib/affiliate";
import { refreshCache, saveJsonSetting } from "./actions";

const input = "w-full rounded-ctl border border-line px-3 py-2 text-sm outline-none focus:border-brand";
const EMPTY: AffiliateLink = { title: "", url: "", note: "", match: "" };
const blank = (l: AffiliateLink) => !l.title.trim() && !l.url.trim() && !l.note.trim() && !l.match.trim();

/** 자격증 쪽 교재·강의 제휴 링크(2026-12-22). 빈 줄은 버리고, 잘못 쓴 줄은 저장하지 않고 알려 준다. */
export default function AffiliatePanel({ initial }: { initial: Affiliate }) {
  const [on, setOn] = useState(initial.on);
  const [links, setLinks] = useState<AffiliateLink[]>(initial.links.length ? initial.links : [EMPTY]);
  const [test, setTest] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [pending, start] = useTransition();

  const set = (i: number, k: keyof AffiliateLink, v: string) => {
    setMsg(null);
    setLinks(links.map((l, j) => (j === i ? { ...l, [k]: v } : l)));
  };
  const save = () => {
    const rows = links.filter((l) => !blank(l));
    const bad = links.findIndex((l) => !blank(l) && (!l.title.trim() || !affiliateUrl(l.url)));
    if (bad >= 0) {
      setMsg({ ok: false, text: `${bad + 1}번째 줄: ${links[bad].title.trim() ? "https:// 로 시작하는 주소를 넣어 주세요" : "이름을 넣어 주세요"}` });
      return;
    }
    start(async () => {
      const r = await saveJsonSetting("affiliate", { on, links: rows });
      if (!r.error) await refreshCache();
      setMsg(r.error ? { ok: false, text: r.error } : { ok: true, text: `${rows.length}개를 저장했습니다` });
    });
  };
  const valid = links.filter((l) => l.title.trim() && affiliateUrl(l.url));
  const hits = test.trim() ? affiliateFor(parseAffiliate({ on: true, links: valid }), test) : [];

  return (
    <section className="card mt-6 p-5">
      <h2 className="text-sm font-bold">자격증 교재·강의 제휴 링크</h2>
      <p className="mt-1 text-xs leading-relaxed text-muted">
        자격증 상세 화면의 합격률 아래에 최대 {AFFILIATE_SHOW}개가 나갑니다. 맞는 링크가 없는 종목에는 칸이 보이지 않습니다.
        종목 칸에 적은 말로 시작하는 종목에 나갑니다. 중간에 들어간 종목까지 넣으려면 앞에 *를 붙이세요(예: *조리기능사).
        수수료를 받는다는 문구는 링크 위에 자동으로 붙습니다. 위의 &quot;광고 내보내기&quot;를 끄면 이 칸도 함께 꺼집니다.
      </p>
      <label className="mt-4 flex items-center gap-2 text-sm font-bold">
        <input type="checkbox" checked={on} onChange={(e) => { setOn(e.target.checked); setMsg(null); }} />
        교재·강의 칸 내보내기
      </label>

      <div className="mt-4 grid gap-3">
        {links.map((l, i) => (
          <div key={i} className="rounded-card border border-line p-4">
            <div className="flex items-center justify-between">
              <span className="num text-xs font-bold text-muted">{i + 1}</span>
              <button type="button" onClick={() => { setLinks(links.filter((_, j) => j !== i)); setMsg(null); }}
                      className="text-xs text-muted hover:text-brand">이 줄 빼기</button>
            </div>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              <input aria-label={`${i + 1}번째 이름`} value={l.title} onChange={(e) => set(i, "title", e.target.value)} maxLength={80} className={input} placeholder="보이는 이름 (예: 전기기사 필기 기출문제집)" />
              <input aria-label={`${i + 1}번째 주소`} value={l.url} onChange={(e) => set(i, "url", e.target.value)} className={input} placeholder="제휴 링크 주소 (https://…)" />
              <input aria-label={`${i + 1}번째 종목`} value={l.match} onChange={(e) => set(i, "match", e.target.value)} maxLength={300} className={input} placeholder="종목 이름 (예: 전기기사, 전기산업기사) · 비우면 모든 종목" />
              <input aria-label={`${i + 1}번째 설명`} value={l.note} onChange={(e) => set(i, "note", e.target.value)} maxLength={60} className={input} placeholder="판매처나 짧은 설명 (선택)" />
            </div>
          </div>
        ))}
      </div>
      <button type="button" disabled={links.length >= AFFILIATE_MAX} onClick={() => setLinks([...links, EMPTY])}
              className="btn btn-ghost mt-3 px-4 py-2 text-sm">링크 추가</button>

      <div className="mt-5 border-t border-line pt-4">
        <label className="block text-xs font-bold text-muted" htmlFor="aff-test">미리 확인: 종목 이름을 넣으면 보일 링크를 알려 줍니다</label>
        <input id="aff-test" value={test} onChange={(e) => setTest(e.target.value)} className={`${input} mt-1.5 sm:max-w-xs`} placeholder="예: 전기기사" />
        {test.trim() && (
          <p className="mt-2 text-[13px] text-ink2">{hits.length ? hits.map((h) => h.title).join(" · ") : "맞는 링크가 없어 칸이 보이지 않습니다."}</p>
        )}
      </div>

      <div className="mt-4 flex items-center gap-3">
        <button type="button" onClick={save} disabled={pending} className="btn btn-primary px-4 py-2 text-sm">저장</button>
        {msg && <span role="status" className={`text-xs ${msg.ok ? "text-brand" : "text-red-700"}`}>{msg.text}</span>}
      </div>
    </section>
  );
}
