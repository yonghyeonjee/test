import type { Metadata } from "next";
import { Suspense } from "react";
import { GtmNoScript, GtmScript, RouteChange } from "@/components/Gtm";
import SideRailAd from "@/components/SideRailAd";
import { SiteFooter, SiteHeader } from "@/components/SiteChrome";
import { WRAP } from "@/lib/nav";
import VisitTracker from "@/components/VisitTracker";
import { HotkeyFocus, ScrollProgress, SpotlightFx, TouchFx } from "@/components/Motion";
import Tutorial from "@/components/Tutorial";
import FloatingMenu from "@/components/FloatingMenu";
import Helper from "@/components/Helper";
import Toaster from "@/components/Toast";
import { unstable_cache } from "next/cache";
import { getSigunguIndex } from "@/lib/db";
import { getSiteConfig } from "@/lib/settings";
import "./globals.css";
import { OG_IMAGE, OLD_NAME, SITE_NAME, SITE_URL } from "@/lib/seo";

const BASE: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: `${SITE_NAME} — 정부지원금·청년지원금 조회, 로그인 없이 내 조건으로`,
    template: `%s | ${SITE_NAME}`,
  },
  description:
    `${SITE_NAME}은 사는 지역과 나이만 넣으면 받을 수 있는 정부지원금·복지서비스를 찾아 주는 곳입니다. ` +
    "회원가입도 주민등록번호도 필요 없습니다.",
  keywords: [
    SITE_NAME, OLD_NAME, "정부지원금", "청년지원금", "복지서비스", "국민취업지원제도", "청년정책",
    "정부지원금 조회", "지원금 찾기", "지자체 지원금", "소상공인 지원사업",
  ],
  applicationName: SITE_NAME,
  // 작성자·발행자가 비어 있다고 점검 도구가 지적했다. 사이트 자체가 둘 다다.
  authors: [{ name: SITE_NAME, url: SITE_URL }],
  creator: SITE_NAME,
  publisher: SITE_NAME,
  openGraph: {
    type: "website",
    siteName: SITE_NAME,
    locale: "ko_KR",
    url: SITE_URL,
    title: `${SITE_NAME} — 내가 받을 수 있는 정부지원금, 로그인 없이 확인하세요`,
    description:
      `${SITE_NAME}에서 지역·나이·상황만 고르면 해당될 수 있는 지원금과 복지서비스를 찾아드립니다.`,
    // 메타데이터를 따로 주지 않은 쪽도 그림 없는 카드가 되지 않게. 쪽마다 그림은 withOg 가 단다.
    images: [{ url: OG_IMAGE, width: 1200, height: 630, alt: SITE_NAME }],
  },
  twitter: { card: "summary_large_image", images: [OG_IMAGE] },
  robots: { index: true, follow: true },
  formatDetection: { telephone: false },
};

const SITE_JSONLD = {
  "@context": "https://schema.org",
  "@graph": [
    {
      "@type": "WebSite",
      "@id": `${SITE_URL}/#website`,
      url: SITE_URL,
      name: SITE_NAME,
      alternateName: [OLD_NAME, `${SITE_NAME} 정부지원금`, "정부지원금 조회"],
      inLanguage: "ko-KR",
      description:
        "전국 지자체와 중앙부처의 정부지원금·복지서비스를 사는 곳과 나이로 찾아 주는 곳.",
      publisher: { "@id": `${SITE_URL}/#org` },
      potentialAction: {
        "@type": "SearchAction",
        target: { "@type": "EntryPoint", urlTemplate: `${SITE_URL}/search?q={search_term_string}` },
        "query-input": "required name=search_term_string",
      },
    },
    {
      "@type": "Organization",
      "@id": `${SITE_URL}/#org`,
      name: SITE_NAME,
      url: SITE_URL,
      logo: { "@type": "ImageObject", url: `${SITE_URL}/icon.png` },
      // 같은 운영자가 쓰는 블로그. 사이트 밖에서도 같은 이름으로 활동한다는 표시(2026-10-30).
      sameAs: ["https://abcfact.tistory.com"],
    },
  ],
};

