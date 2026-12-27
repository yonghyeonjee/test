// 문연약국 관리자 화면. 서버 앱이 없어 Supabase 의 DB 함수(sql/028_yakguk_admin.sql)를 공개 키로 부른다.
// 비밀번호는 DB 에 bcrypt 해시로만 있다. 로그인하면 8시간짜리 표(token)를 받아 이 탭에만 둔다.
const root = document.querySelector("#admin");
const [URL_, KEY] = (document.querySelector('meta[name="yakguk-db"]')?.content || "|").split("|");
const SLOTS = [
  ["top", "위쪽 — 찾기 칸 바로 아래 (첫 화면·지역·동네 쪽)"],
  ["mid", "가운데 — 첫 화면 지역 목록 아래, 지역 쪽 일요일 약국 목록 아래, 동네 쪽 약국 목록 아래"],
  ["bottom", "맨 아래 — 모든 쪽의 본문 끝"],
];
const H = { apikey: KEY, Authorization: `Bearer ${KEY}`, "Content-Type": "application/json" };
let token = sessionStorage.getItem("yk-admin") || "";

function el(tag, props = {}, ...kids) {
  const n = Object.assign(document.createElement(tag), props);
  n.append(...kids.filter((k) => k != null && k !== false));
  return n;
}

async function rpc(name, body) {
  const r = await fetch(`${URL_}/rest/v1/rpc/${name}`, { method: "POST", headers: H, body: JSON.stringify(body) });
  const v = await r.json().catch(() => null);
  if (!r.ok) throw new Error((v && v.message) || `오류 ${r.status}`);
  return v;
}

async function settings() {
  const r = await fetch(`${URL_}/rest/v1/yakguk_settings?select=key,value`, { headers: H });
  return Object.fromEntries((await r.json()).map((x) => [x.key, x.value]));
}

const field = (label, input, hint) => el("label", { className: "f" }, el("span", { textContent: label }), input, hint && el("small", { className: "dim", textContent: hint }));
const say = (box, text, bad = false) => { box.textContent = text; box.className = bad ? "msg bad" : "msg"; };

function login(note = "") {
  const u = el("input", { autocomplete: "username", required: true });
  const p = el("input", { type: "password", autocomplete: "current-password", required: true });
  const msg = el("p", { className: "msg", textContent: note });
  const form = el("form", { className: "card" }, field("아이디", u), field("비밀번호", p), el("button", { className: "btn", textContent: "로그인" }), msg);
  form.onsubmit = async (e) => {
    e.preventDefault();
    say(msg, "확인하는 중…");
    try {
      const t = await rpc("yakguk_admin_login", { u: u.value, p: p.value });
      if (!t) return say(msg, "아이디나 비밀번호가 맞지 않아요.", true);
      token = t;
      sessionStorage.setItem("yk-admin", t);
      panel();
    } catch (err) {
      say(msg, err.message, true);
    }
  };
  root.replaceChildren(form);
}

async function save(k, v, msg) {
  say(msg, "저장하는 중…");
  try {
    await rpc("yakguk_admin_save", { t: token, k, v });
    sessionStorage.removeItem("yk-ads");
    say(msg, "저장했어요.");
  } catch (err) {
    if (/로그인/.test(err.message)) return login("로그인이 끝났어요. 다시 로그인해 주세요.");
    say(msg, err.message, true);
  }
}

// 방문자 통계(sql/029). 기간을 한 번 고르면 모든 숫자가 그 기간으로 바뀐다.
const REF = { google: "구글", naver: "네이버", daum: "다음", bing: "빙", kakao: "카카오", zum: "줌", jiwon: "나라지원", jip: "내집셈", 직접: "직접(주소·즐겨찾기)", instagram: "인스타그램", facebook: "페이스북", youtube: "유튜브" };
const DEV = { mobile: "📱 휴대폰", tablet: "📟 태블릿", pc: "💻 컴퓨터" };
const kday = (back = 0) => new Date(Date.now() + 9 * 3600000 - back * 86400000).toISOString().slice(0, 10);
const num = (n) => Number(n || 0).toLocaleString("ko-KR");

function bars(rows, label = (k) => k) {
  const max = Math.max(1, ...rows.map((r) => r[1]));
  if (!rows.length) return el("p", { className: "dim", textContent: "아직 없어요." });
  return el("ol", { className: "bars" }, ...rows.map(([k, n]) =>
    el("li", {}, el("span", { className: "k", textContent: label(k), title: label(k) }),
      el("span", { className: "b" }, el("i", { style: `width:${(n / max) * 100}%` })), el("b", { textContent: num(n) }))));
}

