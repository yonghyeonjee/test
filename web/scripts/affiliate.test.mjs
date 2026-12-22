// 자격증 교재·강의 제휴 링크: 걸러 담기, 종목 맞추기, 대가 문구.
import { affiliateFor, affiliateNotice, affiliateUrl, parseAffiliate } from "../lib/affiliate.ts";

let bad = 0;
const check = (name, ok, extra = "") => { if (!ok) { bad++; console.log("FAIL", name, extra); } else console.log("ok  ", name); };
const L = (title, match = "", url = `https://example.com/${encodeURIComponent(title)}`) => ({ title, url, note: "", match });
const show = (links, name) => affiliateFor(parseAffiliate({ on: true, links }), name).map((l) => l.title).join("|");

check("https 만 받음", affiliateUrl("https://link.coupang.com/a/x") !== null && ["javascript:alert(1)", "http://a.com", "//a.com", "", null, "https://u:p@a.com"].every((u) => affiliateUrl(u) === null));
check("망가진 값", [null, "x", [], { links: "x" }, { links: [null, 1, {}] }].every((v) => { const a = parseAffiliate(v); return a.on === false && a.links.length === 0; }));
check("이름 없는 줄은 버림", parseAffiliate({ on: true, links: [L(""), L("책")] }).links.length === 1);
check("꺼 두면 없음", affiliateFor(parseAffiliate({ on: false, links: [L("책")] }), "전기기사").length === 0);
check("같은 이름", show([L("책", "전기기사")], "전기기사") === "책" && show([L("책", "전기기사")], "전기산업기사") === "");
check("건축기사 책은 실내건축기사에 안 나감", show([L("책", "건축기사")], "실내건축기사") === "");
check("앞부분 일치", show([L("책", "소방설비기사")], "소방설비기사(전기분야)") === "책");
check("* 는 중간 일치", show([L("책", "*조리기능사")], "한식조리기능사") === "책" && show([L("책", "조리기능사")], "한식조리기능사") === "");
check("쉼표 여럿·빈칸", show([L("책", " 전기 기사 , 전기산업기사 ")], "전기산업기사") === "책");
check("쉼표나 * 만 있으면 모든 종목이 아님", show([L("책", ",")], "전기기사") === "" && show([L("책", "*")], "전기기사") === "");
check("정확한 것 먼저, 공통은 뒤", show([L("공통"), L("앞", "전기"), L("딱", "전기기사")], "전기기사") === "딱|앞|공통");
check("최대 3개, 같은 주소 한 번", show([L("a"), L("b"), L("c"), L("d")], "x") === "a|b|c" && show([L("a", "", "https://e.com/1"), L("b", "", "https://e.com/1")], "x") === "a");
check("쿠팡 문구", affiliateNotice([L("a", "", "https://link.coupang.com/a/x")]).includes("쿠팡 파트너스") && !affiliateNotice([L("a", "", "https://notcoupang.com/")]).includes("쿠팡") && affiliateNotice([L("a")]).includes("수수료"));

console.log(bad ? `\n실패 ${bad}` : "\n모두 통과");
process.exit(bad ? 1 : 0);
