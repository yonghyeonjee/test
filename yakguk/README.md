# 약국·병원 찾기

휴일·야간에 지금 문 연 약국·병원·응급실을 동네별로 보이는 사이트. 주소(예정)는 `yakguk.knowhow-it.com`.
기획은 [docs/YAKGUK-JIP-PLAN.md](../docs/YAKGUK-JIP-PLAN.md).

K나라지원(`web/`, `pipeline/`)과 따로 관리한다. **서로의 코드를 가져다 쓰지 않는다.** 같이 쓰는 것은 Supabase 프로젝트(`yakguk_*`, `kr_holidays` 표, `sql/027`)와 GitHub 비밀값뿐이다.

| 파일 | 하는 일 |
|---|---|
| `collect.py` | 약국·병의원·응급실·공휴일을 받아 DB 에 넣는다 |
| `test_collect.py` | 수집기 시험. 네트워크와 키 없이 돈다 |
| `../.github/workflows/yakguk.yml` | PR 에서 시험을 돌리고, 손으로 수집을 돌린다 |

```
pip install -r yakguk/requirements.txt
python yakguk/test_collect.py
python yakguk/collect.py --check   # API 넷이 열렸는지만 본다(DATA_GO_KR_KEY)
```
