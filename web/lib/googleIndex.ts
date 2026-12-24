import type { Metadata } from "next";

/**
 * 구글에만 적용하는 색인 규칙(2026-12-24, 사용자 결정).
 *
 * 10/10 뒤로 사이트가 통째로 구글 색인에서 빠졌고 11/16 정리 뒤에도 돌아오지 않았다. 같은 틀로 옮긴 상세 쪽이 색인 대상의
 * 대부분이라, 구글에는 허브·직접 쓴 글·우리가 센 자료가 많은 쪽 300쪽 안팎만 남긴다. 네이버·다음·빙은 유입이 있으니 그대로 둔다.
 *
 * robots 메타는 손대지 않고 <meta name="googlebot"> 을 하나 더 단다. 구글은 둘 가운데 더 엄격한 쪽을 따르고 다른 검색엔진은
 * 이 이름을 읽지 않는다. robots.googleBot 으로 적으면 robots 값까지 다시 적어야 해서 관리자의 색인 설정(app/layout)을
 * 덮는다 — 그래서 other 로 적는다. X-Robots-Tag 머리글은 다른 봇이 잘못 읽을 수 있어 쓰지 않는다.
 *
 * 되돌리려면 googleOnly 가 늘 {} 를 돌려주게 하면 된다.
 */
export const googleOnly = (keep: boolean): Pick<Metadata, "other"> =>
  keep ? {} : { other: { googlebot: "noindex,follow" } };

/** 구글에 남기는 자격증: 최근 두 해 응시자(2026-12-24 기준 78종목). */
export const GOOGLE_LICENSE_MIN = 20000;
/** 구글에 남기는 기관 채용 쪽: 최근 365일 공고 수(2026-12-24 기준 21곳). */
export const GOOGLE_ORG_MIN = 100;
