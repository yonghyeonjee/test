-- 국민연금 가입 사업장 내역(data.go.kr 파일데이터 15083277)으로 만드는 회사별 인원·추정 급여 통계 (2027-01-01).
-- 수집과 계산은 company/(nps.py, load.py)가 달마다 한다. 여기는 표만 둔다.
--   nps_params        보험료율·기준소득월액 상한(시행일과 함께). 바뀌면 줄을 더한다 — 코드는 고치지 않는다.
--   nps_months        넣은 달의 기록(그 달에 쓴 보험료율·상한, 사업장 수). 사이트가 "몇 월 기준"과 달마다의 추정에 쓴다.
--   nps_workplaces    가장 새 달의 등록 사업장 전체(55만 곳). 한 줄이 사업장 하나.
--   nps_monthly       달마다의 (사업장, 자료월, 가입자수, 고지금액, 취득, 상실). 추이를 본다.
--   nps_group_stats   묶음(전체·시도·시군구·업종·규모·업종×시도)마다 달마다의 평균·중앙값·사분위·최빈 구간.
--
-- 읽기: anon 에게 열어 둔다(공공데이터 그대로이고 이용허락범위 제한이 없다). 쓰기: 수집기가 서비스 키로만.
-- 금액은 모두 원 단위. 추정 월급 = 당월고지금액 ÷ 가입자수 ÷ 보험료율(세전, 국민연금 가입 기준, 소득 상한까지만 잡힌다).
-- 다시 돌려도 같은 결과다.

create extension if not exists pg_trgm with schema public;

-- ── 기준값 ───────────────────────────────────────────────────────────────
-- 그 달(자료월) 1일에 시행 중인 줄 가운데 가장 늦은 줄을 쓴다(company/nps.py pick_param).
-- 수집기는 파일로 값을 검사한다: 10인 이상 사업장의 1인당 고지액 최댓값이 상한 × 보험료율과 다르면 넣지 않고 멈춘다.
create table if not exists public.nps_params (
  key             text    not null check (key in ('rate', 'income_cap')),
  effective_from  date    not null,
  value           numeric not null,
  note            text,
  primary key (key, effective_from)
);

insert into public.nps_params (key, effective_from, value, note) values
  ('rate',       '1998-01-01', 0.09,    '사업장가입자 보험료율 9%(사용자 4.5% + 근로자 4.5%)'),
  ('rate',       '2026-01-01', 0.095,   '개정 국민연금법(2025-04-02 공포): 2026년부터 해마다 0.5%p 씩 올려 2033년 13%. 2026-11 자료로 확인'),
  ('rate',       '2027-01-01', 0.10,    '같은 법의 일정대로. 2027-01 자료가 오면 수집기의 검사로 확인된다'),
  ('income_cap', '2023-07-01', 5900000, '기준소득월액 상한(2023.7~2024.6)'),
  ('income_cap', '2024-07-01', 6170000, '기준소득월액 상한(2024.7~2025.6)'),
  ('income_cap', '2025-07-01', 6370000, '기준소득월액 상한(2025.7~2026.6)'),
  ('income_cap', '2026-07-01', 6590000, '기준소득월액 상한(2026.7~2027.6). 2026-11 자료로 확인')
on conflict (key, effective_from) do update set value = excluded.value, note = excluded.note;

-- ── 넣은 달 ──────────────────────────────────────────────────────────────
create table if not exists public.nps_months (
  ym          int primary key,            -- 자료생성년월 yyyymm
  rate        numeric not null,           -- 그 달에 쓴 보험료율
  income_cap  int     not null,           -- 그 달의 기준소득월액 상한(원)
  workplaces  int     not null,           -- 등록 사업장 수
  subs        bigint  not null,           -- 가입자 수 합
  source      text,                       -- 받은 파일의 이름
  loaded_at   timestamptz not null default now()
);

