import { configured, isLoggedIn } from "@/lib/auth";
import LoginForm from "../LoginForm";
import StatsLabGate from "../StatsLabGate";

export const dynamic = "force-dynamic";
export const metadata = { robots: { index: false, follow: false } };

/**
 * 분석 도구(2026-12-26). 방문·검색 기록을 두 기준으로 겹쳐 나눠 본다.
 * 관리자 첫 화면과 떼어 주소를 따로 둔 까닭: 평소에는 아무것도 읽지 않게 하려고. 이 주소를 열 때만 화면 코드를 받고,
 * 그 안에서 "불러오기"를 눌러야 /admin/stats/extract 로 자료를 읽는다. 이 화면 자체는 DB 를 읽지 않는다.
 */
export default function AdminSetting() {
  if (!configured() || !isLoggedIn()) return <LoginForm />;
  return (
    <div>
      <div className="flex items-baseline justify-between">
        <h1 className="text-xl font-extrabold">분석 도구</h1>
        <a href="/admin" className="text-xs font-semibold text-brand underline-offset-2 hover:underline">← 관리자로</a>
      </div>
      <StatsLabGate />
    </div>
  );
}
