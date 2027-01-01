import { getOrgNps, manwon, ymLabel } from "@/lib/nps";

/**
 * 공공기관의 직원 수·입사·퇴사·추정 월급 카드(2027-01-01). 국민연금 가입 사업장 내역에서 읽는다(lib/nps).
 * 공고 원문에도 기관 소개에도 없는 숫자라 기관·공고 쪽마다 우리 것이 하나 더 생긴다.
 * 공공기관에만 붙인다(부르는 쪽이 가린다). 이름이 맞는 사업장이 없으면 아무것도 그리지 않는다.
 */
export default async function OrgPayCard({ org, alt, className = "mt-6" }: { org: string; alt?: string | null; className?: string }) {
  const d = await getOrgNps(org, alt);
  if (!d) return null;
  const bare = org.replace(/^\((사|재|주|특|학)\)\s*/, "").replace(/\(주\)$/, "").trim();
  const diff = d.pay && d.peer ? Math.round(((d.pay - d.peer.median) / d.peer.median) * 100) : null;
  const moved = d.before ? d.subs - d.before.subs : null;
  const capMan = manwon(d.cap);

  return (
    <section className={`card p-5 ${className}`} aria-labelledby="org-pay-h">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h2 id="org-pay-h" className="text-[15px] font-bold">{bare} 직원 수와 월급</h2>
        <span className="num text-[12px] text-muted">{ymLabel(d.ym)} 기준</span>
      </div>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {["국민연금 가입 기준", "추정", "세전"].map((t) => (
          <span key={t} className="badge badge-quiet">{t}</span>
        ))}
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <Tile label="👥 직원 수" value={`${d.subs.toLocaleString("ko-KR")}명`}
              note={moved == null ? "국민연금에 가입한 직원"
                : moved === 0 ? `${ymLabel(d.before!.ym)}과 같음`
                : `${ymLabel(d.before!.ym)}보다 ${Math.abs(moved).toLocaleString("ko-KR")}명 ${moved > 0 ? "늘어남" : "줄어듦"}`} />
        <Tile label="🚪 한 달 입사 · 퇴사" value={`${d.joined.toLocaleString("ko-KR")}명 · ${d.lost.toLocaleString("ko-KR")}명`}
              note={d.joined === d.lost ? "들어온 사람과 나간 사람이 같음"
                : d.joined > d.lost ? `들어온 사람이 ${(d.joined - d.lost).toLocaleString("ko-KR")}명 더 많음`
                : `나간 사람이 ${(d.lost - d.joined).toLocaleString("ko-KR")}명 더 많음`} />
        <Tile label="💰 추정 평균 월급" value={d.pay ? `월 ${manwon(d.pay)}${d.capped ? " 이상" : ""}` : "—"}
              note={!d.pay ? "직원이 적어 계산하지 않음"
                : diff == null || !d.peer ? "한 사람당 평균"
                : d.capped ? `직원 ${d.peer.label} 사업장 중앙값 ${manwon(d.peer.median)}보다 높음`
                : Math.abs(diff) < 3 ? `직원 ${d.peer.label} 사업장 중앙값 ${manwon(d.peer.median)}과 비슷`
                : `직원 ${d.peer.label} 사업장 중앙값 ${manwon(d.peer.median)}보다 ${Math.abs(diff)}% ${diff > 0 ? "높음" : "낮음"}`} />
      </div>

      <p className="mt-3 text-xs leading-relaxed text-muted">
        국민연금 보험료에서 거꾸로 계산한 값이라 실제 급여와 다릅니다. 한 사람당 월 {capMan}까지만 잡혀서 급여가 높은 곳은
        실제보다 낮게 나오고, 지사·지역본부를 다른 이름으로 가입한 기관은 본사 직원만 셉니다.
        출처: 국민연금공단 가입 사업장 내역(공공데이터포털).
      </p>
    </section>
  );
}

function Tile({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="rounded-card bg-ground px-4 py-3">
      <span className="text-[12px] font-semibold text-muted">{label}</span>
      <b className="num mt-0.5 block text-[1.25rem] leading-tight text-ink">{value}</b>
      <span className="mt-1 block text-[12px] leading-snug text-muted">{note}</span>
    </div>
  );
}
