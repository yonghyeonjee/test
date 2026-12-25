"use client";

import dynamic from "next/dynamic";

// 분석 도구의 화면 코드는 설정에서 켜 두었을 때만 받는다(2026-12-26). 평소 관리자 화면의 JS 에 얹지 않는다.
const StatsLab = dynamic(() => import("./StatsLab"), {
  ssr: false,
  loading: () => <p className="card mt-4 p-5 text-sm text-faint">분석 도구를 불러오는 중…</p>,
});

export default function StatsLabGate() {
  return <StatsLab />;
}
