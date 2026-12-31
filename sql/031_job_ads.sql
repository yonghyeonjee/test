-- 채용 공고를 날짜별로 센다 (2027-01-01). 두 갈래다.
--   1) job_post_daily_mv   이미 있는 job_posts(나라지원 수집기가 쓴다. 여기서는 읽기만)를 날짜 × 출처 × 갈래로 센 것.
--                          job_post_monthly·job_post_yearly 는 그것을 달·해로 묶은 뷰.
--   2) job_ads             새 출처(고용24, 사람인 …)의 공고 한 줄씩. API 는 지금 떠 있는 공고만 주므로 지난 날짜는 되살릴 수 없다.
--                          날마다 받아 처음 본 날(first_seen)·마지막으로 본 날(last_seen)·사라진 날(gone_on)을 적어야 날짜별 수가 쌓인다.
--      job_ad_daily        그날의 새 공고·떠 있는 공고·사라진 공고 수(출처 × 갈래). 공고 줄을 나중에 지워도 이 수는 남는다.
--      job_companies       공채 기업 정보(고용24 공채기업정보).
--      job_ad_runs         수집 기록.
-- 공고 본문은 두지 않는다(제목과 분류·날짜·원문 주소만). 수집은 company/jobs.py.
-- 읽기: anon 에게 열어 둔다. 쓰기: 수집기가 서비스 키로만. 다시 돌려도 같은 결과다.

-- ── 1) job_posts 날짜별 집계 ─────────────────────────────────────────────
-- day: 공고가 올라온 날. reg_date 를 쓰되 처음 본 날보다 늦을 수는 없다 — alio 는 reg_date 에 접수 시작일이 들어 있어서
--      (5,205건 모두 reg_date = start_date) 접수가 아직 시작되지 않은 공고가 미래 날짜로 잡힌다(2027-01-01 에 2027-02-01 이 1건).
-- dim: all 전체 · org 기관 · region 지역 · hire 기관 유형(국가·교육·지자체·공공) · recruit 채용 구분(신입·경력 …)
--      · sector 분야(쉼표로 여럿이면 각각 센다) · career 경력 · nation 나라(해외취업) · notice_type 공고 종류 · org_type 기관 구분
drop view if exists public.job_post_yearly;
drop view if exists public.job_post_monthly;
drop materialized view if exists public.job_post_daily_mv;

create materialized view public.job_post_daily_mv as
with p as (
  select source, org, region, hire, recruit, sectors, career, nation, type01, type02,
         least(reg_date, (first_seen_at at time zone 'Asia/Seoul')::date) as day
    from public.job_posts
   where reg_date is not null
)
select day, source, 'all'::text as dim, ''::text as val, count(*)::int as n from p group by 1, 2
union all
select day, source, 'org', btrim(org), count(*)::int from p where btrim(coalesce(org, '')) <> '' group by 1, 2, 4
union all
select day, source, 'region', region, count(*)::int from p where region is not null group by 1, 2, 4
union all
select day, source, 'hire', hire, count(*)::int from p where hire is not null group by 1, 2, 4
union all
select day, source, 'recruit', recruit, count(*)::int from p where recruit is not null group by 1, 2, 4
union all
select day, source, 'sector', btrim(s), count(*)::int from p, unnest(string_to_array(sectors, ',')) s where btrim(s) <> '' group by 1, 2, 4
union all
select day, source, 'career', career, count(*)::int from p where career is not null group by 1, 2, 4
union all
select day, source, 'nation', nation, count(*)::int from p where nation is not null group by 1, 2, 4
union all
select day, source, 'notice_type',
       case type01 when 'e01' then '공개경쟁채용' when 'e02' then '경력경쟁채용' when 'e03' then '계약직' when 'e04' then '행정지원인력'
                   when 'e06' then '공모직위' else type01 end,
       count(*)::int from p where type01 is not null group by 1, 2, 4
union all
select day, source, 'org_type',
       case type02 when 'g01' then '국가' when 'g02' then '지방' when 'g03' then '공공기관' when 'g04' then '교육청' else type02 end,
       count(*)::int from p where type02 is not null group by 1, 2, 4;

create unique index job_post_daily_mv_pk  on public.job_post_daily_mv (day, source, dim, val);
create index        job_post_daily_mv_dim on public.job_post_daily_mv (dim, val, day);

create view public.job_post_monthly with (security_invoker = true) as
select date_trunc('month', day)::date as month, source, dim, val, sum(n)::int as n
  from public.job_post_daily_mv group by 1, 2, 3, 4;

create view public.job_post_yearly with (security_invoker = true) as
select extract(year from day)::int as year, source, dim, val, sum(n)::int as n
  from public.job_post_daily_mv group by 1, 2, 3, 4;

grant select on public.job_post_daily_mv, public.job_post_monthly, public.job_post_yearly to anon, authenticated;

