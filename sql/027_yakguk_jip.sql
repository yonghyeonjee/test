-- 새 서비스 둘의 바탕 표(2026-12-24). 화면은 아직 없다 — 표만 먼저 둔다.
--   yakguk_*  지금 문 연 약국·병원 찾기 (국립중앙의료원 약국·병의원·응급의료기관 API)
--   jip_*     매매·전세·월세 비교 (국토교통부 실거래가 API, 금리)
--   kr_holidays 공휴일 (한국천문연구원 특일정보). 약국의 공휴일 영업시간을 고를 때 쓴다.
-- 앱과 배포는 사이트마다 따로 두고 DB 만 jiwon 과 같이 쓴다(docs/YAKGUK-JIP-PLAN.md).
--
-- 읽기: anon 에게 열어 둔다(공공데이터 그대로다). 쓰기: 수집기가 서비스 키로만.
-- 금액은 모두 원 단위 bigint. 좌표는 위도·경도 숫자로 둔다(PostGIS 는 쓰지 않는다 — 지금 DB 에 없고,
-- 반경 검색은 위도·경도 범위로 먼저 좁힌 뒤 앱에서 거리를 잰다).

-- ── 공휴일 ────────────────────────────────────────────────────────────────
create table if not exists public.kr_holidays (
  day   date primary key,
  name  text not null
);

-- ── 약국·병원 ─────────────────────────────────────────────────────────────
-- 한 줄이 기관 하나. hours 는 요일별 여닫는 시각: {"1":["0900","1800"], …, "8":["1000","1400"]}
-- 열쇠 1~7 = 월~일, 8 = 공휴일(API 의 dutyTime1s/1c … dutyTime8s/8c 그대로). 쉬는 날은 열쇠가 없다.
create table if not exists public.yakguk_places (
  id           bigint generated always as identity primary key,
  kind         text not null check (kind in ('pharmacy', 'hospital', 'emergency')),
  source_id    text not null,             -- 기관 ID(hpid)
  name         text not null,
  addr         text,
  tel          text,
  sido         text,
  sigungu      text,
  dong         text,                      -- 읍·면·동. 주소에서 뽑는다
  lat          double precision,
  lng          double precision,
  hours        jsonb not null default '{}'::jsonb,
  fetched_at   timestamptz not null default now(),
  unique (kind, source_id)
);
create index if not exists yakguk_places_area_idx on public.yakguk_places (sido, sigungu, dong, kind);
create index if not exists yakguk_places_geo_idx  on public.yakguk_places (lat, lng);

-- "영업시간이 달라요" 제보. 공공 자료의 시간이 실제와 다른 일이 잦다.
-- 서버가 서비스 키로만 넣고 읽는다(속도 제한은 앱에서). anon 은 아무것도 못 한다.
create table if not exists public.yakguk_reports (
  id          bigint generated always as identity primary key,
  place_id    bigint not null references public.yakguk_places (id) on delete cascade,
  message     text not null check (char_length(message) between 1 and 500),
  created_at  timestamptz not null default now()
);
create index if not exists yakguk_reports_place_idx on public.yakguk_reports (place_id, created_at desc);

-- ── 아파트 단지와 실거래 ──────────────────────────────────────────────────
create table if not exists public.jip_complexes (
  id            bigint generated always as identity primary key,
  apt_seq       text not null unique,     -- 실거래가 API 의 단지 일련번호(aptSeq)
  name          text not null,
  sigungu_code  text not null,            -- 법정동 시군구 코드 5자리(API 의 LAWD_CD)
  dong          text,                     -- 법정동 이름
  jibun         text,
  build_year    int,
  households    int,                      -- 공동주택 단지 기본정보에서. 없으면 null
  lat           double precision,
  lng           double precision
);
create index if not exists jip_complexes_sigungu_idx on public.jip_complexes (sigungu_code, dong);