function stats() {
  const from = el("input", { type: "date", value: kday(6) });
  const to = el("input", { type: "date", value: kday(0) });
  const out = el("div", {}, el("p", { className: "dim", textContent: "불러오는 중…" }));
  const presets = [["오늘", 0, 0], ["어제", 1, 1], ["7일", 6, 0], ["30일", 29, 0], ["90일", 89, 0]];
  const chips = presets.map(([t, a, b]) => {
    const c = el("button", { type: "button", className: "chip", textContent: t });
    c.onclick = () => { from.value = kday(a); to.value = kday(b); load(); };
    return c;
  });
  const mark = () => chips.forEach((c, i) => c.classList.toggle("on", from.value === kday(presets[i][1]) && to.value === kday(presets[i][2])));
  async function load() {
    if (!from.value || !to.value) return;
    if (from.value > to.value) [from.value, to.value] = [to.value, from.value];
    mark();
    out.replaceChildren(el("p", { className: "dim", textContent: "불러오는 중…" }));
    let s;
    try {
      s = await rpc("yakguk_admin_stats", { t: token, d1: from.value, d2: to.value });
    } catch (err) {
      if (/로그인/.test(err.message)) return login("로그인이 끝났어요. 다시 로그인해 주세요.");
      return out.replaceChildren(el("p", { className: "msg bad", textContent: err.message }));
    }
    const pv = s.days.reduce((a, d) => a + d.pv, 0), uv = s.days.reduce((a, d) => a + d.uv, 0);
    const tile = (icon, t, v, sub) => el("div", { className: "tile" }, el("span", { textContent: `${icon} ${t}` }), el("b", { textContent: v }), sub && el("small", { className: "dim", textContent: sub }));
    const hours = Array.from({ length: 24 }, (_, h) => String(h).padStart(2, "0"));
    const hmax = Math.max(1, ...hours.map((h) => s.hour[h] || 0));
    const dmax = Math.max(1, ...s.days.map((d) => d.uv));
    out.replaceChildren(
      el("div", { className: "tiles" },
        tile("🙋", "방문자", num(uv), "하루에 처음 온 사람 수의 합"),
        tile("📄", "본 쪽", num(pv), uv ? `한 사람이 ${(pv / uv).toFixed(1)}쪽` : ""),
        tile("📅", "하루 평균", num(Math.round(uv / Math.max(1, s.days.length))), `${s.days.length}일`)),
      s.days.length > 1 && el("div", { className: "card" }, el("h3", { textContent: "날짜별 방문자" }),
        el("div", { className: "cols" }, ...s.days.map((d) => el("span", { title: `${d.day} · 방문자 ${num(d.uv)} · 본 쪽 ${num(d.pv)}` },
          el("i", { style: `height:${(d.uv / dmax) * 100}%` }), el("small", { textContent: d.day.slice(8) }))))),
      el("div", { className: "card" }, el("h3", { textContent: "시간대 (본 쪽)" }),
        el("div", { className: "cols hours" }, ...hours.map((h) => el("span", { title: `${h}시 · ${num(s.hour[h])}` },
          el("i", { style: `height:${((s.hour[h] || 0) / hmax) * 100}%` }), el("small", { textContent: +h % 3 ? "" : h }))))),
      el("div", { className: "grid2" },
        el("div", { className: "card" }, el("h3", { textContent: "들어온 곳" }), bars(s.ref, (k) => REF[k] || k)),
        el("div", { className: "card" }, el("h3", { textContent: "기기" }), bars(Object.entries(s.device).sort((a, b) => b[1] - a[1]), (k) => DEV[k] || k))),
      el("div", { className: "card" }, el("h3", { textContent: "많이 본 쪽" }), bars(s.page, (k) => (k === "/" ? "첫 화면" : k))),
    );
  }
  from.onchange = to.onchange = load;
  load();
  return el("section", { className: "stats" }, el("h2", { textContent: "📊 방문자 통계" }),
    el("div", { className: "range" }, ...chips, from, el("span", { textContent: "~" }), to), out,
    el("p", { className: "dim", textContent: "로봇·관리자 본인은 세지 않아요. 사람을 알아볼 수 있는 값은 모으지 않고 날짜별 합계만 둬요." }));
}

