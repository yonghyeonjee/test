# 매매·전세·월세 비교 (jip)

K나라지원(`web/`, `pipeline/`)·약국(`yakguk/`)과 코드를 나눠 쓰지 않는다. 기획은 [docs/YAKGUK-JIP-PLAN.md](../docs/YAKGUK-JIP-PLAN.md),
DB 표는 `sql/027_yakguk_jip.sql` 의 `jip_*`.

| 파일 | 하는 일 |
|---|---|
| `jip_deals.py` | 서울 아파트 매매·전월세 실거래가를 받아 DB 에 넣는다 |
| `001_units.sql` | `jip_sales`, `jip_rents` 에 같은 조건의 건수(`units`) 칸 추가. 거래량은 `sum(units)` 로 센다 |
| `housingCost.ts` | 거주 기간 주거비용 계산, 손익분기 상승률, 임계 금리 |

시험

    python jip/test_jip_deals.py
    node --experimental-strip-types jip/housingCost.test.mjs

수집은 GitHub Actions 의 `jip` 워크플로에서 손으로 돌린다. 공공데이터포털에 연결이 안 되는 러너가 가끔 잡힌다. 그때는 다시 돌린다.
