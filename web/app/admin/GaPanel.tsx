"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import type { Row } from "@/lib/ga";
import { gaClear, gaReport, gaSave, type GaReport } from "./gaActions";

/**
 * GA 칸(2026-12-17). 연결 전: 속성 ID + 서비스 계정 JSON 을 넣는 칸과 순서 안내. 연결 뒤: 기간을 고르면 GA4 숫자.
 * 키는 서버에만 있다. 여기 내려오는 것은 서비스 계정 이메일과 속성 ID 뿐.
 */

const EVENT_KO: Record<string, string> = {
  page_view: "페이지 보기", page_view_spa: "화면 이동", session_start: "세션 시작", first_visit: "첫 방문", user_engagement: "참여",
  scroll: "스크롤", click: "외부 링크 클릭", search_submit: "검색", search_result: "검색 결과", apply_click: "원문으로 이동(신청)",
  save_condition: "조건 저장", copy_link: "링크 복사", affiliate_click: "교재 링크 클릭", share: "공유", account_create: "계정 만들기", account_login: "로그인",
  form_start: "양식 시작", form_submit: "양식 제출", file_download: "파일 받기", video_start: "동영상 시작",
};

const n = (v: number) => Math.round(v).toLocaleString("ko-KR");
const pct = (v: number) => `${(v * 100).toFixed(0)}%`;
const sec = (v: number) => (v >= 60 ? `${Math.floor(v / 60)}분 ${Math.round(v % 60)}초` : `${Math.round(v)}초`);
const day = (s: string) => `${s.slice(4, 6)}.${s.slice(6, 8)}`;
const path = (s: string) => { try { return decodeURIComponent(s); } catch { return s; } };

