import type { Metadata } from "next";
import Link from "next/link";
import Faq from "@/components/Faq";
import Helper from "@/components/Helper";
import { IllusHelper } from "@/components/Illus";
import JsonLd from "@/components/JsonLd";
import PageBanner from "@/components/PageBanner";
import { pageGraph } from "@/lib/schema";
import { brandKeys, withOg } from "@/lib/seo";

/**
 * AI 정책 도우미(2026-12-02). 오른쪽 아래 떠 있는 도우미를 메뉴에서 찾아올 수 있게 쪽으로 낸 것.
 * 위에는 도우미를 본문으로 놓고(components/Helper inline), 아래에는 사용법·잘 묻는 법·주의할 점을 적는다.
 * 검색엔진이 읽는 것은 아래 글이다(대화는 자바스크립트로 그린다).
 */
export const revalidate = 86400;

const DESC =
  "정부지원금·공공기관 채용·국가자격증을 말로 물어보면, AI가 K나라지원에 모인 공고를 찾아 읽고 짧게 답합니다. " +
  "가입 없이 무료이고, 답 아래에 찾은 공고가 바로 나옵니다. 사용법과 잘 묻는 법을 함께 안내합니다.";

export const metadata: Metadata = withOg({
  title: "AI 정책 도우미 — 지원금·채용·자격증, 물어보면 찾아서 답합니다",
  description: DESC,
  keywords: [
    ...brandKeys("AI 정책 도우미", "AI 도우미"),
    "AI 정책 도우미", "정책 도우미", "AI 지원금 찾기", "지원금 물어보기", "정부지원금 챗봇",
    "공공기관 채용 AI 검색", "정책 챗봇", "AI 복지 상담",
  ],
  alternates: { canonical: "/ai-helper" },
});

const STEPS: { t: string; d: string }[] = [
  { t: "찾는 것을 말하듯 적습니다", d: "직무·기관·지역이나 지원금 이름, 나이 같은 조건을 한 줄로 적고 보내기를 누릅니다. 아래 예시 단추를 눌러도 됩니다." },
  { t: "AI가 사이트의 공고를 찾아 읽습니다", d: "적은 말에서 지역·나이·분야를 알아듣고, K나라지원에 모인 지원사업·채용·자격증에서 맞는 것을 찾아 몇 초 안에 짧게 답합니다." },
  { t: "답 아래 공고를 눌러 확인합니다", d: "찾은 공고가 답 아래에 카드로 나옵니다. 누르면 상세로 가고, 자격과 금액·접수 방법은 공고 원문에서 확인합니다." },
];

const EXAMPLES: { q: string; why: string }[] = [
  { q: "수원 29세 월세 지원", why: "지역 + 나이 + 지원 이름을 같이 적으면 가장 잘 찾습니다." },
  { q: "경비 일자리 있어요?", why: "직업 이름만 적어도 채용 공고로 찾아 줍니다." },
  { q: "간호사 공공기관 채용", why: "직무 + 기관 갈래로 좁힙니다." },
  { q: "정보처리기사 시험 일정", why: "자격증 이름을 적으면 시험 일정과 종목 안내를 찾습니다." },
  { q: "소상공인 운영자금 지원", why: "기업·창업 지원사업도 찾습니다." },
];

const QA = [
  { q: "AI 정책 도우미는 무엇인가요?",
    a: "K나라지원에 모아 둔 정부 지원사업·공공기관 채용·국가자격증 정보를, 말로 물어보면 찾아서 답해 주는 기능입니다. 질문으로 사이트를 검색하고, 찾은 공고를 AI(Anthropic Claude)가 읽고 2~5문장으로 정리합니다." },
  { q: "돈이 들거나 가입해야 하나요?",
    a: "아닙니다. 가입·로그인 없이 무료로 씁니다. 오른쪽 아래 말풍선 단추를 누르면 어느 화면에서든 같은 도우미가 열립니다." },
  { q: "AI 답을 그대로 믿어도 되나요?",
    a: "AI는 사이트에서 찾은 공고 목록과 사이트 안내만 근거로 답하게 해 두었지만, 실제 자격 요건·금액·마감일은 공고 원문이 맞습니다. 신청 전에는 꼭 원문을 확인하세요." },
  { q: "여기서 바로 신청할 수 있나요?",
    a: "아니요. K나라지원은 정보를 모아 보여 주는 곳이라 신청·지원은 각 공고 원문의 방법(기관 누리집, 복지로, 정부24 등)을 따릅니다." },
  { q: "적은 질문은 어떻게 쓰이나요?",
    a: "답을 만들려고 질문과 찾은 공고 목록이 Anthropic(미국)으로 보내집니다. 질문은 이름·기기 같은 식별 정보 없이 모아, 많이 묻는데 사이트에 없는 내용을 안내 글로 만드는 데 씁니다. 이름·전화번호·주민번호 같은 개인정보는 적지 마세요." },
  { q: "답이 안 나오거나 엉뚱하면 어떻게 하나요?",
    a: "낱말을 줄여 다시 적어 보세요(예: '간호사', '수원 공무직', '청년 월세'). 이용이 몰리면 AI 답 없이 검색 결과만 보일 때가 있습니다. 그래도 안 되면 통합 검색을 써 주세요." },
];

