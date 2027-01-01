# 내집셈 — 매매·전세·월세 비교 (jip)

https://jip.knowhow-it.com · K나라지원(`web/`, `pipeline/`)·문연약국(`yakguk/`)과 코드를 나눠 쓰지 않는다.
DB 표는 `sql/027_yakguk_jip.sql` 의 `jip_*`.

서버에서 도는 앱은 없다. `build.py` 가 DB 를 읽어 HTML 파일을 만들고, 워크플로(`.github/workflows/jip.yml`)가
Lightsail 서버의 `/srv/jip` 에 풀면 Caddy 가 그대로 낸다.

| 파일 | 하는 일 |
|---|---|
| `jip_deals.py` | 전국 아파트 매매·전월세 실거래가를 받아 DB 에 넣는다(지역 표는 `REGIONS`) |
| `stats.py` | 실거래 줄을 단지·면적별 시세로 줄인다 |
| `cost.py` | 거주 기간 주거비용, 손익분기 상승률, 임계 금리(쪽을 만들 때 쓴다) |
| `pages.py` | HTML 을 찍는다. 주소와 쪽 구성은 머리말에 |
| `build.py` | DB 읽기 → 파일 쓰기 |
| `site/` | 화면: `calc.js`(cost.py 와 같은 계산), `app.js`(계산기), `search.js`(아파트 이름·지역으로 찾기), `find.js`(내 조건으로 집 찾기), `compare.js`(아파트 비교), `saved.js`(관심·최근 본 아파트와 공유, 브라우저에만 저장), `style.css` |
| `site/icons.svg`, `site/img/`, `site/og*.png` | 선 아이콘 모음, 쪽마다 놓는 그림, 공유할 때 뜨는 그림. 어느 쪽에 무엇을 놓고 alt 를 뭐라고 할지는 `pages.py` 의 `PICS` |
| `cases.json` | `cost.py` 와 `calc.js` 가 같은 답을 내는지 양쪽 시험이 푸는 문제 |
| `site/visit.js`, `003_visits.sql` | 방문 세기(날마다의 합계만)와 그 표·함수 |
| `site/admin.js`, `site/admin.css`, `004_admin_series.sql` | 관리자 `/admin/`. 나라지원 관리자와 같은 배치의 따로 선 화면이고 손님 쪽 틀·`style.css` 를 쓰지 않는다 |
| `001_units.sql`, `002_params.sql` | 건수 칸, 계산 기준값(금리·세율. 바뀌면 줄을 더한다) |
| `003_params_rest.sql` | 수도권 밖에서 다른 대출 기준값(`rest`). `002` 의 mortgage·loans 를 고치면 함께 본다 |
| `deploy/jip.caddy` | 서버 Caddy 설정 조각 |

시험

    python jip/test_jip_deals.py
    python jip/test_cost.py
    python jip/test_pages.py
    node jip/test_calc.mjs
    node jip/test_visit.mjs
    node jip/test_search.mjs

내 PC 에서 만들어 보기(한 구만): `SUPABASE_URL`, `SUPABASE_ANON_KEY` 를 넣고 `python jip/build.py --gu 11440 --out <폴더>`.
