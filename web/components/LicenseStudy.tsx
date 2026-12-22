import { affiliateFor, affiliateNotice } from "@/lib/affiliate";
import { getSiteConfig } from "@/lib/settings";
import AffiliateLinks from "./AffiliateLinks";

/**
 * "이 시험 교재·강의"(2026-12-22). 관리자 → 광고에서 넣은 제휴 링크 가운데 이 종목에 맞는 것만.
 * 맞는 링크가 없거나 광고 전체를 꺼 두면 아무것도 그리지 않는다.
 */
export default async function LicenseStudy({ name }: { name: string }) {
  const { affiliate, adsOn } = await getSiteConfig();
  const links = adsOn ? affiliateFor(affiliate, name) : [];
  if (links.length === 0) return null;
  return (
    <section className="mt-10" aria-labelledby="lic-study-h">
      <h2 id="lic-study-h" className="sec-title text-[1.0625rem] font-extrabold">{name} 교재·강의</h2>
      <p className="mt-2 text-[13px] leading-relaxed text-muted">{affiliateNotice(links)}</p>
      <AffiliateLinks name={name} links={links} />
    </section>
  );
}