export default function AiHelperPage() {
  return (
    <div className="pb-4">
      <JsonLd data={pageGraph({ path: "/ai-helper", name: "AI 정책 도우미", description: DESC })} />
      <PageBanner tone="indigo"
        eyebrow="AI 정책 도우미"
        title="물어보면 찾아서 답합니다"
        sub="지원금·공공기관 채용·자격증을 말로 물어보세요. AI가 사이트에 모인 공고를 찾아 읽고 짧게 답하고, 찾은 공고를 바로 아래에 보여 드립니다."
        art={<IllusHelper />}
      />

      <div className="mt-6">
        <Helper inline />
      </div>

      <section className="mt-14" aria-labelledby="how">
        <h2 id="how" className="sec-title text-[1.0625rem] font-extrabold">사용 방법</h2>
        <ol className="mt-4 grid gap-3 sm:grid-cols-3">
          {STEPS.map((s, i) => (
            <li key={s.t} className="card px-4 py-4">
              <span className="num flex h-7 w-7 items-center justify-center rounded-pill bg-brand text-[13px] font-extrabold text-white">{i + 1}</span>
              <b className="mt-2.5 block text-[15px] font-extrabold leading-snug">{s.t}</b>
              <p className="mt-1.5 text-[13.5px] leading-relaxed text-muted">{s.d}</p>
            </li>
          ))}
        </ol>
      </section>

      <section className="mt-14" aria-labelledby="tips">
        <h2 id="tips" className="sec-title text-[1.0625rem] font-extrabold">이렇게 물으면 잘 찾습니다</h2>
        <ul className="mt-4 flex flex-col gap-2">
          {EXAMPLES.map((e) => (
            <li key={e.q} className="card flex flex-col gap-0.5 px-4 py-3 sm:flex-row sm:items-baseline sm:gap-3">
              <b className="shrink-0 text-[14.5px] text-brand">“{e.q}”</b>
              <span className="text-[13.5px] leading-relaxed text-muted">{e.why}</span>
            </li>
          ))}
        </ul>
      </section>

      <section className="mt-14" aria-labelledby="care">
        <h2 id="care" className="sec-title text-[1.0625rem] font-extrabold">꼭 알아 두세요</h2>
        <ul className="mt-4 list-disc space-y-2 pl-5 text-[14.5px] leading-[1.8] text-ink2">
          <li>AI 답은 안내입니다. <b>자격 요건·금액·마감일은 공고 원문</b>이 기준입니다.</li>
          <li>이 사이트에서 직접 신청할 수는 없습니다. 신청은 공고 원문의 방법을 따릅니다.</li>
          <li><b>이름·전화번호·주민번호 같은 개인정보는 적지 마세요.</b> 질문은 답을 만들기 위해 Anthropic(미국)으로 보내집니다. 자세한 것은{" "}
            <Link href="/privacy" className="font-semibold text-brand underline underline-offset-4">개인정보 처리방침</Link>에 있습니다.</li>
          <li>오른쪽 아래 말풍선 단추를 누르면 다른 화면에서도 같은 도우미를 열 수 있습니다.</li>
          <li>원하는 것이 안 나오면{" "}
            <Link href="/search" className="font-semibold text-brand underline underline-offset-4">통합 검색</Link>,{" "}
            <Link href="/#find" className="font-semibold text-brand underline underline-offset-4">내 조건으로 찾기</Link>,{" "}
            <Link href="/map" className="font-semibold text-brand underline underline-offset-4">정책지도</Link>도 써 보세요.</li>
        </ul>
      </section>

      <Faq items={QA} />
    </div>
  );
}