-- ── 사업장(가장 새 달) ────────────────────────────────────────────────────
-- wkey: 사업자등록번호 앞 6자리 + 이름 + 적용일자의 해시(63비트). 셋이 같은 사업장이 여럿일 때만 법정동코드와 순번을 더한다.
--       이름만으로는 안 된다(같은 이름이 2만 3천 가지). 만드는 법과 두 달 치 검증은 company/nps.py assign_keys.
-- pay:  1인당 추정 월급. 모든 사업장에 넣어 두지만, 화면은 가입자가 5명 미만이면 감춘다(한 사람의 급여와 거의 같아진다).
--       그 기준은 company/nps.py 의 MIN_SUBS_FOR_PAY 하나다. 이 표를 읽어 화면에 내는 쪽은 같은 기준을 지킬 것.
create table if not exists public.nps_workplaces (
  wkey         bigint primary key,
  ym           int      not null,          -- 이 줄의 자료월. 가장 새 달과 같다
  name         text     not null,
  name_key     text     not null,          -- 법인 표기·공백·기호를 뗀 이름(공고의 회사명과 잇는 데 쓴다)
  bizno6       text     not null,          -- 사업자등록번호 앞 6자리(뒤는 공개되지 않는다)
  kind         smallint not null,          -- 1 법인, 2 개인
  zip          text,
  addr_jibun   text,
  addr_road    text,
  bdong        text,                       -- 법정동코드 10자리
  hdong        text,                       -- 행정동코드 10자리
  sido         text     not null,          -- 시도코드 2자리
  sigungu      text     not null,          -- 시도 + 시군구 5자리
  ind_code     text,
  ind_name     text,
  applied      date,                       -- 적용일자(가입일)
  rejoined     date,
  subs         int      not null,          -- 가입자수
  amount       bigint   not null,          -- 당월고지금액(원)
  joined       int      not null,          -- 신규취득자수
  lost         int      not null,          -- 상실가입자수
  pay          int,                        -- 1인당 추정 월급(원). 가입자나 고지액이 0 이면 null
  pay_capped   boolean  not null default false,  -- 소득 상한의 97% 이상. 화면은 "이상"으로 쓴다
  ind_top_pct  smallint                    -- 같은 업종 사업장 가운데 위에서 몇 %(1~100). 업종이 30곳 미만이면 null
);
create index if not exists nps_workplaces_subs_idx     on public.nps_workplaces (subs desc);
create index if not exists nps_workplaces_ind_idx      on public.nps_workplaces (ind_name, subs desc);
create index if not exists nps_workplaces_sigungu_idx  on public.nps_workplaces (sigungu, subs desc);
-- 이름 찾기는 name_key 의 앞머리로 한다(nps_find). text_pattern_ops 라야 like '한빛%' 가 색인을 탄다. 같다(=)도 이 색인을 쓴다.
-- 달마다 55만 줄이 모두 바뀌는 표라 색인을 아낀다: 이름 조각 색인(gin trgm)은 쓰기가 무거워 두지 않는다.
create index if not exists nps_workplaces_name_key_pat on public.nps_workplaces (name_key text_pattern_ops);
drop index if exists public.nps_workplaces_name_trgm;
drop index if exists public.nps_workplaces_name_key_idx;

-- ── 달마다의 수 ──────────────────────────────────────────────────────────
-- 지난 달은 이 여섯 값만 남긴다. 그 달의 추정 월급은 amount ÷ subs ÷ nps_months.rate.
create table if not exists public.nps_monthly (
  wkey    bigint not null,
  amount  bigint not null,
  ym      int    not null,
  subs    int    not null,
  joined  int    not null,
  lost    int    not null,
  primary key (wkey, ym)
);

-- ── 묶음 통계 ────────────────────────────────────────────────────────────
-- kind: all 전체 · sido 시도 · sigungu 시군구 · industry 업종 · size 규모 구간 · industry_sido 업종×시도
-- code: sido 는 시도코드, sigungu 는 5자리, industry 는 업종명(코드는 한 이름에 여럿이라 이름으로 묶는다), size 는 '3-4'·'5-9'·'10-29'·'30-99'·'100-299'·'300-999'·'1000+'.
-- sido: industry_sido 일 때만 시도코드, 나머지는 ''.
-- n_all·subs_all 은 등록 사업장 전체, n·subs 와 급여 통계는 가입자와 고지액이 모두 양수인 사업장만.
-- 사업장이 30곳 미만인 묶음은 수만 있고 급여 통계는 null 이다. 'BIZ_NO미존재사업장'·'해당없음'은 업종 묶음에 없다.
-- mean 사업장 단순 평균, mean_w 가입자 가중 평균, median·q1·q3 사업장 기준, median_w 가입자 기준 중앙값,
-- mode·mode_w 는 10만 원 폭 구간의 아래 끝(사업장 기준·가입자 기준).
create table if not exists public.nps_group_stats (
  ym        int    not null,
  kind      text   not null check (kind in ('all', 'sido', 'sigungu', 'industry', 'size', 'industry_sido')),
  code      text   not null default '',
  sido      text   not null default '',
  name      text   not null default '',
  n_all     int    not null,
  subs_all  bigint not null,
  n         int    not null,
  subs      bigint not null,
  joined    int    not null,
  lost      int    not null,
  mean      int,
  mean_w    int,
  median    int,
  median_w  int,
  q1        int,
  q3        int,
  mode      int,
  mode_w    int,
  primary key (ym, kind, code, sido)
);
create index if not exists nps_group_stats_kind_idx on public.nps_group_stats (kind, code, sido, ym);

