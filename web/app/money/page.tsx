import type { Metadata } from "next";
import Link from "next/link";
import { ArtJeonse, ArtStudy } from "@/components/Art";
import HubCard from "@/components/HubCard";
import { IllusHousing, IllusMoney } from "@/components/Illus";
import JsonLd from "@/components/JsonLd";
import PageBanner from "@/components/PageBanner";
import PromoBanner from "@/components/PromoBanner";
import RelatedLinks from "@/components/RelatedLinks";
import { moneyRelated } from "@/lib/related";
import { pageGraph } from "@/lib/schema";
import { LOAN_ORGS } from "@/lib/studentLoan";
import { brandKeys, withOg } from "@/lib/seo";

const DESC =
  "받는 돈만 지원이 아닙니다. 주택금융공사 보증 전세자금대출의 은행별 금리와, " +
  "학자금 대출 이자를 대신 내주는 지자체를 한자리에 정리했습니다.";

export const metadata: Metadata = withOg({
  title: "생활금융 정보 — 전세자금대출 금리, 학자금 이자지원",
  description: DESC,
  keywords: [
      ...brandKeys("생활금융", "대출"),"전세자금대출 금리", "학자금 이자지원", "생활금융", "정부 지원 대출"],
  alternates: { canonical: "/money" },
});

const CARDS = [
  {
    href: "/housing",
    title: "신혼부부·청년 주거 지원 찾기",
    desc:
      "전세·월세·매매로 나눠, 주택도시기금 대출 조건과 지금 접수 중인 시·군 이자지원·월세 사업을 " +
      "지역별로 봅니다. 대출은 전국 공통, 이자지원은 사는 곳마다 다릅니다.",
    Art: IllusHousing,
    tag: "대상·지역별",
  },
  {
    href: "/money/home-loan",
    title: "구입자금 대출 금리 (디딤돌·보금자리론)",
    desc:
      "집 살 때 쓰는 정책대출의 이번 달 공시 금리를 소득 구간·만기별로, " +
      "신혼·다자녀·청년 우대금리까지 한 표에서 봅니다.",
    Art: IllusMoney,
    tag: "매월 갱신",
  },
  {
    href: "/money/jeonse",
    title: "전세자금대출 금리 비교",
    desc:
      "한국주택금융공사가 보증하는 전세자금 대출의 은행별 기준금리·가산금리·적용금리입니다. " +
      "금리가 낮은 순으로 봅니다.",
    Art: ArtJeonse,
    tag: "매일 갱신",
  },
  {
    href: "/money/student-loan",
    title: "지자체 학자금 이자지원",
    desc:
      `학자금 대출 이자를 지자체가 대신 내주는 제도입니다. 전국 ${LOAN_ORGS.length}개 기관이 ` +
      "한국장학재단과 협약을 맺고 있어, 사는 곳에 따라 이자를 한 푼도 안 낼 수 있습니다.",
    Art: ArtStudy,
    tag: "지역별",
  },
];

export default function MoneyIndex() {
  return (
    <div className="pb-4">
      <JsonLd
        data={pageGraph({
          path: "/money",
          name: "생활금융 정보",
          description: DESC,
          collection: true,
          items: CARDS.map((c) => ({ name: c.title, path: c.href })),
        })}
      />
      <PageBanner tone="cyan"
        eyebrow="생활금융"
        title="받는 것만 지원이 아닙니다"
        sub="전세·주택구입·학자금 대출의 금리와 이자지원을 봅니다."
        art={<IllusMoney />}
      />

      <div className="mt-8 grid gap-3 sm:grid-cols-2">
        {CARDS.map((c) => (
          <HubCard key={c.href} href={c.href} tag={c.tag} title={c.title} desc={c.desc} art={<c.Art />} />
        ))}
      </div>

      {/* 2026-12-26 "왜 따로 모아 두었나" 글은 방문자에게 필요 없어 빼고, 확인 안내 한 줄만 남겼다. */}
      <p className="mt-6 text-[13px] leading-relaxed text-muted">
        실제 금리와 지원 여부는 해당 기관에서 확인하세요.
      </p>

      <RelatedLinks items={moneyRelated()} />
      <PromoBanner placement="money" context="money" />
    </div>
  );
}
