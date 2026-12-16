-- 2026-12-01 적용됨 (Supabase apply_migration; 사용자 요청 "질문을 파악하고 답변하고 모아서 다시 콘텐츠를 만들자").
--
-- 응답 도우미(오른쪽 아래 말풍선)에 들어온 질문과 답. 무엇을 묻는지 모아, 자주 묻는 것을 안내 글·정해진 답으로 만든다.
--   kind   : faq(정해진 답) · search(검색 결과) · none(못 찾음) · error
--   terms  : 질문에서 뽑은 찾는 말
--   n      : 찾은 건수(갈래 합)
--   answer : Claude 가 쓴 답(없으면 null — 정해진 답이나 검색만 한 것)
-- 사람·기기를 가리키는 값(IP·기기 열쇠·UA)은 적지 않는다. 화면에 "개인정보는 적지 말라"고 안내한다.
-- 읽기·쓰기는 서버(service_role)만.

create table if not exists public.helper_question (
  id       bigint generated always as identity primary key,
  at       timestamptz not null default now(),
  question text not null,
  terms    text,
  kind     text not null,
  n        int,
  answer   text,
  model    text
);
create index if not exists helper_question_at_idx on public.helper_question (at desc);
alter table public.helper_question enable row level security;
revoke all on table public.helper_question from anon, authenticated;
