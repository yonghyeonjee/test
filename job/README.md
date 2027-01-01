# 연봉셈 (job.knowhow-it.com)

회사별 직원 수·입사·퇴사·추정 월급과 업종·지역별 통계, 공공 채용 공고 동향을 보여 주는 사이트.
나라지원(`web/`, `pipeline/`)·내집셈(`jip/`)·문연약국(`yakguk/`)과 폴더·배포·워크플로가 따로다. DB(Supabase)와 서버(Lightsail)만 같이 쓴다.

## 자료

| 자료 | 어디서 | 얼마나 자주 | 표 |
|---|---|---|---|
| 국민연금 가입 사업장 내역 | data.go.kr 파일데이터 15083277 (키 없음) | 달마다 22일쯤 새 파일 | `nps_workplaces`, `nps_monthly`, `nps_group_stats`, `nps_months`, `nps_params` |
| 공공 채용 공고(나라일터·잡알리오) | 나라지원이 모으는 `job_posts` 를 읽기만 | 나라지원 수집을 따름 | `job_post_daily_mv`, `job_post_monthly`, `job_post_yearly` |
| 민간 채용 공고 | 고용24 OPEN-API, 사람인 API (키가 있을 때만) | 날마다 | `job_ads`, `job_ad_daily`, `job_companies`, `job_ad_runs` |

표 정의는 `sql/030_nps_workplaces.sql`, `sql/031_job_ads.sql`. 모두 누구나 읽고, 쓰기는 서비스 키만 한다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `nps.py` | 국민연금 파일 받기·읽기, 사업장 키, 추정 월급, 묶음 통계. DB 를 모른다 |
| `load.py` | `nps.py` 로 셈한 것을 DB 에 넣는다 |
| `jobs.py` | 고용24·사람인 공고를 날마다 받아 `job_ads` 에 쌓는다. 키가 없는 출처는 건너뛴다 |
| `db.py` | Supabase REST 를 부르는 작은 도우미(표준 라이브러리만) |
| `pages.py` | 쪽을 HTML 로 찍는다. 파일도 DB 도 모른다 |
| `build.py` | DB 를 읽어 `pages.py` 로 찍은 것을 파일로 쓴다 |
| `site/` | `style.css`, `app.js`(찾기·공유·미리 만들지 않은 회사 그리기), 아이콘 |
| `deploy/job.caddy` | Caddy 설정 조각 |
| `serve.py` | 만든 사이트를 내 컴퓨터에서 열어 본다(Caddy 설정이 하는 일을 흉내 낸다) |
| `test_*.py` | 시험. 밖을 부르지 않는다 |

파이썬 표준 라이브러리만 쓴다(설치할 것이 없다).

## 셈하는 법

- **추정 월급** = 그 달 고지 보험료 ÷ 가입자 수 ÷ 보험료율. 보험료율과 소득 상한은 `nps_params` 에 시행일과 함께 있다.
  파일을 넣을 때 "1인당 고지액의 최댓값 = 상한 × 보험료율"인지 검사하고, 맞지 않으면 넣지 않고 멈춘다(`nps.check_rate`).
  보험료율이나 상한이 바뀌면 `nps_params` 에 줄을 하나 넣는다.
- 회사 한 곳에는 **평균**만 있다(파일에 회사 전체 금액과 인원만 있다). 평균을 중앙값이라 부르지 않는다.
- 묶음(전체, 시도, 시군구, 업종, 규모 7구간, 업종×시도)마다 평균(단순·가중), 중앙값(단순·가중), 사분위, 가장 흔한 구간(10만 원 단위)을 달마다 저장한다.
  30곳 미만 묶음은 중앙값·최빈값을 내지 않는다(`nps.MIN_GROUP`). 업종은 이름으로 묶는다('BIZ_NO미존재사업장'·'해당없음'은 뺀다).
- **보여 주는 규칙**: "추정·세전·국민연금 가입 기준"을 밝힌다. 상한의 97% 이상이면 "월 OOO만 원 이상"(`nps.CAP_RATIO`).
  가입자 5명 미만은 급여를 감추고 인원만 보인다(`nps.MIN_SUBS_FOR_PAY`).
- **사업장 키**(`wkey`): 사업자등록번호 앞 6자리 + 이름 + 가입일. 이 셋이 한 파일 안에서 겹칠 때만 법정동과 차례를 더한다.
  두 달 사이에 97%가 같은 키로 이어진다(30명 이상은 99.7%). 이름이 바뀌면 다른 회사로 보인다.

## 쪽

- `/` 회사 찾기와 전체 숫자 · `/c/<번호>/` 회사 · `/업종/…` · `/지역/…` · `/채용-동향/` · `/계산-방법/`
- 회사 쪽은 가입자 100명 이상(약 1.3만 곳)만 미리 만들어 검색에 내놓는다(`pages.INDEX_MIN_SUBS`).
  나머지는 같은 주소에서 `c/view.html` 틀을 내고 화면이 DB 에서 읽어 그린다 — `noindex` 다. 서버에서 도는 앱은 없다.

## 돌리기

```bash
python job/test_nps.py && python job/test_jobs.py && python job/test_pages.py

# 사이트 만들기(읽기만 한다)
SUPABASE_URL=… SUPABASE_ANON_KEY=… python job/build.py --out out
SUPABASE_URL=… SUPABASE_ANON_KEY=… python job/build.py --out out --companies 200   # 빨리 보기

# 국민연금 넣기는 Actions 에서 한다(job 워크플로를 손으로: what=nps. 처음 채울 때는 months=13).
# 받은 파일은 남이 만든 자료다: 빈 폴더에 받고 파이썬은 -I 로 돌린다.
python -I job/load.py --dry --data /빈/폴더
```

## 배포

`.github/workflows/job.yml`: PR 은 시험만, `main` 에 들어가면 사이트를 만들어 `/srv/job` 에 올린다. 날마다 22:40 채용 공고 수집 뒤, 달마다 23~27일 01:00 국민연금 수집 뒤에도 다시 만든다.

같은 DB 를 나라지원·내집셈·문연약국이 쓴다. 국민연금 한 달치는 55만 줄을 두 표에 넣는 큰 쓰기라 다른 사이트의 새벽 수집(04:30~07:00)과 겹치지 않게 돌린다. DB 가 바쁘면 수집기가 쉬었다 다시 넣고, 넣다 멈춘 달은 다시 돌리면 이어서 넣는다.

처음 열 때 한 번:
1. Cloudflare DNS 에 `job` A 레코드(서버 IP, **DNS only**). Caddy 가 인증서를 스스로 받는다.
2. Search Console 에 `job.knowhow-it.com` 을 도메인 속성으로 따로 등록하고 `sitemap.xml` 을 낸다.
3. 고용24 키는 서비스마다 따로 나온다. 고용24 "신청현황" 표를 통째로 복사해 GitHub Secrets `WORK24_KEYS` 에 넣는다(수집기가 서비스 이름 곁의 키를 골라 쓴다). 사람인 키는 `SARAMIN_ACCESS_KEY`. 없거나 승인받지 않은 서비스는 그 출처만 건너뛴다.

## 지켜야 할 것

- 고용24 자료는 출처를 밝히고 공고마다 고용24 로 가는 단추를 둔다. 사람인 자료는 "Powered by 취업 사람인"과 링크를 둔다. 공고 본문은 저장하지 않는다.
- API 가 없는 민간 채용 사이트는 긁지 않는다(약관과 robots 가 막는다).