create or replace function public.refresh_job_post_daily()
returns void
language sql
security definer
set search_path = public
set statement_timeout = '120s'
as $$ refresh materialized view concurrently public.job_post_daily_mv $$;
revoke all on function public.refresh_job_post_daily() from public, anon, authenticated;
grant execute on function public.refresh_job_post_daily() to service_role;

-- 하루 두 번(한국 03:40, 15:40) 다시 센다.
select cron.schedule('job-post-daily', '40 6,18 * * *', 'select public.refresh_job_post_daily()');

-- ── 2) 새 출처의 공고 ────────────────────────────────────────────────────
-- 시도 이름을 한 가지로 맞춘다('서울특별시'·'서울' → '서울'). 광주와 전남은 2026년에 합쳐져 한 값이다.
create or replace function public.sido_key(s text)
returns text
language sql
immutable
as $$
  select case
    when s is null or btrim(s) = '' then null
    when s like '서울%' then '서울' when s like '부산%' then '부산' when s like '대구%' then '대구' when s like '인천%' then '인천'
    when s like '대전%' then '대전' when s like '울산%' then '울산' when s like '세종%' then '세종' when s like '경기%' then '경기'
    when s like '강원%' then '강원' when s like '충청북%' or s like '충북%' then '충북' when s like '충청남%' or s like '충남%' then '충남'
    when s like '전라북%' or s like '전북%' then '전북'
    when s like '전남광주%' or s like '광주%' or s like '전라남%' or s like '전남%' then '전남광주'
    when s like '경상북%' or s like '경북%' then '경북' when s like '경상남%' or s like '경남%' then '경남' when s like '제주%' then '제주'
    else null end
$$;

create table if not exists public.job_ads (
  id               bigint generated always as identity primary key,
  source           text not null,          -- work24(고용24 채용정보) · work24_open(고용24 공채속보) · saramin(사람인)
  source_id        text not null,          -- 출처 안의 번호(구인인증번호, 공채 순번, 공고 번호)
  title            text,
  company          text,
  company_key      text,                   -- 법인 표기·공백을 뗀 회사명(company/nps.py name_key. nps_workplaces.name_key 와 같은 규칙)
  bizno            text,                   -- 출처가 준 사업자등록번호(있을 때만)
  industry         text,
  region           text,                   -- 근무 지역(출처 표기 그대로)
  sido             text,                   -- sido_key(region)
  occupation       text,
  occupation_code  text,
  employment       text,                   -- 고용 형태
  career           text,
  education        text,
  salary_type      text,                   -- 연봉·월급·일급·시급
  salary           text,                   -- 출처 표기 그대로
  salary_min       bigint,                 -- 원
  salary_max       bigint,
  headcount        int,                    -- 모집 인원(출처가 줄 때만)
  posted           date,                   -- 등록일
  closes           date,                   -- 마감일. '채용 시까지' 같은 것은 null 이고 close_note 에 적는다
  close_note       text,
  url              text,                   -- 원문 주소
  first_seen       date not null,          -- 처음 본 날(한국 날짜)
  last_seen        date not null,          -- 마지막으로 본 날
  gone_on          date,                   -- 목록에서 사라진 것을 확인한 날. 다시 나타나면 null 로 돌아간다
  wkey             bigint,                 -- nps_workplaces 의 사업장. 확실할 때만 잇는다
  wkey_by          text,                   -- 'bizno'(사업자번호 앞 6자리와 이름이 모두 맞음) · 'name'(이름이 하나뿐이고 시도가 같음)
  unique (source, source_id)
);
create index if not exists job_ads_seen_idx    on public.job_ads (source, last_seen);
create index if not exists job_ads_first_idx   on public.job_ads (first_seen, source);
create index if not exists job_ads_company_idx on public.job_ads (company_key);
create index if not exists job_ads_wkey_idx    on public.job_ads (wkey) where wkey is not null;

create table if not exists public.job_ad_daily (
  day     date not null,
  source  text not null,
  dim     text not null,                   -- all · sido · employment · career · education · salary_type · industry · occupation
  val     text not null default '',
  n_new   int  not null default 0,         -- 그날 처음 본 공고
  n_open  int,                             -- 그날 떠 있던 공고. 목록을 끝까지 받지 못한 날은 null
  n_gone  int,                             -- 그날 사라진 것을 확인한 공고. 위와 같다
  primary key (day, source, dim, val)
);

create table if not exists public.job_companies (
  source       text not null,              -- work24_open
  source_id    text not null,              -- 채용기업번호
  name         text,
  company_key  text,
  bizno        text,
  class        text,                       -- 대기업·공기업·공공기관·중견기업·외국계
  homepage     text,
  summary      text,                       -- 출처가 준 한 줄 소개
  lat          double precision,
  lng          double precision,
  first_seen   date not null,
  last_seen    date not null,
  primary key (source, source_id)
);

create table if not exists public.job_ad_runs (
  id           bigint generated always as identity primary key,
  source       text not null,
  day          date not null,
  started_at   timestamptz not null default now(),
  finished_at  timestamptz,
  calls        int,
  fetched      int,
  complete     boolean,                    -- 목록을 끝까지 받았나. 아니면 사라진 공고를 표시하지 않는다
  note         text
);
create index if not exists job_ad_runs_day_idx on public.job_ad_runs (day desc, source);

