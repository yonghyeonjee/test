"use client";

import { Fragment, useEffect, useRef, useState } from "react";

/**
 * "자기소개서 예시 보기"(2026-12-01). 기관·직무별 예시를 처음 누른 사람 때 만들어 저장하고(app/api/cover-letter),
 * 같은 기관의 같은 직무 공고에서는 저장된 것을 바로 보인다. 만드는 중이면 몇 초마다 다시 묻는다(최대 4분).
 */
type State =
  | { s: "idle" } | { s: "loading"; waited: number } | { s: "ready"; body: string }
  | { s: "unavailable" } | { s: "error"; msg: string };

const POLL_MS = 5000;
const GIVE_UP_MS = 4 * 60_000;

/** 받침이 있으면 "이", 없으면 "가"(lib/faq 의 josa 는 서버 모듈을 끌어와 여기서 쓰지 않는다). */
function iGa(word: string) {
  const c = word.trim().slice(-1).charCodeAt(0);
  return c >= 0xac00 && c <= 0xd7a3 && (c - 0xac00) % 28 !== 0 ? "이" : "가";
}

/** 글 안의 주소를 누를 수 있게. */
function Linked({ text }: { text: string }) {
  const parts = text.split(/(https?:\/\/[^\s)）]+)/g);
  return <>{parts.map((p, i) => (/^https?:\/\//.test(p)
    ? <a key={i} href={p} target="_blank" rel="noopener noreferrer nofollow" className="break-all underline underline-offset-2 hover:text-brand">{p}</a>
    : <Fragment key={i}>{p}</Fragment>))}</>;
}

export default function CoverLetterSample({ jobId, roleName, orgName }: { jobId: string; roleName: string; orgName: string | null }) {
  const [st, setSt] = useState<State>({ s: "idle" });
  const t0 = useRef(0);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  const who = orgName ? `${orgName} ${roleName}` : roleName;

  const ask = async () => {
    try {
      const r = await fetch(`/api/cover-letter?job=${encodeURIComponent(jobId)}`, { cache: "no-store" });
      const j = (await r.json()) as { status: string; body?: string; error?: string };
      if (j.status === "ready" && j.body) return setSt({ s: "ready", body: j.body });
      if (j.status === "unavailable") return setSt({ s: "unavailable" });
      if (j.status === "busy") return setSt({ s: "error", msg: "오늘은 새 예시를 더 만들 수 없습니다. 내일 다시 눌러 주세요." });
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
      <h2 id="cover-h" className="sec-title text-[1.0625rem] font-extrabold">{who} 자기소개서 예시</h2>
      {st.s === "idle" && (
        <div className="mt-4">
          <p className="text-[14px] leading-relaxed text-muted">
            {orgName ? `${orgName}${iGa(orgName)} 실제로 하는 사업과 이 공고의 담당 업무에 맞춰 쓴` : "이 직무에 맞춰 쓴"} 예시입니다.
            공공기관 자기소개서에 흔한 네 문항(지원 동기·직무 역량·협업·포부)과, 어디를 기관에 맞췄는지 근거를 함께 보여 드립니다.
          </p>
          <button type="button" onClick={start} className="btn btn-ghost mt-3 px-5 py-2.5">자기소개서 예시 보기</button>
        </div>
      )}
      {st.s === "loading" && (
        <p className="mt-4 rounded-card bg-surface2 px-4 py-3 text-[14px] leading-relaxed text-ink2" aria-live="polite">
          {st.waited < 6000
            ? "불러오는 중입니다…"
            : "이 기관의 누리집에서 하는 일을 찾아 읽고 예시를 쓰고 있습니다. 1~2분 걸립니다. 한 번 만들면 같은 기관의 같은 직무 공고에서는 바로 보입니다."}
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
            const note = head.startsWith("▶");
            return (
              <div key={i} className={`${i ? "mt-6" : ""} ${note ? "rounded-[12px] bg-surface2 px-4 py-3" : ""}`}>
                <h3 className={`${note ? "text-[13.5px] text-muted" : "text-[15px] text-ink"} font-bold`}>{head.replace(/^[■▶]\s*/, "")}</h3>
                <p className={`mt-2 whitespace-pre-line ${note ? "text-[13.5px] leading-[1.75]" : "text-[14.5px] leading-[1.85]"} text-ink2`}>
                  <Linked text={rest.join("\n").trim()} />
                </p>
              </div>
            );
          })}
          <p className="mt-6 text-[12.5px] leading-relaxed text-muted">
            AI(Claude)가 기관 누리집 등에서 찾은 내용으로 쓴 예시입니다. 기관 정보는 "참고한 곳"에서 직접 확인하세요.
            [대괄호]는 자기 경험으로 바꿔 쓸 자리입니다. 그대로 내면 다른 지원자와 겹치거나 표절 검사에 걸릴 수 있고,
            문항과 글자 수는 공고마다 다르니 원문을 따르세요.
          </p>
        </div>
      )}
    </section>
  );
}
