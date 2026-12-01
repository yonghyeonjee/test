"use client";

import { useEffect, useRef, useState } from "react";

/**
 * "자기소개서 예시 보기"(2026-12-01). 직무별 예시를 처음 누른 사람 때 만들어 저장하고(app/api/cover-letter),
 * 같은 직무의 다른 공고에서는 저장된 것을 바로 보인다. 만드는 중이면 몇 초마다 다시 묻는다(최대 3분).
 */
type State =
  | { s: "idle" } | { s: "loading"; waited: number } | { s: "ready"; body: string }
  | { s: "unavailable" } | { s: "error"; msg: string };

const POLL_MS = 4000;
const GIVE_UP_MS = 3 * 60_000;

export default function CoverLetterSample({ roleKey, roleName }: { roleKey: string; roleName: string }) {
  const [st, setSt] = useState<State>({ s: "idle" });
  const t0 = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);

  const ask = async () => {
    try {
      const r = await fetch(`/api/cover-letter?role=${encodeURIComponent(roleKey)}`, { cache: "no-store" });
      const j = (await r.json()) as { status: string; body?: string; error?: string };
      if (j.status === "ready" && j.body) return setSt({ s: "ready", body: j.body });
      if (j.status === "unavailable") return setSt({ s: "unavailable" });
      if (j.status === "pending") {
        const waited = Date.now() - t0.current;
        if (waited > GIVE_UP_MS) return setSt({ s: "error", msg: "예시를 만드는 데 시간이 오래 걸리고 있습니다. 잠시 뒤 다시 눌러 주세요." });
        setSt({ s: "loading", waited });
        timer.current = setTimeout(() => void ask(), POLL_MS);
        return;
      }
      setSt({ s: "error", msg: j.error ?? "불러오지 못했습니다." });
    } catch {
      setSt({ s: "error", msg: "불러오지 못했습니다. 잠시 뒤 다시 눌러 주세요." });
    }
  };
  const start = () => { t0.current = Date.now(); setSt({ s: "loading", waited: 0 }); void ask(); };

  return (
    <section className="mt-10" aria-labelledby="cover-h">
      <h2 id="cover-h" className="sec-title text-[1.0625rem] font-extrabold">{roleName} 자기소개서 예시</h2>
      {st.s === "idle" && (
        <div className="mt-4">
          <p className="text-[14px] leading-relaxed text-muted">공공기관 자기소개서에 흔한 네 문항(지원 동기·직무 역량·협업·포부)을 이 직무에 맞춰 쓴 예시입니다.</p>
          <button type="button" onClick={start} className="btn btn-ghost mt-3 px-5 py-2.5">자기소개서 예시 보기</button>
        </div>
      )}
      {st.s === "loading" && (
        <p className="mt-4 rounded-card bg-surface2 px-4 py-3 text-[14px] text-ink2" aria-live="polite">
          {st.waited < 6000 ? "불러오는 중입니다…" : "이 직무의 예시를 처음 만들고 있습니다. 1분쯤 걸립니다. 한 번 만들면 다음부터는 바로 보입니다."}
        </p>
      )}
      {st.s === "unavailable" && <p className="mt-4 text-[14px] text-muted">지금은 예시를 볼 수 없습니다.</p>}
      {st.s === "error" && (
        <div className="mt-4">
          <p className="text-[14px] text-alert">{st.msg}</p>
          <button type="button" onClick={start} className="btn btn-ghost mt-3 px-5 py-2.5">다시 보기</button>
        </div>
      )}
      {st.s === "ready" && (
        <div className="card mt-4 p-5">
          {st.body.split(/\n(?=■|▶)/).map((part, i) => {
            const [head, ...rest] = part.trim().split("\n");
            return (
              <div key={i} className={i ? "mt-6" : ""}>
                <h3 className="text-[15px] font-bold text-ink">{head.replace(/^[■▶]\s*/, "")}</h3>
                <p className="mt-2 whitespace-pre-line text-[14.5px] leading-[1.85] text-ink2">{rest.join("\n").trim()}</p>
              </div>
            );
          })}
          <p className="mt-6 rounded-[10px] bg-surface2 px-3.5 py-2.5 text-[12.5px] leading-relaxed text-muted">
            AI(Claude)가 직무의 일반적인 내용으로 쓴 예시입니다. [대괄호]는 자기 경험으로 바꿔 쓸 자리입니다.
            그대로 내면 다른 지원자와 겹칠 수 있고, 표절 검사에 걸릴 수 있습니다. 문항과 글자 수는 공고마다 다르니 원문을 따르세요.
          </p>
        </div>
      )}
    </section>
  );
}
