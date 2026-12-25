import type { Metadata } from "next";
import Link from "next/link";
import Faq from "@/components/Faq";
import GuideBanner from "@/components/GuideBanner";
import JsonLd from "@/components/JsonLd";
import { IllusMap } from "@/components/Illus";
import PageBanner from "@/components/PageBanner";
import PolicyMap from "@/components/PolicyMap";
import RelatedLinks from "@/components/RelatedLinks";
import { SIDO_SHORT } from "@/lib/geo";
import { getPublicOrgs, govOffices, orgGroup } from "@/lib/govData";
import { EMPTY_MAP, getMapData, listItems, liteOf } from "@/lib/mapData";
import type { OrgRow } from "@/lib/mapShape";
import { blogIndexRelated } from "@/lib/related";
import { pageGraph } from "@/lib/schema";
import { brandKeys, withOg } from "@/lib/seo";

/**
 * 정책지도. 시·군·구마다 지금 접수 중인 지원사업·채용을 점으로 놓고, 내 위치를
 * 켜면 가까운 순으로 본다. 점을 누르면 요약, 제목을 누르면 상세.
 *
 * 쪽 자체는 한 시간에 한 번 만든다. 주소의 ?kind= ?lat= ?lng= 는 지도 쪽(클라이언트)
 * 에서 붙은 뒤 읽어, 쪽이 요청마다 그려지지 않게 한다. 쪽에는 점만 싣고 요약은
 * /api/map/items 에서 받는다.
 */
export const revalidate = 3600;

const DESC =
  "시·군·구마다 지금 접수 중인 정부 지원사업과 공공기관 채용을 지도에 놓았습니다. " +
  "내 위치를 켜면 가까운 순으로 보고, 반경으로 거르고, 눌러서 요약을 봅니다. 찾아가야 할 때 길찾기까지.";

export const metadata: Metadata = withOg({
  title: "정책지도 — 내 주변 지원금·공공기관 채용을 지도에서 찾기",
  description: DESC,
  keywords: [
    ...brandKeys("정책지도", "지원금 지도"),
    "내 주변 지원금", "우리 동네 지원금 지도", "근처 공공기관 채용", "지역별 정책 지도", "지원사업 지도", "시군구 지원금",
  ],
  alternates: { canonical: "/map" },
});

