# 문연약국 (약국·병원 찾기)

지금 문 연 약국·병원·응급실을 내 주변과 동네별로 보이는 사이트. <https://yakguk.knowhow-it.com>
기획은 [docs/YAKGUK-JIP-PLAN.md](../docs/YAKGUK-JIP-PLAN.md).

K나라지원(`web/`, `pipeline/`)과 따로 관리한다. **서로의 코드를 가져다 쓰지 않는다.** 같이 쓰는 것은 Supabase 프로젝트(`yakguk_*`, `kr_holidays` 표, `sql/027`), GitHub 비밀값, 서버 한 대(Caddy)뿐이다.

## 어떻게 도는가

```
수집(collect.py) → DB(yakguk_places, kr_holidays) → 만들기(build.py) → HTML·JSON 파일 → 서버 /srv/yakguk → Caddy
```

- 서버에서 도는 앱이 없다. 미리 만든 파일을 Caddy 가 그대로 낸다(서버가 1GB 한 대라 Node 를 더 띄울 자리가 없다). 새로 드는 돈은 0원.
- "지금 영업 중"은 만들 때가 아니라 손님 브라우저에서 한국 시각으로 센다(`site/open.js`). 공휴일이면 공휴일 시간표를 쓴다.
- 내 위치는 기기 밖으로 보내지 않는다. 0.05도 칸으로 나눈 목록(`/data/p|h/…`)을 가까운 칸부터 받아 브라우저에서 거리를 잰다.
- 날마다 04:40(한국)에 다시 받아 다시 만든다. 자료가 모자라면(`build.py` 의 문턱) 만들지 않고 어제 것을 그대로 둔다.

| 파일 | 하는 일 |
|---|---|
| `collect.py` | 약국·병의원·응급실·공휴일을 받아 DB 에 넣는다 |
| `build.py` | DB 를 읽어 사이트를 통째로 만든다(쪽, 목록 자료, 사이트맵) |
| `site/open.js` | 지금 영업 중인지, 밤늦게까지 여는지 세기 |
| `site/app.js`, `site/style.css` | 찾기 화면(탭·칩·카드) |
| `site/hero.svg`, `site/empty.svg` | 첫 화면 그림, 결과가 없을 때 그림 |
| `site/static/` | 아이콘과 공유 그림 |
| `deploy/yakguk.caddy` | 서버의 Caddy 설정 조각(`/etc/caddy/sites/` 로 올라간다) |
| `test_collect.py`, `test_build.py`, `site/open.test.mjs` | 시험. 네트워크와 키 없이 돈다 |
| `../.github/workflows/yakguk.yml` | 시험 → 수집 → 만들기 → 서버에 올리기 |

## 화면

글만 늘어놓지 않는다. 휴대폰에서 한눈에 고르고 바로 전화할 수 있게 만든다.

- 첫 화면: 그림이 있는 머리와 "내 주변에서 찾기" → 바로 찾기 여섯 칸(문 연 약국·심야 약국·일요일 약국·공휴일 약국·문 연 병원·응급실) → 지역 고르기 → 자주 묻는 것.
- 찾기: 약국·병원·응급실 탭, "지금 영업·심야·일요일·공휴일·전체" 칩, 카드(상태 색과 배지, 거리, 전화·길찾기·지도 버튼, 요일별 영업시간).
- 지역·동네 쪽: 제목 아래 숫자 칩을 누르면 그 목록으로 간다. 글로 적는 목록은 여섯 곳만 펼쳐 두고 나머지는 접는다(`<details>`). 접혀 있어도 글은 HTML 에 그대로 있다.
- 전화번호는 만들 때 고쳐 적는다(`build.py` 의 `phone`). `031-385-7570~3` 처럼 여러 번호가 붙은 값은 첫 번호만 쓰고, 걸 수 없는 값이면 전화 버튼을 달지 않는다.
- 어두운 화면(다크 모드)과 PC 너비도 같은 파일로 맞춘다.

## 이름과 검색

- 이름은 사람들이 찾는 말 그대로다: "문 연 약국", "문연약국". 제목·설명·h1 에는 지역 이름과 "약국·병원·응급실·일요일·공휴일" 같은 찾는 말을 넣는다.
- 검색에 잡혀야 하는 글은 HTML 에 그대로 적는다(응급실, 일요일·공휴일·밤늦게 여는 약국, 동네 약국의 요일별 영업시간). 네이버는 자바스크립트로 그린 목록을 잘 읽지 못한다.
- 주소는 한글 지역 이름이다: `/서울/강남구/`, `/경기/수원시/장안구/정자동/`, `/세종/나성동/`. 동네 쪽은 약국이 있는 동만 만든다.
- 쪽마다 canonical·공유 그림·현재 위치(BreadcrumbList)를 달고(첫 화면에는 자주 묻는 것 FAQPage 도), `sitemap.xml` 에 모든 쪽을 적는다. `/data/` 는 검색엔진이 읽게 두되(화면을 그리는 데 필요) 검색 결과에는 나오지 않게 한다(`X-Robots-Tag: noindex`).
- 인천은 2026년 7월 개편(제물포구·영종구·서해구·검단구)에 맞춰 옛 구 이름으로 적힌 주소를 새 구로 옮겨 적는다(`build.py` 의 `INCHEON`).

## 돌려 보기

```
pip install -r yakguk/requirements.txt
python yakguk/test_collect.py
python yakguk/test_build.py
node yakguk/site/open.test.mjs
python yakguk/collect.py --check   # API 넷이 열렸는지만 본다(DATA_GO_KR_KEY)

# 실제 자료로 만들어 보기(SUPABASE_URL, SUPABASE_ANON_KEY — 읽기만 한다)
python yakguk/build.py --out out
python -m http.server 8765 --directory out
```

## 서버에 올리기

`main` 에 합쳐지면 `yakguk.yml` 의 `site` 가 한다: 만들기 → 묶어서 서버로 → `/srv/yakguk/releases/<번호>` 에 풀기 → `current` 를 갈아 끼우기 → Caddy 설정 조각이 바뀌었으면 검사하고 다시 읽기(실패하면 되돌린다). 판은 지금 것과 바로 앞 것 둘만 남긴다.

- jiwon 의 Caddy 설정(`deploy/lightsail/Caddyfile`)에는 `import /etc/caddy/sites/*.caddy` 한 줄만 있다.
- 접속 기록은 `/var/log/caddy/yakguk.log` 로 따로 남긴다. jiwon 의 속도 제한(fail2ban)이 이 사이트의 요청을 세지 않게.
- DNS 는 Cloudflare 에서 `yakguk` A 레코드를 서버로(**DNS only**). 인증서는 Caddy 가 스스로 받는다.

## 넣지 않은 것

- 화면 속 지도. 카드의 "지도"·"길찾기"는 카카오맵으로 가는 링크다(지도 SDK 와 키가 필요 없다).
- 응급실 실시간 병상. 서버 기능이 따로 필요하다.
- "영업시간이 달라요" 제보, 즐겨찾기(2차).