-- ── 권한 ─────────────────────────────────────────────────────────────────
alter table public.nps_params      enable row level security;
alter table public.nps_months      enable row level security;
alter table public.nps_workplaces  enable row level security;
alter table public.nps_monthly     enable row level security;
alter table public.nps_group_stats enable row level security;

drop policy if exists nps_params_read      on public.nps_params;
drop policy if exists nps_months_read      on public.nps_months;
drop policy if exists nps_workplaces_read  on public.nps_workplaces;
drop policy if exists nps_monthly_read     on public.nps_monthly;
drop policy if exists nps_group_stats_read on public.nps_group_stats;
create policy nps_params_read      on public.nps_params      for select to anon, authenticated using (true);
create policy nps_months_read      on public.nps_months      for select to anon, authenticated using (true);
create policy nps_workplaces_read  on public.nps_workplaces  for select to anon, authenticated using (true);
create policy nps_monthly_read     on public.nps_monthly     for select to anon, authenticated using (true);
create policy nps_group_stats_read on public.nps_group_stats for select to anon, authenticated using (true);

revoke insert, update, delete, truncate on table
  public.nps_params, public.nps_months, public.nps_workplaces, public.nps_monthly, public.nps_group_stats
  from anon, authenticated;
grant select on table
  public.nps_params, public.nps_months, public.nps_workplaces, public.nps_monthly, public.nps_group_stats
  to anon, authenticated;

-- ── 달 바꾸기 ────────────────────────────────────────────────────────────
-- 새 달을 다 넣은 뒤 수집기가 부른다: 새 달 파일에 없는(탈퇴했거나 공개 문턱 아래로 내려간) 사업장을 nps_workplaces 에서 지운다.
-- nps_monthly 의 지난 줄은 남는다. 지운 줄 수를 돌려준다.
create or replace function public.nps_finish_month(p_ym int)
returns int
language plpgsql
security invoker
set search_path = public
set statement_timeout = '120s'
as $$
declare
  n int;
  have int;
begin
  select count(*) into have from public.nps_workplaces where ym = p_ym;
  if have < 400000 then
    raise exception '새 달(%) 줄이 %줄뿐이라 지우지 않는다', p_ym, have;
  end if;
  delete from public.nps_workplaces where ym < p_ym;
  get diagnostics n = row_count;
  return n;
end $$;
revoke all on function public.nps_finish_month(int) from public, anon, authenticated;
grant execute on function public.nps_finish_month(int) to service_role;

-- ── 이름으로 찾기 ────────────────────────────────────────────────────────
-- 화면의 찾기 칸이 부른다. 법인 표기·공백·기호를 뗀 이름(name_key)이 q 로 시작하는 사업장을 가입자 많은 순으로 12곳,
-- 모자라면 q 가 가운데 든 사업장으로 채운다. 가입자 5명 미만은 급여를 주지 않는다(화면의 규칙과 같다).
-- wkey 는 글자로 준다(63비트라 브라우저의 숫자로는 끝자리가 틀어진다).
create or replace function public.nps_find(q text)
returns table (wkey text, name text, subs int, ind_name text, pay int, pay_capped boolean)
language plpgsql
stable
security invoker
set search_path = public
set statement_timeout = '2500ms'
as $$
declare
  k text := left(regexp_replace(lower(coalesce(q, '')), '[^[:alnum:]]', '', 'g'), 40);
  n int;
begin
  if length(k) < 2 then
    return;
  end if;
  -- 글자를 문장에 박아 넣어야(상수여야) 앞머리 찾기가 색인을 탄다. k 에는 글자와 숫자만 남아 있다.
  return query execute format(
    'select w.wkey::text, w.name, w.subs, w.ind_name, case when w.subs >= 5 then w.pay end, w.pay_capped
       from public.nps_workplaces w where w.name_key like %L order by w.subs desc, w.wkey limit 12', k || '%');
  get diagnostics n = row_count;
  if n < 12 then
    return query execute format(
      'select w.wkey::text, w.name, w.subs, w.ind_name, case when w.subs >= 5 then w.pay end, w.pay_capped
         from public.nps_workplaces w where w.name_key like %L and w.name_key not like %L order by w.subs desc, w.wkey limit %s',
      '%' || k || '%', k || '%', 12 - n);
  end if;
end $$;
revoke all on function public.nps_find(text) from public;
grant execute on function public.nps_find(text) to anon, authenticated, service_role;