-- 문연약국 관리자(2026-12-26). 사이트는 서버 앱이 없는 정적 파일이라, 로그인·저장·비밀번호 바꾸기를
-- DB 함수로 한다. 화면(/admin/)은 공개 anon 키로 이 함수들만 부른다.
--   yakguk_settings          화면에 쓰는 값(광고 지면, 검색엔진 확인 토큰, ads.txt). 누구나 읽는다 — 비밀이 없다.
--   yakguk_admins            관리자. 비밀번호는 bcrypt 해시(pgcrypto crypt)로만 둔다. anon 은 읽지도 못한다.
--   yakguk_admin_sessions    로그인 표. 8시간.
-- 첫 관리자는 배포(yakguk.yml)가 GitHub 비밀값 ADMIN_USER/ADMIN_PASSWORD(jiwon 과 같은 값)로 한 번 넣는다
-- (yakguk_admin_seed — service_role 만). 그 뒤 비밀번호는 관리자 화면에서 바꾼다. 다시 넣지 않는다.

create table if not exists public.yakguk_settings (
  key        text primary key,
  value      jsonb not null,
  updated_at timestamptz not null default now()
);
alter table public.yakguk_settings enable row level security;
drop policy if exists yakguk_settings_read on public.yakguk_settings;
create policy yakguk_settings_read on public.yakguk_settings for select to anon, authenticated using (true);
grant select on public.yakguk_settings to anon, authenticated;
revoke insert, update, delete, truncate on public.yakguk_settings from anon, authenticated;  -- 쓰기는 yakguk_admin_save 로만

create table if not exists public.yakguk_admins (
  username   text primary key,
  pass_hash  text not null,
  updated_at timestamptz not null default now()
);
alter table public.yakguk_admins enable row level security;
revoke all on public.yakguk_admins from anon, authenticated;

create table if not exists public.yakguk_admin_sessions (
  token      text primary key,
  username   text not null references public.yakguk_admins(username) on delete cascade,
  expires_at timestamptz not null
);
alter table public.yakguk_admin_sessions enable row level security;
revoke all on public.yakguk_admin_sessions from anon, authenticated;

-- 로그인 실패 기록(마구 넣어 보기 막기): 10분에 5번 틀리면 10분 쉰다.
create table if not exists public.yakguk_admin_fails (
  at timestamptz not null default now()
);
alter table public.yakguk_admin_fails enable row level security;
revoke all on public.yakguk_admin_fails from anon, authenticated;

create or replace function public.yakguk_admin_seed(u text, p text) returns boolean
language plpgsql security definer set search_path = public, extensions as $$
begin
  if coalesce(trim(u), '') = '' or coalesce(trim(p), '') = '' then return false; end if;
  if exists (select 1 from yakguk_admins) then return false; end if;  -- 이미 있으면 건드리지 않는다
  insert into yakguk_admins(username, pass_hash) values (trim(u), crypt(trim(p), gen_salt('bf', 10)));
  return true;
end $$;
revoke all on function public.yakguk_admin_seed(text, text) from public, anon, authenticated;
grant execute on function public.yakguk_admin_seed(text, text) to service_role;

create or replace function public.yakguk_admin_login(u text, p text) returns text
language plpgsql security definer set search_path = public, extensions as $$
declare t text;
begin
  delete from yakguk_admin_fails where at < now() - interval '10 minutes';
  delete from yakguk_admin_sessions where expires_at < now();
  if (select count(*) from yakguk_admin_fails) >= 5 then
    raise exception '로그인을 여러 번 틀렸어요. 10분 뒤에 다시 해 주세요.';
  end if;
  if not exists (select 1 from yakguk_admins where username = trim(u) and pass_hash = crypt(trim(p), pass_hash)) then
    insert into yakguk_admin_fails default values;
    return null;
  end if;
  t := encode(gen_random_bytes(32), 'hex');
  insert into yakguk_admin_sessions(token, username, expires_at) values (t, trim(u), now() + interval '8 hours');
  return t;
end $$;

create or replace function public.yakguk_admin_who(t text) returns text
language sql stable security definer set search_path = public as $$
  select username from yakguk_admin_sessions where token = t and expires_at > now()
$$;
revoke all on function public.yakguk_admin_who(text) from public, anon, authenticated;

create or replace function public.yakguk_admin_save(t text, k text, v jsonb) returns boolean
language plpgsql security definer set search_path = public as $$
begin
  if yakguk_admin_who(t) is null then raise exception '다시 로그인해 주세요.'; end if;
  if k not in ('ads_on', 'ads', 'seo', 'ads_txt') then raise exception '모르는 설정: %', k; end if;
  insert into yakguk_settings(key, value, updated_at) values (k, v, now())
    on conflict (key) do update set value = excluded.value, updated_at = now();
  return true;
end $$;

create or replace function public.yakguk_admin_password(t text, old_p text, new_p text) returns boolean
language plpgsql security definer set search_path = public, extensions as $$
declare u text := yakguk_admin_who(t);
begin
  if u is null then raise exception '다시 로그인해 주세요.'; end if;
  if length(trim(coalesce(new_p, ''))) < 10 then raise exception '새 비밀번호는 10자 이상으로 해 주세요.'; end if;
  if not exists (select 1 from yakguk_admins where username = u and pass_hash = crypt(trim(old_p), pass_hash)) then
    raise exception '지금 비밀번호가 맞지 않아요.';
  end if;
  update yakguk_admins set pass_hash = crypt(trim(new_p), gen_salt('bf', 10)), updated_at = now() where username = u;
  delete from yakguk_admin_sessions where username = u and token <> t;  -- 다른 기기의 로그인은 끊는다
  return true;
end $$;

create or replace function public.yakguk_admin_logout(t text) returns boolean
language sql security definer set search_path = public as $$
  delete from yakguk_admin_sessions where token = t returning true
$$;

revoke all on function public.yakguk_admin_login(text, text) from public;
revoke all on function public.yakguk_admin_save(text, text, jsonb) from public;
revoke all on function public.yakguk_admin_password(text, text, text) from public;
revoke all on function public.yakguk_admin_logout(text) from public;
grant execute on function public.yakguk_admin_login(text, text) to anon, authenticated;
grant execute on function public.yakguk_admin_save(text, text, jsonb) to anon, authenticated;
grant execute on function public.yakguk_admin_password(text, text, text) to anon, authenticated;
grant execute on function public.yakguk_admin_logout(text) to anon, authenticated;
