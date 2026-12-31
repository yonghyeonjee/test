// site/search.js 시험. node jip/test_search.mjs
import assert from "node:assert";
import { nameKey, search } from "./site/search.js";

const rows = [
  ["1", "신명아파트", "서울 노원구", "공릉동"], ["2", "신명", "경기 시흥시", "은행동"], ["3", "신명", "경기 수원시 권선구", "권선동"],
  ["4", "신명스카이뷰", "경기 구리시", "토평동"], ["5", "토평신명", "경기 구리시", "교문동"], ["6", "은마", "서울 강남구", "대치동"],
];
const got = (q) => search(rows, q).map((r) => r[0]).join();
assert.equal(nameKey("신명 아파트"), "신명");
assert.equal(nameKey("아파트"), "아파트");
assert.equal(got("신명아파트"), "3,2,1,4,5", "아파트를 붙여도 같은 이름이 모두 나온다");
assert.equal(got("신명"), got("신명 아파트"));
for (const q of ["시흥 신명", "시흥신명", "신명 시흥", "시흥시 신명아파트", "경기 시흥시 은행동 신명"]) assert.equal(got(q), "2", q);
assert.equal(got("구리 신명"), "5,4", "지역 안에서 이름이 든 것");
assert.equal(got("대치동"), "6");
assert.equal(got("대치은마"), "6");
assert.equal(got("없는이름"), "");
assert.equal(got("  "), "");
console.log("search: 모두 맞음");
