// 작은 지도(문연약국): OpenStreetMap 그림 조각 위에 번호 점을 찍는다. 끌어서 옮기고 +/- 로 키운다.
// 바깥 지도 프로그램을 받지 않는다. 점 번호는 목록 카드 순서와 같다.
const T = 256;
const MIN = 7, MAX = 18;

/** 위도·경도 → 그 확대 단계의 세계 픽셀. */
function px(lat, lng, z) {
  const s = T * 2 ** z;
  const r = (Math.max(-85, Math.min(85, lat)) * Math.PI) / 180;
  return [((lng + 180) / 360) * s, ((1 - Math.log(Math.tan(r) + 1 / Math.cos(r)) / Math.PI) / 2) * s];
}

function make(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text != null) n.textContent = text;
  return n;
}

/**
 * host 안에 지도를 만든다. show(points, me) 로 점을 바꾼다.
 * points: [{ lat, lng, n, tone, name, go }] tone 은 open·soon·closed·er·plan·unknown, go 는 누르면 할 일.
 */
export function makeMap(host) {
  const tiles = make("div", "tiles");
  const pins = make("div", "pins");
  const zoom = make("div", "zoom");
  const plus = make("button", "", "+");
  const minus = make("button", "", "−");
  plus.type = minus.type = "button";
  plus.setAttribute("aria-label", "지도 크게");
  minus.setAttribute("aria-label", "지도 작게");
  zoom.append(plus, minus);
  const credit = make("p", "credit");
  credit.innerHTML = '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">OpenStreetMap</a>';
  host.replaceChildren(tiles, pins, zoom, credit);

  let z = 15, cx = 0, cy = 0; // 가운데(세계 픽셀)
  let points = [], me = null;
  let frame = 0;

  function paint() {
    frame = 0;
    const w = host.clientWidth, h = host.clientHeight;
    if (!w) return;
    const left = cx - w / 2, top = cy - h / 2;
    const n = 2 ** z;
    const want = new Map();
    for (let ty = Math.floor(top / T); ty <= Math.floor((top + h) / T); ty++) {
      if (ty < 0 || ty >= n) continue;
      for (let tx = Math.floor(left / T); tx <= Math.floor((left + w) / T); tx++) {
        want.set(`${z}/${((tx % n) + n) % n}/${ty}|${tx}`, [tx, ty]);
      }
    }
    for (const img of [...tiles.children]) if (!want.has(img.dataset.k)) img.remove();
    const have = new Set([...tiles.children].map((i) => i.dataset.k));
    for (const [k, [tx, ty]] of want) {
      let img;
      if (have.has(k)) img = tiles.querySelector(`[data-k="${k}"]`);
      else {
        img = make("img");
        img.alt = "";
        img.draggable = false;
        img.dataset.k = k;
        img.src = `https://tile.openstreetmap.org/${k.split("|")[0]}.png`;
        tiles.append(img);
      }
      img.style.transform = `translate(${Math.round(tx * T - left)}px, ${Math.round(ty * T - top)}px)`;
    }
    for (const b of pins.children) {
      const [x, y] = px(+b.dataset.lat, +b.dataset.lng, z);
      b.style.transform = `translate(${Math.round(x - left)}px, ${Math.round(y - top)}px)`;
    }
  }
  const later = () => { if (!frame) frame = requestAnimationFrame(paint); };

  function at(lat, lng, zz) {
    z = zz;
    [cx, cy] = px(lat, lng, z);
    later();
  }

  function step(d) {
    const nz = Math.max(MIN, Math.min(MAX, z + d));
    if (nz === z) return;
    cx *= 2 ** (nz - z);
    cy *= 2 ** (nz - z);
    z = nz;
    for (const img of [...tiles.children]) img.remove();
    later();
  }
  plus.onclick = () => step(1);
  minus.onclick = () => step(-1);

  // 끌기: 손가락 하나·마우스
  let drag = null;
  host.addEventListener("pointerdown", (e) => {
    if (e.target.closest("button, a")) return;
    drag = { x: e.clientX, y: e.clientY, cx, cy, id: e.pointerId };
    host.setPointerCapture(e.pointerId);
  });
  host.addEventListener("pointermove", (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    cx = drag.cx - (e.clientX - drag.x);
    cy = drag.cy - (e.clientY - drag.y);
    later();
  });
  const end = () => { drag = null; };
  host.addEventListener("pointerup", end);
  host.addEventListener("pointercancel", end);
  host.addEventListener("dblclick", () => step(1));
  new ResizeObserver(later).observe(host);

  /** 점들이 다 보이게 가운데와 확대 단계를 고른다. */
  function fit() {
    const all = me ? [...points, { lat: me[0], lng: me[1] }] : points;
    if (!all.length) return;
    const w = Math.max(host.clientWidth, 200) - 48, h = Math.max(host.clientHeight, 160) - 56;
    let zz = MAX - 1;
    for (; zz > MIN; zz--) {
      const xy = all.map((p) => px(p.lat, p.lng, zz));
      const xs = xy.map((p) => p[0]), ys = xy.map((p) => p[1]);
      if (Math.max(...xs) - Math.min(...xs) <= w && Math.max(...ys) - Math.min(...ys) <= h) break;
    }
    const xy = all.map((p) => px(p.lat, p.lng, zz));
    const xs = xy.map((p) => p[0]), ys = xy.map((p) => p[1]);
    z = zz;
    cx = (Math.max(...xs) + Math.min(...xs)) / 2;
    cy = (Math.max(...ys) + Math.min(...ys)) / 2;
    for (const img of [...tiles.children]) img.remove();
    later();
  }

  return {
    show(list, where) {
      points = list.filter((p) => p.lat != null && p.lng != null);
      me = where;
      const kids = [];
      if (me) {
        const dot = make("span", "me");
        dot.setAttribute("aria-label", "내 위치");
        Object.assign(dot.dataset, { lat: me[0], lng: me[1] });
        kids.push(dot);
      }
      // 먼 것부터 깔아 가까운(번호 작은) 점이 위에 온다
      for (const p of [...points].reverse()) {
        const b = make("button", `pin ${p.tone}`, String(p.n));
        b.type = "button";
        b.title = p.name;
        b.setAttribute("aria-label", `${p.n}. ${p.name}`);
        Object.assign(b.dataset, { lat: p.lat, lng: p.lng });
        b.onclick = p.go;
        kids.push(b);
      }
      pins.replaceChildren(...kids);
      fit();
    },
    at,
  };
}