-- 매매. 같은 거래가 두 번 들어가지 않게 (단지, 면적, 층, 계약일, 금액)을 하나로 본다.
-- 층이 비어 오는 줄도 겹쳐 들어가지 않게 nulls not distinct.
create table if not exists public.jip_sales (
  id          bigint generated always as identity primary key,
  complex_id  bigint not null references public.jip_complexes (id) on delete cascade,
  area_m2     numeric(7, 2) not null,     -- 전용면적
  floor       int,
  deal_date   date not null,              -- 계약일
  price       bigint not null,
  cancelled   boolean not null default false,  -- 계약 해제. 시세 계산에서 뺀다
  direct      boolean not null default false,  -- 직거래. 시세와 동떨어진 값이 많다
  unique nulls not distinct (complex_id, area_m2, floor, deal_date, price)
);
create index if not exists jip_sales_lookup_idx on public.jip_sales (complex_id, area_m2, deal_date desc);

-- 전월세. monthly 가 0 이면 전세다.
create table if not exists public.jip_rents (
  id          bigint generated always as identity primary key,
  complex_id  bigint not null references public.jip_complexes (id) on delete cascade,
  area_m2     numeric(7, 2) not null,
  floor       int,
  deal_date   date not null,
  deposit     bigint not null,
  monthly     bigint not null default 0,
  renewal     boolean not null default false,  -- 갱신 계약. 시세보다 낮은 일이 많아 따로 본다
  unique nulls not distinct (complex_id, area_m2, floor, deal_date, deposit, monthly)
);
create index if not exists jip_rents_lookup_idx on public.jip_rents (complex_id, area_m2, deal_date desc);

-- 금리 시계열. value 는 소수(4% = 0.0400).
--   kind: base(기준금리) · mortgage_avg · mortgage_min · jeonse_avg · jeonse_min · deposit_avg
create table if not exists public.jip_rates (
  kind    text not null,
  day     date not null,
  value   numeric(6, 4) not null,
  source  text not null,
  primary key (kind, day)
);

-- 법이 바뀌면 달라지는 값(취득세율, 중개보수 요율, 월세 세액공제, 정책대출 조건).
-- 코드에 박지 않고 시행일로 고른다: 계산하는 날보다 앞선 effective_from 중 가장 늦은 줄.
create table if not exists public.jip_params (
  key             text not null,
  effective_from  date not null,
  value           jsonb not null,
  note            text,
  primary key (key, effective_from)
);

-- ── 권한 ──────────────────────────────────────────────────────────────────
alter table public.kr_holidays    enable row level security;
alter table public.yakguk_places  enable row level security;
alter table public.yakguk_reports enable row level security;
alter table public.jip_complexes  enable row level security;
alter table public.jip_sales      enable row level security;
alter table public.jip_rents      enable row level security;
alter table public.jip_rates      enable row level security;
alter table public.jip_params     enable row level security;

drop policy if exists kr_holidays_read   on public.kr_holidays;
drop policy if exists yakguk_places_read on public.yakguk_places;
drop policy if exists jip_complexes_read on public.jip_complexes;
drop policy if exists jip_sales_read     on public.jip_sales;
drop policy if exists jip_rents_read     on public.jip_rents;
drop policy if exists jip_rates_read     on public.jip_rates;
drop policy if exists jip_params_read    on public.jip_params;
create policy kr_holidays_read   on public.kr_holidays   for select to anon, authenticated using (true);
create policy yakguk_places_read on public.yakguk_places for select to anon, authenticated using (true);
create policy jip_complexes_read on public.jip_complexes for select to anon, authenticated using (true);
create policy jip_sales_read     on public.jip_sales     for select to anon, authenticated using (true);
create policy jip_rents_read     on public.jip_rents     for select to anon, authenticated using (true);
create policy jip_rates_read     on public.jip_rates     for select to anon, authenticated using (true);
create policy jip_params_read    on public.jip_params    for select to anon, authenticated using (true);

-- 읽기만 준다. 넣기·고치기·지우기는 서비스 키만(RLS 정책이 없어도 막히지만 권한에서도 뺀다).
revoke insert, update, delete, truncate on table
  public.kr_holidays, public.yakguk_places, public.jip_complexes, public.jip_sales,
  public.jip_rents, public.jip_rates, public.jip_params
  from anon, authenticated;
revoke all on table public.yakguk_reports from anon, authenticated;