alter table public.job_ads       enable row level security;
alter table public.job_ad_daily  enable row level security;
alter table public.job_companies enable row level security;
alter table public.job_ad_runs   enable row level security;
drop policy if exists job_ads_read       on public.job_ads;
drop policy if exists job_ad_daily_read  on public.job_ad_daily;
drop policy if exists job_companies_read on public.job_companies;
drop policy if exists job_ad_runs_read   on public.job_ad_runs;
create policy job_ads_read       on public.job_ads       for select to anon, authenticated using (true);
create policy job_ad_daily_read  on public.job_ad_daily  for select to anon, authenticated using (true);
create policy job_companies_read on public.job_companies for select to anon, authenticated using (true);
create policy job_ad_runs_read   on public.job_ad_runs   for select to anon, authenticated using (true);
revoke insert, update, delete, truncate on table public.job_ads, public.job_ad_daily, public.job_companies, public.job_ad_runs
  from anon, authenticated;
grant select on table public.job_ads, public.job_ad_daily, public.job_companies, public.job_ad_runs to anon, authenticated;

-- 수집이 끝나면 수집기가 부른다. 하는 일 셋:
--   (1) 목록을 끝까지 받은 날이면, 오늘 보이지 않은 공고에 사라진 날을 적는다.
--   (2) 오늘 처음 본 공고의 회사를 국민연금 사업장과 잇는다. 틀리게 잇느니 잇지 않는다:
--       사업자번호가 있으면 앞 6자리와 이름이 모두 맞는 사업장이 하나뿐일 때만, 없으면 이름이 전국에 하나뿐이고 시도가 같을 때만.
--   (3) 그날의 수를 job_ad_daily 에 다시 적는다.
create or replace function public.job_ads_finish(p_source text, p_day date, p_complete boolean)
returns json
language plpgsql
security invoker
set search_path = public
set statement_timeout = '300s'
as $$
declare
  n_gone int := 0;
  n_link int := 0;
  n_more int := 0;
begin
  if p_complete then
    update public.job_ads set gone_on = p_day
     where source = p_source and gone_on is null and last_seen < p_day;
    get diagnostics n_gone = row_count;
  end if;

  with cand as (
    select a.id, min(w.wkey) as wkey
      from public.job_ads a
      join public.nps_workplaces w on w.name_key = a.company_key and w.bizno6 = left(regexp_replace(a.bizno, '\D', '', 'g'), 6)
     where a.source = p_source and a.first_seen = p_day and a.wkey is null
       and length(regexp_replace(coalesce(a.bizno, ''), '\D', '', 'g')) >= 6 and length(a.company_key) >= 2
     group by a.id having count(*) = 1)
  update public.job_ads a set wkey = c.wkey, wkey_by = 'bizno' from cand c where a.id = c.id;
  get diagnostics n_link = row_count;

  with names as (
    select w.name_key, min(w.wkey) as wkey, min(w.sido) as sido
      from public.nps_workplaces w
     where w.name_key in (select company_key from public.job_ads
                           where source = p_source and first_seen = p_day and wkey is null and length(company_key) >= 4)
     group by w.name_key having count(*) = 1),
  sidos as (
    select code, public.sido_key(name) as k from public.nps_group_stats
     where kind = 'sido' and ym = (select max(ym) from public.nps_months))
  update public.job_ads a set wkey = n.wkey, wkey_by = 'name'
    from names n join sidos s on s.code = n.sido
   where a.source = p_source and a.first_seen = p_day and a.wkey is null and coalesce(a.bizno, '') = ''
     and a.company_key = n.name_key and a.sido is not null and a.sido = s.k;
  get diagnostics n_more = row_count;

  delete from public.job_ad_daily where day = p_day and source = p_source;
  insert into public.job_ad_daily (day, source, dim, val, n_new, n_open, n_gone)
  select p_day, p_source, d.dim, d.val,
         count(*) filter (where a.first_seen = p_day)::int,
         case when p_complete then count(*) filter (where a.last_seen = p_day)::int end,
         case when p_complete then count(*) filter (where a.gone_on = p_day)::int end
    from public.job_ads a
    cross join lateral (values ('all', ''), ('sido', a.sido), ('employment', a.employment), ('career', a.career),
                               ('education', a.education), ('salary_type', a.salary_type), ('industry', a.industry),
                               ('occupation', a.occupation)) as d(dim, val)
   where a.source = p_source and (a.last_seen = p_day or a.gone_on = p_day or a.first_seen = p_day) and d.val is not null
   group by d.dim, d.val;

  return json_build_object('gone', n_gone, 'linked_bizno', n_link, 'linked_name', n_more);
end $$;
revoke all on function public.job_ads_finish(text, date, boolean) from public, anon, authenticated;
grant execute on function public.job_ads_finish(text, date, boolean) to service_role;
