// site/visit.js 의 들어온 곳 나누기 시험. db.js 는 만들 때 생기는 파일이라 빈 것으로 갈아 끼운다.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const code = readFileSync(new URL("./site/visit.js", import.meta.url), "utf8").replace('import DB from "./db.js";', 'const DB = ["", ""];');
const { source } = await import("data:text/javascript," + encodeURIComponent(code));
const is = (want, ...args) => assert.deepEqual(source(...args), want, args.join(" | "));

is(["직접", null], "", "", "Chrome");
is(["네이버", "m.search.naver.com"], "https://m.search.naver.com/search", "", "Chrome");
is(["네이버", null], "", "", "iPhone NAVER(inapp; search)");
is(["구글", "google.com"], "https://www.google.com/", "", "Chrome");
is(["다음", "search.daum.net"], "https://search.daum.net/", "", "Chrome");
is(["카카오톡", null], "", "", "Android KAKAOTALK 10");
is(["이웃 사이트", "jiwon.knowhow-it.com"], "https://jiwon.knowhow-it.com/", "", "Chrome");
is(["SNS", "t.co"], "https://t.co/abc", "", "Chrome");
is(["SNS", null], "", "?utm_source=instagram", "Chrome");
is(["다른 사이트", "example.com"], "https://example.com/x", "", "Chrome");
is(["직접", null], "https://jip.knowhow-it.com/서울/", "", "Chrome");
console.log("visit: 모두 통과");
