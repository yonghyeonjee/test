// 지금 여는지 셈. 화면(app.js)과 시험(open.test.mjs)이 같이 쓴다.
// 시간표 글: 월~일, 공휴일 여덟 칸을 | 로 이은 것("0900-1800|…|1000-1400"). 빈 칸은 그날 시간을 알리지 않았다는 뜻.

const DAY = 864e5;

/** 손님 기기의 시간대와 상관없이 한국 시각으로. */
export function kst(ms) {
  const d = new Date(ms + 9 * 3600e3);
  return { day: d.toISOString().slice(0, 10), dow: d.getUTCDay() || 7, min: d.getUTCHours() * 60 + d.getUTCMinutes() };
}

const mins = (s) => Number(s.slice(0, 2)) * 60 + Number(s.slice(2));

/** 분 → "09:00". 자정에 닫는 것은 "24:00", 자정을 넘긴 것은 다음 날 시각으로. */
export const clock = (m) => (m === 1440 ? "24:00" : `${String(Math.floor((m % 1440) / 60)).padStart(2, "0")}:${String(m % 60).padStart(2, "0")}`);

/** 그 칸의 [여는 분, 닫는 분]. 자정을 넘겨 닫으면 닫는 분이 1440 보다 크다. 23:59 에 닫는다고 적은 곳은 자정까지로 본다. */
export function slot(hours, key) {
  const v = (hours || "").split("|")[key - 1];
  if (!v) return null;
  const [a, b] = v.split("-").map(mins);
  return [a, b === 1439 ? 1440 : b <= a ? b + 1440 : b];
}

/**
 * s: open(영업 중) · soon(30분 안에 닫음) · closed(닫힘) · unknown(모름)
 * holidays: {"2026-12-25": "기독탄신일"}. 공휴일에는 요일 시간을 쓰지 않는다 — 공휴일 칸이 비었으면 모르는 것이다.
 */
export function state(hours, ms, holidays) {
  const now = kst(ms);
  const keyOf = (t) => (holidays[kst(t).day] ? 8 : kst(t).dow);
  // 어제 연 곳이 자정을 넘겨 아직 열려 있나
  const y = slot(hours, keyOf(ms - DAY));
  if (y && now.min < y[1] - 1440) return opened(y[1] - 1440, now.min);
  if (!(hours || "").replace(/\|/g, "")) return { s: "unknown", t: "영업시간 정보 없음" };
  const t = slot(hours, keyOf(ms));
  if (t && now.min < t[0]) return { s: "closed", t: `${clock(t[0])}에 열어요` };
  if (t && now.min < t[1]) return t[0] === 0 && t[1] === 1440 ? { s: "open", t: "24시간 영업" } : opened(t[1], now.min);
  if (!t && holidays[now.day]) return { s: "unknown", t: "공휴일 영업 정보 없음" };
  const next = slot(hours, keyOf(ms + DAY));
  return { s: "closed", t: (t ? "오늘 영업 끝" : "오늘 쉬는 날") + (next ? ` · 내일 ${clock(next[0])}에 열어요` : "") };
}

const opened = (close, now) => ({ s: close - now <= 30 ? "soon" : "open", t: `${clock(close)}까지` });

/** "09:00–18:00". 종일이면 "24시간", 자정을 넘겨 닫으면 "22:00–다음 날 02:00". s 는 slot() 이 준 것. */
export const range = (s) => (s[0] === 0 && s[1] === 1440 ? "24시간" : `${clock(s[0])}–${s[1] > 1440 ? "다음 날 " : ""}${clock(s[1])}`);

/** 오늘(공휴일이면 공휴일 칸) 밤 10시나 그 뒤까지 여는가. 자정을 넘겨 닫는 곳도 든다. build.py LATE 와 같은 시각. */
export function late(hours, ms, holidays) {
  const now = kst(ms);
  const t = slot(hours, holidays[now.day] ? 8 : now.dow);
  return !!t && t[1] >= 1320;
}

/** 두 자리 사이 직선거리(km). */
export function km(a, b, c, d) {
  const r = Math.PI / 180;
  const h = Math.sin(((c - a) * r) / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin(((d - b) * r) / 2) ** 2;
  return 12742 * Math.asin(Math.min(1, Math.sqrt(h)));
}

/** 병의원 갈래. 자료에 따로 없어 이름으로 나눈다. */
export function sort(name) {
  if (/치과/.test(name)) return "치과";
  if (/한의원|한방/.test(name)) return "한의원";
  if (/요양병원/.test(name)) return "요양병원";
  return "병원·의원";
}
