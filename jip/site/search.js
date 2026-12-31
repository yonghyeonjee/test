// 아파트 찾기의 셈. 화면은 app.js 가 그린다.
// 찾는 줄: [일련번호, 이름, "시·도 시군구", 동]

const norm = (t) => t.replace(/\s+/g, "").toLowerCase();
/** 이름 끝의 "아파트"는 있으나 없으나 같은 이름이다(신명아파트 = 신명). pages.py 의 name_key 와 같다. */
export const nameKey = (t) => norm(t).replace(/(.)(아파트|apt)$/, "$1");

/** 이름이 맞으면 가까운 정도(0 이면 똑같은 이름), 지역까지 봐야 맞으면 50 이상, 안 맞으면 -1. */
function score(row, whole, words) {
  const name = norm(row[1]);
  const place = norm(row[2] + row[3]);
  if (nameKey(row[1]) === whole) return 0;
  const at = name.indexOf(whole);
  if (at >= 0) return at + 1;
  // "시흥 신명": 낱말마다 이름이나 지역에 있으면 맞다. 이름과 똑같은 낱말이 있으면 앞에 둔다.
  if (words.length > 1 && words.every((w) => name.includes(w) || place.includes(w))) return words.includes(nameKey(row[1])) ? 50 : 51;
  // "시흥신명": 붙여 쓰면 지역과 이름으로 나눠 본다.
  for (let i = 2; i < whole.length && place.includes(whole.slice(0, i)); i += 1) if (name.includes(whole.slice(i))) return nameKey(row[1]) === whole.slice(i) ? 50 : 51;
  return place.includes(whole) ? 60 : -1;
}

/** 찾은 아파트를 가까운 차례로 모두. 이름이 같으면 지역 이름 차례. */
export function search(rows, text) {
  const whole = nameKey(text);
  if (!whole) return [];
  const words = text.trim().split(/\s+/).map(nameKey).filter((w) => w !== "아파트" && w !== "apt");
  const hits = [];
  for (const row of rows) {
    const at = score(row, whole, words);
    if (at >= 0) hits.push([at, row]);
  }
  hits.sort((a, b) => a[0] - b[0] || a[1][1].length - b[1][1].length || a[1][1].localeCompare(b[1][1], "ko") || a[1][2].localeCompare(b[1][2], "ko"));
  return hits.map(([, row]) => row);
}