async function panel() {
  try { localStorage.setItem("yk-me", "1"); } catch { /* 이 브라우저는 세어질 수 있다 */ }
  const cfg = await settings().catch(() => ({}));
  const adsOn = cfg.ads_on === undefined ? true : cfg.ads_on === true || (cfg.ads_on && cfg.ads_on.on === true);
  const ads = cfg.ads || {};
  const seo = cfg.seo || {};

  // 광고
  const on = el("input", { type: "checkbox", checked: adsOn });
  const slotUi = SLOTS.map(([name, label]) => {
    const s = ads[name] || {};
    const u = {
      on: el("input", { type: "checkbox", checked: !!s.on }),
      kind: el("select", {}, el("option", { value: "html", textContent: "광고 코드(애드센스 등)" }), el("option", { value: "image", textContent: "이미지 배너" })),
      html: el("textarea", { rows: 5, value: s.html || "", placeholder: "<script async src=…></script><ins class=\"adsbygoogle\" …></ins>…" }),
      img: el("input", { value: s.img || "", placeholder: "https://…/banner.png" }),
      href: el("input", { value: s.href || "", placeholder: "누르면 갈 주소 https://…" }),
      alt: el("input", { value: s.alt || "", placeholder: "배너 설명" }),
    };
    u.kind.value = s.kind === "image" ? "image" : "html";
    const imgBox = el("div", {}, field("이미지 주소", u.img), field("누르면 갈 주소", u.href), field("설명", u.alt));
    const htmlBox = el("div", {}, field("광고 코드", u.html, "애드센스에서 받은 코드를 그대로 붙여 넣어요."));
    const sync = () => { imgBox.hidden = u.kind.value !== "image"; htmlBox.hidden = u.kind.value === "image"; };
    u.kind.onchange = sync;
    sync();
    const box = el("fieldset", { className: "card" }, el("legend", { textContent: label }),
      el("label", { className: "sw" }, u.on, " 이 자리에 광고 보이기"), field("종류", u.kind), htmlBox, imgBox);
    return [name, u, box];
  });
  const adMsg = el("p", { className: "msg" });
  const adSave = el("button", { className: "btn", textContent: "광고 저장" });
  adSave.onclick = async () => {
    const v = {};
    for (const [name, u] of slotUi) v[name] = { on: u.on.checked, kind: u.kind.value, html: u.html.value, img: u.img.value.trim(), href: u.href.value.trim(), alt: u.alt.value.trim() };
    await save("ads_on", { on: on.checked }, adMsg);
    await save("ads", v, adMsg);
  };

  // 검색 등록·ads.txt
  const naver = el("input", { value: seo.naver || "", placeholder: "네이버 서치어드바이저 meta 의 content 값" });
  const google = el("input", { value: seo.google || "", placeholder: "구글 서치 콘솔 meta 의 content 값" });
  const seoMsg = el("p", { className: "msg" });
  const seoSave = el("button", { className: "btn", textContent: "확인 토큰 저장" });
  seoSave.onclick = () => save("seo", { naver: naver.value.trim(), google: google.value.trim() }, seoMsg);
  const adsTxt = el("textarea", { rows: 3, value: typeof cfg.ads_txt === "string" ? cfg.ads_txt : "", placeholder: "google.com, pub-0000000000000000, DIRECT, f08c47fec0942fa0" });
  const txtMsg = el("p", { className: "msg" });
  const txtSave = el("button", { className: "btn", textContent: "ads.txt 저장" });
  txtSave.onclick = () => save("ads_txt", adsTxt.value.trim(), txtMsg);

  // 비밀번호
  const oldP = el("input", { type: "password", autocomplete: "current-password" });
  const newP = el("input", { type: "password", autocomplete: "new-password", minLength: 10 });
  const newP2 = el("input", { type: "password", autocomplete: "new-password" });
  const pwMsg = el("p", { className: "msg" });
  const pwForm = el("form", { className: "card" }, el("h2", { textContent: "비밀번호 바꾸기" }),
    field("지금 비밀번호", oldP), field("새 비밀번호", newP, "10자 이상. 바꾸면 다른 기기의 로그인은 끊어져요."), field("새 비밀번호 한 번 더", newP2),
    el("button", { className: "btn", textContent: "비밀번호 바꾸기" }), pwMsg);
  pwForm.onsubmit = async (e) => {
    e.preventDefault();
    if (newP.value !== newP2.value) return say(pwMsg, "새 비밀번호 두 칸이 달라요.", true);
    say(pwMsg, "바꾸는 중…");
    try {
      await rpc("yakguk_admin_password", { t: token, old_p: oldP.value, new_p: newP.value });
      oldP.value = newP.value = newP2.value = "";
      say(pwMsg, "비밀번호를 바꿨어요.");
    } catch (err) {
      say(pwMsg, err.message, true);
    }
  };

  const out = el("button", { className: "btn ghost", textContent: "로그아웃" });
  out.onclick = async () => {
    await rpc("yakguk_admin_logout", { t: token }).catch(() => {});
    sessionStorage.removeItem("yk-admin");
    token = "";
    login("로그아웃했어요.");
  };

  root.replaceChildren(
    stats(),
    el("section", {}, el("h2", { textContent: "광고" }),
      el("p", { className: "dim", textContent: "켜 둔 자리만 보여요. 저장하면 방문자 화면에 바로(길어도 5분 안에) 나와요." }),
      el("label", { className: "sw card" }, on, " 광고 전체 켜기 (끄면 모든 자리가 사라져요)"),
      ...slotUi.map((x) => x[2]), adSave, adMsg),
    el("section", { className: "card" }, el("h2", { textContent: "검색 등록 확인 토큰" }),
      el("p", { className: "dim", textContent: "저장한 값은 다음 사이트 만들기(날마다 새벽 4시 40분, 또는 배포 때)부터 모든 쪽 머리에 들어가요." }),
      field("네이버", naver), field("구글", google), seoSave, seoMsg),
    el("section", { className: "card" }, el("h2", { textContent: "ads.txt" }),
      el("p", { className: "dim", textContent: "애드센스 승인에 필요한 줄. 다음 사이트 만들기부터 /ads.txt 로 나가요." }), adsTxt, txtSave, txtMsg),
    pwForm,
    out,
  );
}

if (!URL_ || !KEY) root.replaceChildren(el("p", { textContent: "DB 설정이 없어 관리자 화면을 열 수 없어요." }));
else if (token) panel();
else login();
