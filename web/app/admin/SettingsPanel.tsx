"use client";

import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";
import { refreshCache, saveSetting, saveStatsLab } from "./actions";

function Field({ label, hint, name, initial, wide }: {
  label: string; hint: string; name: string; initial: string; wide?: boolean;
}) {
  const [v, setV] = useState(initial);
  const [msg, setMsg] = useState("");
  const [pending, start] = useTransition();

  return (
    <div className={wide ? "sm:col-span-2" : ""}>
      <label className="block text-xs font-bold text-muted">{label}</label>
      <p className="mt-0.5 text-xs text-faint">{hint}</p>
      <div className="mt-1.5 flex gap-2">
        <input
          value={v}
          onChange={(e) => setV(e.target.value)}
          className="w-full rounded-ctl border border-line px-3.5 py-2 text-sm
                     outline-none focus:border-brand"
        />
        <button
          onClick={() =>
            start(async () => {
              const r = await saveSetting(name, v);
              setMsg(r.error ?? "저장했습니다");
              setTimeout(() => setMsg(""), 2500);
            })
          }
          disabled={pending}
          className="btn btn-ghost shrink-0 px-4 py-2"
        >
          저장
        </button>
      </div>
      {msg && <p className="mt-1.5 text-xs text-brand">{msg}</p>}
    </div>
  );
}

/**
 * 분석 도구 켜기(2026-12-26). 켜면 관리자 메뉴에 "분석" 탭이 생긴다. 평소에는 꺼 두고 볼 때만 켠다 —
 * 꺼 두면 탭도, 자료 읽기도 없다. 켜 두어도 "불러오기"를 눌러야 읽는다.
 */
function LabSwitch({ initial }: { initial: boolean }) {
  const router = useRouter();
  const [on, setOn] = useState(initial);
  const [msg, setMsg] = useState("");
  const [pending, start] = useTransition();
  return (
    <div className="mt-6 border-t border-line pt-4">
      <h3 className="text-xs font-bold text-muted">분석 도구</h3>
      <p className="mt-0.5 text-xs leading-relaxed text-faint">
        방문·검색 기록을 두 기준으로 겹쳐 나눠 보는 도구입니다(채널 × 도착 화면, 요일 × 시간대 같은 식). 켜면 위 메뉴에 분석 탭이 생기고,
        그 안에서 불러오기를 누를 때만 자료를 읽습니다. 꺼 두면 아무것도 읽지 않습니다.
      </p>
      <div className="mt-2 flex flex-wrap items-center gap-3">
        <button
          type="button" role="switch" aria-checked={on} disabled={pending}
          onClick={() =>
            start(async () => {
              const next = !on;
              const r = await saveStatsLab(next);
              if (r.error) { setMsg(r.error); return; }
              setOn(next);
              setMsg(next ? "켰습니다." : "껐습니다.");
              router.refresh();
            })
          }
          className={`rounded-pill px-4 py-1.5 text-[13px] font-semibold transition-colors disabled:opacity-50 ${on ? "bg-brand text-white" : "bg-ground text-ink2 hover:bg-brandSoft hover:text-brand"}`}
        >
          {on ? "켜짐 — 눌러서 끄기" : "꺼짐 — 눌러서 켜기"}
        </button>
        {on && <a href="#a-lab" className="text-[13px] font-semibold text-brand underline-offset-2 hover:underline">분석 탭 열기</a>}
        {msg && <span className="text-xs text-brand">{msg}</span>}
      </div>
    </div>
  );
}

export default function SettingsPanel({ closingDays, newDays, notice, lab = false }: {
  closingDays: string; newDays: string; notice: string; lab?: boolean;
}) {
  const [pending, start] = useTransition();
  const [msg, setMsg] = useState("");

  return (
    <section className="card mt-6 p-5">
      <h2 className="text-sm font-bold">운영 설정</h2>
      <div className="mt-4 grid gap-5 sm:grid-cols-2">
        <Field label="마감임박 기준" hint="며칠 이내를 마감임박으로 볼지"
               name="closing_days" initial={closingDays} />
        <Field label="신규 기준" hint="며칠 이내 수집분을 새 사업으로 볼지"
               name="new_days" initial={newDays} />
        <Field label="상단 공지" hint="비워두면 표시하지 않습니다" wide
               name="notice" initial={notice} />
      </div>

      <div className="mt-6 border-t border-line pt-4">
        <button
          onClick={() =>
            start(async () => {
              await refreshCache();
              setMsg("캐시를 비웠습니다. 새로고침하면 반영됩니다.");
              setTimeout(() => setMsg(""), 3000);
            })
          }
          disabled={pending}
          className="btn btn-ghost"
        >
          화면 캐시 즉시 갱신
        </button>
        {msg && <p className="mt-2 text-xs text-brand">{msg}</p>}
      </div>

      <LabSwitch initial={lab} />
    </section>
  );
}
