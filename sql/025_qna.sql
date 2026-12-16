-- 질문과 답 게시판(2026-12-03). 자주 묻는 질문 하나가 주소(slug) 하나를 가진다.
--   slug     : 주소 조각(예: marketing-public-jobs). 한 번 정하면 바꾸지 않는다.
--   question : 대표 질문 한 줄
--   answer   : 본문(Claude 초안을 사람이 검토한 것). status 가 draft 면 공개하지 않는다.
--   status   : draft(초안) · published(공개)
--   terms    : 이 질문을 만든 찾는 말(예: '마케팅 공공'). 같은 질문인지 찾을 때 쓴다.
--   asked    : 이 질문이 들어온 횟수(helper_question 에서 모아 센다).
-- 읽기·쓰기는 서버(service_role)만. 브라우저에 직접 열지 않는다.

create table if not exists public.qna (
  id         bigint generated always as identity primary key,
  slug       text not null unique,
  question   text not null,
  answer     text,
  status     text not null default 'draft' check (status in ('draft', 'published')),
  terms      text,
  asked      int  not null default 0,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists qna_status_idx on public.qna (status, updated_at desc);
alter table public.qna enable row level security;
revoke all on table public.qna from anon, authenticated;
