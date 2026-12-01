-- 2026-12-01 적용됨 (Supabase apply_migration; 사용자 요청 "지원동기 같은 것을 기관에 맞게").
--
-- 자기소개서 예시를 직무 하나당 한 편(sql/021)에서 "기관 + 직무"당 한 편으로 바꾼다.
-- 같은 기관의 같은 직무 공고에서는 저장된 것을 다시 쓰고, 다른 기관이면 그 기관에 맞춰 새로 만든다.
--   org    : job_posts.org 그대로(기관 이름이 없는 공고는 '')
--   job_id : 처음 만들 때 쓴 공고(담당 업무·자격 요건을 그 공고 요약에서 읽었다)
-- 적용할 때 표는 비어 있었다.

alter table public.cover_letter add column if not exists org text not null default '';
alter table public.cover_letter add column if not exists job_id text;
alter table public.cover_letter drop constraint if exists cover_letter_pkey;
alter table public.cover_letter add primary key (role_key, org);
