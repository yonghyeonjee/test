-- 2026-12-01 적용됨 (Supabase apply_migration; 사용자 요청 "생성된 내용이 저장되고 반복").
--
-- 직무별 자기소개서 예시. 채용 공고 상세의 "자기소개서 예시 보기"가 쓴다(web/app/api/cover-letter).
-- 직무(lib/jobRole 의 key, 29가지) 하나에 한 줄. 처음 누른 사람 때 Claude 로 만들어 저장하고,
-- 같은 직무의 다른 공고에서는 저장된 것을 그대로 보인다 — 직무 수만큼만 만든다.
--   status : pending(만드는 중) · ready(다 됨) · failed(실패, 3분 뒤 다시 시도)
--   updated_at : pending 이 3분 넘게 그대로면 만들다 죽은 것으로 보고 다시 맡는다.
-- 읽기·쓰기는 서버(service_role)만.

create table if not exists public.cover_letter (
  role_key   text primary key,
  role_name  text not null,
  status     text not null check (status in ('pending', 'ready', 'failed')),
  body       text,
  model      text,
  error      text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
alter table public.cover_letter enable row level security;
revoke all on table public.cover_letter from anon, authenticated;
