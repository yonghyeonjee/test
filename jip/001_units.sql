-- 층·면적·금액·계약일이 모두 같은 거래의 건수.
-- 새 건물을 통째로 판 날은 같은 층의 여러 집이 똑같은 값으로 신고돼 한 줄로 합쳐진다
-- (2026-12 마포구 매매 159건이 57줄). 거래량은 count(*) 가 아니라 sum(units) 로 센다.
alter table public.jip_sales add column if not exists units int not null default 1;
alter table public.jip_rents add column if not exists units int not null default 1;