export default async function MapPage() {
  const [data, pubOrgs] = await Promise.all([getMapData().catch(() => EMPTY_MAP), getPublicOrgs().catch(() => [])]);
  // 관공서·공공기관 핀(2026-10-21): 공공기관(잡알리오 공공기관 정보, 좌표 있는 것)과 시·군·구청 청사. 실제 위치다.
  const orgs: OrgRow[] = [
    ...pubOrgs.filter((o) => o.lat && o.lng && o.sido).map((o): OrgRow =>
      [`org|${o.id}`, o.name, orgGroup(o.kind), +o.lat!.toFixed(5), +o.lng!.toFixed(5), o.sido!, o.sigungu, o.address ?? "", o.id]),
    ...govOffices().map((o): OrgRow => [o.key, o.name, o.kind, o.lat, o.lng, o.sido, o.sgg || null, o.address, null]),
  ];
  // 시·도별 묶음 — 자바스크립트 없이도 읽을 수 있는 본문이고, 검색엔진이 읽는 것도 이것이다.
  const bySido = new Map<string, { w: number; b: number; j: number; places: number }>();
  for (const p of data.programs) {
    const c = bySido.get(p.sido) ?? { w: 0, b: 0, j: 0, places: 0 };
    c.w += p.nW; c.b += p.nB; c.places += p.sigungu ? 1 : 0; bySido.set(p.sido, c);
  }
  for (const p of data.jobs) {
    const c = bySido.get(p.sido) ?? { w: 0, b: 0, j: 0, places: 0 };
    c.j += p.n; bySido.set(p.sido, c);
  }
  const sidos = [...bySido.entries()].sort((a, b) => (b[1].w + b[1].b + b[1].j) - (a[1].w + a[1].b + a[1].j));
  const totalP = data.programs.reduce((a, p) => a + p.n, 0);
  const totalJ = data.jobs.reduce((a, p) => a + p.n, 0);

  return (
    <div className="pb-4">
      <JsonLd
        data={pageGraph({
          path: "/map",
          name: "정책지도 — 내 주변 지원금과 채용",
          description: DESC,
          // 자바스크립트 없이 읽히는 "시·도별로 보기" 목록.
          items: sidos.map(([sido]) => ({ name: SIDO_SHORT[sido] ?? sido, path: `/area/${encodeURIComponent(sido)}` })),
        })}
      />
      <PageBanner tone="red"
        eyebrow="정책지도"
        title="내 주변 지원금과 채용, 지도에서"
        sub="시·군·구마다 지금 접수 중인 지원사업과 공공기관 채용을 지도에 놓았습니다. 가까이 확대하면 읍·면·동 행정복지센터까지 보이고, 내 위치를 켜면 가까운 순으로 봅니다."
        art={<IllusMap />}
      />

      <PolicyMap data={liteOf(data)} orgs={orgs} initial={listItems(data, "programs", { sort: "end", limit: 20 })} />

      <section className="mt-14">
        <h2 className="sec-title text-[1.0625rem] font-extrabold">시·도별로 보기</h2>
        <p className="mt-2 text-[13.5px] leading-relaxed text-muted">
          지도에 올린 것은 접수 중인 지원사업 <b className="num text-ink2">{totalP.toLocaleString("ko-KR")}건</b>과
          채용 <b className="num text-ink2">{totalJ.toLocaleString("ko-KR")}건</b>입니다.
          지역이 정해지지 않은 전국 공통 사업 {data.nationwide.toLocaleString("ko-KR")}건은{" "}
          <Link href="/policies" className="font-semibold text-brand underline underline-offset-4">정책 전체</Link>에서,
          근무 지역이 적히지 않은 채용 {data.jobsNoPlace.toLocaleString("ko-KR")}건은{" "}
          <Link href="/jobs" className="font-semibold text-brand underline underline-offset-4">채용 목록</Link>에서 보세요.
        </p>
        <ul className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
          {sidos.map(([sido, c]) => (
            <li key={sido}>
              <Link href={`/area/${encodeURIComponent(sido)}`}
                    className="card card-link block px-4 py-3">
                <b className="block text-[15px]">{SIDO_SHORT[sido] ?? sido}</b>
                <span className="num mt-0.5 block text-[12.5px] text-muted">
                  복지 {c.w} · 기업 {c.b} · 채용 {c.j}
                </span>
                {c.places > 0 && <span className="num mt-0.5 block text-[12px] text-faint">{c.places}개 시·군·구</span>}
              </Link>
            </li>
          ))}
        </ul>
      </section>

      <section className="mt-14">
        <h2 className="sec-title text-[1.0625rem] font-extrabold">이 지도를 읽는 법</h2>
        {/* 2026-12-26 지도를 만든 방식 설명은 방문자에게 필요 없어 빼고, 알아 둘 것만 남겼다. */}
        <div className="mt-4 space-y-2 text-[15px] leading-[1.85] text-ink2">
          <p>점은 시·군·구 가운데에 표시됩니다. 거리는 직선거리라 실제 이동 거리와 다릅니다.</p>
          <p>
            내 위치는 이 브라우저에만 저장됩니다. 가까운 곳을 찾을 때 약 100m 단위로 줄인 좌표를 서버에 보내지만,
            서버는 그 좌표를 저장하지 않습니다. 위치를 허용하지 않아도 지역을 골라 볼 수 있습니다.
          </p>
          <p className="text-[13px] text-muted">
            행정복지센터·청사 위치 자료 <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer" className="underline underline-offset-4">© OpenStreetMap 기여자</a>(ODbL).
            찾아가기 전에 지도 앱에서 확인하세요.
          </p>
        </div>
      </section>

      <Faq
        items={[
          { q: "점의 크기는 무엇인가요?", a: "그 시·군·구에서 지금 접수 중인 공고 수입니다. 많을수록 큽니다. 마감된 공고는 세지 않습니다." },
          { q: "우리 동네가 지도에 없어요.", a: "지금 접수 중인 공고가 하나도 없는 시·군·구는 점이 없습니다. 상시 접수 사업은 포함되니, 정말 없다면 시·도 단위 사업(흐린 점)이나 전국 공통 사업을 보세요." },
          { q: "거리가 실제와 달라요.", a: "구역 가운데 기준 직선거리라서 그렇습니다. 넓은 군 지역은 청사와 10~20km 차이가 날 수 있습니다. 길찾기는 카카오맵·네이버지도 단추로 확인하세요." },
          { q: "동 단위로는 안 보이나요?", a: "가까이 확대하거나 위에서 읍·면·동까지 고르면 동마다 행정복지센터 핀이 나옵니다. 공고 자체는 주소가 없어 시·군·구 단위로 묶여 있고, 동 이름이 분명히 적힌 공고만 동 핀에 붙습니다." },
          { q: "일정을 캘린더에 넣고 싶어요.", a: "공고 상세 화면과 자격증 시험 일정에 '구글 캘린더'와 '.ics 내려받기' 단추가 있습니다. 구글은 바로 열리고, 애플·아웃룩·네이버는 .ics 파일을 열면 됩니다." },
        ]}
      />

      <GuideBanner />
      <RelatedLinks items={blogIndexRelated()} />
    </div>
  );
}
