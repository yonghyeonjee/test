-- 관리자 화면에서 넣는 비밀 값(2026-12-17). 처음 쓰는 곳: GA4 데이터 API 서비스 계정 키(key = 'ga').
-- site_settings 는 home_bundle_live 가 통째로 읽어 첫 화면 묶음에 싣는다 — 비밀은 거기 두지 않는다.
-- 서비스 키(service_role)로만 읽고 쓴다. anon·authenticated 는 아무것도 못 한다.
create table if not exists public.admin_secret (
  key text primary key,
  value jsonb not null,
  updated_at timestamptz not null default now()
);
alter table public.admin_secret enable row level security;
revoke all on table public.admin_secret from anon, authenticated;