function Table({ title, note, head, rows, fmt }: { title: string; note?: string; head: string[]; rows: Row[]; fmt: (r: Row) => (string | number)[] }) {
  return (
    <div className="min-w-0">
      <h3 className="text-[13px] font-bold">{title}{note && <span className="ml-1.5 font-normal text-faint">{note}</span>}</h3>
      {rows.length === 0 ? <p className="mt-2 text-[13px] text-muted">없습니다.</p> : (
        <div className="mt-2 overflow-x-auto">
          <table className="num w-full text-[12.5px]">
            <thead><tr className="text-left text-faint">{head.map((h, i) => <th key={i} className={`py-1 font-normal ${i ? "text-right" : ""}`}>{h}</th>)}</tr></thead>
            <tbody>
              {rows.map((r, i) => (
                <tr key={i} className="border-t border-line">
                  {fmt(r).map((c, k) => <td key={k} className={`py-1 ${k ? "whitespace-nowrap pl-3 text-right" : "max-w-[18rem] break-all"}`}>{c}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function Connect({ email }: { email?: string }) {
  const router = useRouter();
  const [prop, setProp] = useState("");
  const [json, setJson] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <ol className="list-decimal space-y-1.5 pl-5 text-[13px] leading-relaxed text-ink2">
        <li><a className="text-brand underline underline-offset-2" href="https://console.cloud.google.com/apis/library/analyticsdata.googleapis.com" target="_blank" rel="noopener noreferrer">Google Cloud 콘솔</a>에서 프로젝트를 고르고 <b>Google Analytics Data API</b> 를 사용 설정합니다.</li>
        <li><a className="text-brand underline underline-offset-2" href="https://console.cloud.google.com/iam-admin/serviceaccounts" target="_blank" rel="noopener noreferrer">서비스 계정</a>을 하나 만들고 → 키 → 키 추가 → <b>JSON</b> 을 받습니다.</li>
        <li><a className="text-brand underline underline-offset-2" href="https://analytics.google.com/analytics/web/#/admin" target="_blank" rel="noopener noreferrer">GA 관리</a> → 속성 액세스 관리 → <b>+</b> → 서비스 계정 이메일(…@…iam.gserviceaccount.com)을 <b>뷰어</b>로 추가합니다.</li>
        <li>GA 관리 → 속성 설정의 <b>속성 ID</b>(숫자)와 JSON 파일 내용 전체를 오른쪽에 넣고 저장합니다.</li>
        <li className="text-muted">키는 관리자만 읽는 표에 두고 화면에는 다시 보이지 않습니다. 사이트에 붙은 GA 는 G-4T7PRTTEEK(GTM-WGBNM8PK 안)입니다.</li>
      </ol>
      <form className="grid gap-2" onSubmit={async (e) => {
        e.preventDefault(); setBusy(true); setMsg("");
        const r = await gaSave(prop, json).catch(() => ({ error: "저장하지 못했습니다." }));
        setBusy(false);
        if (r.error) setMsg(r.error); else { setJson(""); router.refresh(); }
      }}>
        {email && <p className="text-xs text-muted">지금 연결: {email} — 새로 넣으면 바뀝니다.</p>}
        <input value={prop} onChange={(e) => setProp(e.target.value)} placeholder="속성 ID (예: 412345678)" inputMode="numeric"
          className="rounded-ctl border border-line px-2.5 py-1.5 text-[13.5px]" />
        <textarea value={json} onChange={(e) => setJson(e.target.value)} rows={6} placeholder='서비스 계정 JSON 전체 ({"type": "service_account", ...})'
          className="rounded-ctl border border-line px-2.5 py-1.5 font-mono text-[12px]" autoComplete="off" spellCheck={false} />
        <div className="flex items-center gap-2">
          <button disabled={busy || !prop || !json} className="rounded-ctl bg-brand px-3 py-1.5 text-xs font-semibold text-white disabled:opacity-50">{busy ? "저장 중…" : "연결 저장"}</button>
          {msg && <span className="text-xs text-red-600">{msg}</span>}
        </div>
      </form>
    </div>
  );
}

export default function GaPanel({ conn }: { conn: { property: string; email: string } | null }) {
  const router = useRouter();
  const [days, setDays] = useState(7);
  const [r, setR] = useState<GaReport | null>(null);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const [edit, setEdit] = useState(false);

  useEffect(() => {
    if (!conn) return;
    let live = true;
    setBusy(true); setErr("");
    gaReport(days).then((x) => { if (!live) return; setR(x.r); setErr(x.error ?? ""); })
      .catch(() => live && setErr("읽지 못했습니다."))
      .finally(() => live && setBusy(false));
    return () => { live = false; };
  }, [conn, days]);

  if (!conn || edit) return <Connect email={conn?.email} />;

  const max = Math.max(1, ...(r?.daily ?? []).map((x) => x.m[0]));
  return (
    <div className="grid gap-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-1">
          {[1, 7, 28, 90].map((d) => (
            <button key={d} type="button" onClick={() => setDays(d)}
              className={`rounded-pill px-3 py-1 text-xs font-semibold ${days === d ? "bg-ink text-white" : "border border-line text-muted hover:text-ink"}`}>
              {d === 1 ? "오늘" : `${d}일`}
            </button>
          ))}
        </div>
        <span className="text-xs text-faint">
          속성 {conn.property} · {conn.email}
          <button type="button" onClick={() => setEdit(true)} className="ml-2 underline">바꾸기</button>
          <button type="button" onClick={async () => { if (confirm("GA 연결을 지울까요? (GA 쪽 데이터는 그대로입니다)")) { await gaClear(); router.refresh(); } }} className="ml-2 underline">연결 끊기</button>
        </span>
      </div>

      {err && <p className="rounded-ctl bg-red-50 p-3 text-[13px] text-red-700">{err}</p>}
      {busy && !r && <p className="text-[13px] text-muted">GA 에서 읽는 중…</p>}

      {r && (
        <>
          <div className={`grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7 ${busy ? "opacity-60" : ""}`}>
            {[
              ["지금 접속", r.now == null ? "—" : n(r.now)],
              ["사용자", n(r.sum.users)], ["새 사용자", n(r.sum.newUsers)], ["세션", n(r.sum.sessions)],
              ["페이지뷰", n(r.sum.views)], ["참여율", pct(r.sum.engaged)], ["평균 세션", sec(r.sum.avgSec)],
            ].map(([k, v]) => (
              <div key={k} className="rounded-ctl border border-line px-3 py-2">
                <div className="text-[11.5px] text-faint">{k}</div>
                <div className="num text-[17px] font-extrabold">{v}</div>
              </div>
            ))}
          </div>

          {r.daily.length > 1 && (
            <div>
              <h3 className="text-[13px] font-bold">날짜별 사용자</h3>
              <div className="mt-2 flex h-28 items-end gap-[2px]">
                {r.daily.map((x) => (
                  <div key={x.d[0]} className="group relative flex-1" title={`${day(x.d[0])} 사용자 ${n(x.m[0])} · 세션 ${n(x.m[1])} · 페이지뷰 ${n(x.m[2])}`}>
                    <div className="rounded-t-[3px] bg-brand/75 group-hover:bg-brand" style={{ height: `${Math.max(2, (x.m[0] / max) * 104)}px` }} />
                  </div>
                ))}
              </div>
              <div className="mt-1 flex justify-between text-[11px] text-faint"><span>{day(r.daily[0].d[0])}</span><span>{day(r.daily[r.daily.length - 1].d[0])}</span></div>
            </div>
          )}

          <div className="grid gap-5 md:grid-cols-2">
            <Table title="유입 채널" head={["채널", "세션", "사용자", "참여율"]} rows={r.channel} fmt={(x) => [x.d[0], n(x.m[0]), n(x.m[1]), pct(x.m[2])]} />
            <Table title="소스 / 매체" head={["소스 / 매체", "세션", "사용자"]} rows={r.srcMed} fmt={(x) => [x.d[0], n(x.m[0]), n(x.m[1])]} />
            <Table title="구글 검색으로 들어온 페이지" note="google / organic" head={["방문 페이지", "세션", "사용자"]} rows={r.googleLanding} fmt={(x) => [path(x.d[0]), n(x.m[0]), n(x.m[1])]} />
            <Table title="방문 시작 페이지" head={["페이지", "세션", "사용자", "참여율"]} rows={r.landing} fmt={(x) => [path(x.d[0]), n(x.m[0]), n(x.m[1]), pct(x.m[2])]} />
            <Table title="많이 본 페이지" head={["페이지", "페이지뷰", "사용자"]} rows={r.pages} fmt={(x) => [path(x.d[0]), n(x.m[0]), n(x.m[1])]} />
            <Table title="이벤트" note="검색·신청 클릭·저장 등" head={["이벤트", "횟수", "사용자"]} rows={r.events}
              fmt={(x) => [EVENT_KO[x.d[0]] ? `${EVENT_KO[x.d[0]]} (${x.d[0]})` : x.d[0], n(x.m[0]), n(x.m[1])]} />
            <Table title="기기" head={["기기", "사용자", "세션"]} rows={r.device} fmt={(x) => [({ mobile: "휴대폰", desktop: "PC", tablet: "태블릿" } as Record<string, string>)[x.d[0]] ?? x.d[0], n(x.m[0]), n(x.m[1])]} />
            <Table title="지역" head={["시·도", "사용자"]} rows={r.region} fmt={(x) => [x.d[0], n(x.m[0])]} />
          </div>
          <p className="text-xs text-faint">GA4 데이터 API. 오늘 숫자는 몇 시간 늦게 채워집니다. 사이트 자체 통계(위 "통계")와는 세는 방식이 달라 숫자가 다릅니다.</p>
        </>
      )}
    </div>
  );
}
