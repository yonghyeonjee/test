// node yakguk/site/open.test.mjs
import assert from "node:assert/strict";
import { state, slot, sort, km, clock, range, late } from "./open.js";

const at = (s) => Date.parse(`${s}:00+09:00`);
const hol = { "2026-12-25": "기독탄신일" };
// 금요일은 새벽 2시까지, 일요일은 쉼, 공휴일은 10~14시
const week = "0900-1800|0900-1800|0900-1800|0900-1800|0900-2600|0900-1300||1000-1400";
const s = (h, t) => state(h, at(t), hol);

assert.deepEqual(s(week, "2026-12-21T10:00"), { s: "open", t: "18:00까지" }); // 월요일
assert.deepEqual(s(week, "2026-12-21T17:30"), { s: "soon", t: "18:00까지" });
assert.deepEqual(s(week, "2026-12-21T08:00"), { s: "closed", t: "09:00에 열어요" });
assert.deepEqual(s(week, "2026-12-21T18:00"), { s: "closed", t: "오늘 영업 끝 · 내일 09:00에 열어요" });
assert.deepEqual(s(week, "2026-12-20T10:00"), { s: "closed", t: "오늘 쉬는 날 · 내일 09:00에 열어요" }); // 일요일
assert.deepEqual(s(week, "2026-12-19T13:00"), { s: "closed", t: "오늘 영업 끝" }); // 토요일. 내일(일)은 쉼
assert.deepEqual(s(week, "2026-12-19T01:00"), { s: "open", t: "02:00까지" }); // 금요일 밤이 토요일 새벽까지
assert.equal(s(week, "2026-12-19T03:00").t, "09:00에 열어요");
assert.equal(s(week, "2026-12-24T18:30").t, "오늘 영업 끝 · 내일 10:00에 열어요"); // 내일이 공휴일이면 공휴일 칸
assert.deepEqual(s(week, "2026-12-25T12:00"), { s: "open", t: "14:00까지" }); // 공휴일인 금요일은 공휴일 칸
assert.equal(s(week, "2026-12-25T15:00").t, "오늘 영업 끝 · 내일 09:00에 열어요");
assert.equal(s(week, "2026-12-26T01:00").t, "09:00에 열어요"); // 공휴일이던 금요일은 새벽까지 하지 않았다
assert.deepEqual(s("0900-1800|||||||", "2026-12-25T10:00"), { s: "unknown", t: "공휴일 영업 정보 없음" });
assert.equal(s("|||||||", "2026-12-21T10:00").s, "unknown");
assert.equal(s("", "2026-12-21T10:00").s, "unknown");
assert.deepEqual(s("0000-2400|||||||", "2026-12-21T23:50"), { s: "open", t: "24시간 영업" });
assert.deepEqual(s("0900-2400|||||||", "2026-12-21T23:50"), { s: "soon", t: "24:00까지" });
// 23:59 에 닫는다고 적은 곳은 자정까지다: 종일 여는 곳이 23:59 에 "영업 끝"으로 바뀌지 않는다
assert.deepEqual(s("0000-2359|0000-2359||||||", "2026-12-21T23:59"), { s: "open", t: "24시간 영업" });
assert.deepEqual(s("0900-2359|||||||", "2026-12-21T20:00"), { s: "open", t: "24:00까지" });
assert.deepEqual(s("|||||||1000-0100", "2026-12-26T00:30"), { s: "soon", t: "01:00까지" }); // 공휴일에 연 곳이 다음 날 새벽까지
// 손님 기기가 다른 시간대여도 한국 시각으로 센다
assert.equal(state(week, Date.parse("2026-12-21T01:00:00Z"), hol).t, "18:00까지");
assert.deepEqual(slot("2200-0600|||||||", 1), [1320, 1800]);
assert.equal(slot("0900-1800|||||||", 2), null);
assert.equal(clock(1560), "02:00");
assert.equal(range([540, 1080]), "09:00–18:00");
assert.equal(range([0, 1440]), "24시간");
assert.equal(range([1320, 1560]), "22:00–다음 날 02:00");
// 심야: 오늘 밤 10시나 그 뒤까지. 공휴일에는 공휴일 칸으로 본다
const lt = (h, t) => late(h, at(t), hol);
assert.equal(lt(week, "2026-12-21T10:00"), false); // 월요일 18시까지
assert.equal(lt(week, "2026-12-18T10:00"), true); // 금요일은 새벽 2시까지
assert.equal(lt("0900-2200|||||||", "2026-12-21T10:00"), true);
assert.equal(lt("0900-2130|||||||", "2026-12-21T10:00"), false);
assert.equal(lt(week, "2026-12-25T10:00"), false); // 공휴일인 금요일은 14시까지
assert.equal(lt(week, "2026-12-20T10:00"), false); // 쉬는 날
assert.equal(lt("0000-2359|||||||", "2026-12-21T10:00"), true);
assert.equal(sort("서울밝은치과의원"), "치과");
assert.equal(sort("가나한의원"), "한의원");
assert.equal(sort("효요양병원"), "요양병원");
assert.equal(sort("연세내과의원"), "병원·의원");
assert.ok(Math.abs(km(37.5, 127, 37.6, 127) - 11.12) < 0.05);
console.log("open.js: 모두 통과");