/** 관리자 설정(SEO)을 합쳐 낸다. 확인 토큰·설명·색인 여부가 여기서 바뀐다. */
export async function generateMetadata(): Promise<Metadata> {
  const { seo } = await getSiteConfig();
  const other: Record<string, string> = {};
  if (seo.naver) other["naver-site-verification"] = seo.naver;
  if (seo.bing) other["msvalidate.01"] = seo.bing;
  return {
    ...BASE,
    description: seo.description.trim() || BASE.description,
    keywords: seo.keywords.trim()
      ? seo.keywords.split(",").map((k) => k.trim()).filter(Boolean)
      : BASE.keywords,
    robots: seo.index ? { index: true, follow: true } : { index: false, follow: false },
    verification: { ...(seo.google ? { google: seo.google } : {}), other },
  };
}

/**
 * 머리말 검색창이 쓰는 시군구 색인. 어느 화면에서든 필요해 레이아웃에서
 * 받되, 한 시간 캐시로 두어 매 요청마다 DB 를 두드리지 않는다. 못 읽으면
 * 빈 색인 — 검색창은 그대로 뜨고 지역만 못 알아듣는다.
 */
const cachedIndex = unstable_cache(
  async () => {
    try {
      return Object.fromEntries(await getSigunguIndex());
    } catch {
      return {} as Record<string, { sido: string; full: string }>;
    }
  },
  ["sgg-index"],
  { revalidate: 3600 },
);

const FONT_CSS = "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css";

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  const index = await cachedIndex();
  return (
    <html lang="ko">
      <head>
        {/* 글꼴 CSS 를 렌더를 막지 않게 받는다(2026-10-21). <link rel="stylesheet"> 로 두면 휴대폰에서 첫 그리기가
            0.8초 멈췄다(Lighthouse). preload 로 먼저 받고, 스크립트로 stylesheet 를 단다 — 받는 동안은 시스템 고딕으로
            보이고(Pretendard CSS 가 font-display: swap) 받는 즉시 바뀐다. 스크립트가 꺼진 브라우저는 noscript 로. */}
        <link rel="preconnect" href="https://cdn.jsdelivr.net" crossOrigin="" />
        <link rel="preload" as="style" href={FONT_CSS} />
        <script dangerouslySetInnerHTML={{ __html: `(function(){var l=document.createElement('link');l.rel='stylesheet';l.href=${JSON.stringify(FONT_CSS)};document.head.appendChild(l)})()` }} />
        <noscript><link rel="stylesheet" href={FONT_CSS} /></noscript>
        {/* 큰 화면 보기 설정을 첫 페인트 전에 적용한다. 없으면 글자가
            커졌다 작아지는 깜빡임이 보인다. */}
        <script
          dangerouslySetInnerHTML={{
            __html:
              // 글자 크기 3단계(jw.fs). 예전에 '크게'를 켜 둔 사람(jw.big=1)은 2단계로.
              "try{var d=document.documentElement,f=localStorage.getItem('jw.fs');" +
              "if(f!=='1'&&f!=='2'&&f!=='3')f=localStorage.getItem('jw.big')==='1'?'2':'1';" +
              "d.setAttribute('data-fs',f);if(f!=='1')d.classList.add('big')}catch(e){}",
          }}
        />
      </head>
      <body>
        {/*
          검색엔진에 "이 사이트의 이름은 나라지원"이라고 알려 준다.
          이름이 흔한 말이라(나라 + 지원) 정부24 같은 데에 묻혀 2026-10-08 에 K 를 붙였다가, 2026-12-26 에 다시
          "나라지원"으로 돌렸다(주인 결정). 그사이 쓰던 "K나라지원"은 alternateName 으로 남긴다. 검색창 표시(SearchAction)도 같이 신청해 둔다.
        */}
        <script
          type="application/ld+json"
          dangerouslySetInnerHTML={{ __html: JSON.stringify(SITE_JSONLD) }}
        />
        <GtmNoScript />
        <GtmScript />
        <Suspense fallback={null}>
          <RouteChange />
        </Suspense>

        <a href="#main" className="skip">본문으로 건너뛰기</a>
        <VisitTracker />
        {/* 머리말·꼬리말은 화면 폭 전체 띠, 본문만 기둥 폭. */}
        <SiteHeader index={index} />
        <div className={WRAP}>
          <main id="main">{children}</main>
        </div>
        <SiteFooter />
        <FloatingMenu />
        <Helper />
        <Toaster />
        <HotkeyFocus />
        <ScrollProgress />
        <SpotlightFx />
        <TouchFx />
        <Tutorial />
        <SideRailAd />
      </body>
    </html>
  );
}
