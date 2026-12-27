-- 내집셈 방문자 통계와 관리자(2026-12-26). 사이트는 서버 앱이 없는 정적 파일이라 세기·로그인·읽기를 DB 함수로 한다.
-- 화면(site/visit.js, site/admin.js)은 공개 anon 키로 아래 함수들만 부른다. 표는 anon 이 읽지도 쓰지도 못한다.
--   jip_visits           날마다의 합계만. 누가 왔는지 알 수 있는 값(IP, 쿠키 ID, 브라우저 정보)은 받지도 남기지도 않는다.
--   jip_admins           관리자. 비밀번호는 bcrypt 해시로만 둔다.
--   jip_admin_sessions   로그인 표. 8시간.
--   jip_admin_fails      로그인 실패 기록. 10분에 10번 틀리면 쉰다.
-- 첫 관리자는 배포(jip.yml)가 GitHub 비밀값 ADMIN_USER/ADMIN_PASSWORD 로 한 번 넣는다(jip_admin_seed — service_role 만).

-- kind: total(key 빈칸) · hour(0~23) · src(들어온 곳 갈래) · ref(보낸 사이트) · page(주소) · device(m, pc)
-- people 그날 처음 온 브라우저 · visits 들어온 횟수 · hits 쪽을 본 횟수
create table if not exists public.jip_visits (
  day    date not null,
  kind   text not null,
  key    text not null default '',
  people integer not null default 0,
  visits integer not null default 0,
  hits   integer not null default 0,
  primary key (day, kind, key)
);
alter table public.jip_visits enable row level security;
revoke all on public.jip_visits from anon, authenticated;

create table if not exists public.jip_admins (
  username   text primary key,
  pass_hash  text not null,
  updated_at timestamptz not null default now()
);
alter table public.jip_admins enable row level security;
revoke all on public.jip_admins from anon, authenticated;

create table if not exists public.jip_admin_sessions (
  token      text primary key,
  username   text not null references public.jip_admins(username) on delete cascade,
  expires_at timestamptz not null
);
alter table public.jip_admin_sessions enable row level security;
revoke all on public.jip_admin_sessions from anon, authenticated;

create table if not exists public.jip_admin_fails (
  at timestamptz not null default now()
);
alter table public.jip_admin_fails enable row level security;
revoke all on public.jip_admin_fails from anon, authenticated;

-- 쪽 하나를 볼 때마다 한 번. 누구나 부를 수 있어 값은 정해진 꼴만 받고, 하루에 늘어나는 줄 수를 막아 둔다.
create or replace function public.jip_visit(p_path text, p_fresh boolean default false, p_entry boolean default false,
                                            p_src text default null, p_ref text default null, p_mobile boolean default false)
returns void language plpgsql security definer set search_path = public, pg_temp as $$
declare
  t    timestamp := now() at time zone 'Asia/Seoul';
  d    date := t::date;
  ua   text := coalesce(nullif(current_setting('request.headers', true), '')::json ->> 'user-agent', '');
  pg   text := p_path;
  rf   text := lower(p_ref);
  fr   integer := (coalesce(p_fresh, false))::int;
  en   integer := (coalesce(p_entry, false))::int;
begin
  if ua ~* 'bot|crawl|spider|slurp|headless|lighthouse|python|curl' then return; end if;
  if pg is null or pg !~ '^/' or length(pg) > 200 then return; end if;
  if coalesce((select hits from jip_visits where day = d and kind = 'total' and key = ''), 0) >= 300000 then return; end if;
  if not exists (select 1 from jip_visits where day = d and kind = 'page' and key = pg)
     and (select count(*) from jip_visits where day = d and kind = 'page') >= 2000 then pg := '(그 밖)'; end if;

  insert into jip_visits as v (day, kind, key, people, visits, hits)
  values (d, 'total', '', fr, en, 1),
         (d, 'hour', extract(hour from t)::int::text, fr, en, 1),
         (d, 'device', case when p_mobile then 'm' else 'pc' end, fr, en, 1),
         (d, 'page', pg, fr, en, 1)
  on conflict (day, kind, key) do update
     set people = v.people + excluded.people, visits = v.visits + excluded.visits, hits = v.hits + excluded.hits;

  if en = 1 then
    insert into jip_visits as v (day, kind, key, people, visits, hits)
    values (d, 'src', case when p_src in ('네이버', '구글', '다음', '빙', '카카오톡', 'SNS', '이웃 사이트', '직접') then p_src else '다른 사이트' end, fr, 1, 0)
    on conflict (day, kind, key) do update set people = v.people + excluded.people, visits = v.visits + 1;
    if rf ~ '^[a-z0-9.-]{3,80}$' then
      if not exists (select 1 from jip_visits where day = d and kind = 'ref' and key = rf)
         and (select count(*) from jip_visits where day = d and kind = 'ref') >= 300 then rf := '(그 밖)'; end if;
      insert into jip_visits as v (day, kind, key, people, visits, hits) values (d, 'ref', rf, fr, 1, 0)
      on conflict (day, kind, key) do update set people = v.people + excluded.people, visits = v.visits + 1;
    end if;
  end if;
end $$;

create or replace function public.jip_admin_seed(u text, p text) returns boolean
language plpgsql security definer set search_path = public, extensions, pg_temp as $$
begin
  if coalesce(trim(u), '') = '' or coalesce(trim(p), '') = '' then return false; end if;
  if exists (select 1 from jip_admins) then return false; end if;  -- 이미 있으면 건드리지 않는다
  insert into jip_admins(username, pass_hash) values (trim(u), crypt(trim(p), gen_salt('bf', 10)));
  return true;
end $$;

create or replace function public.jip_admin_login(u text, p text) returns text
language plpgsql security definer set search_path = public, extensions, pg_temp as $$
declare t text;
begin
  delete from jip_admin_fails where at < now() - interval '10 minutes';
  delete from jip_admin_sessions where expires_at < now();
  if (select count(*) from jip_admin_fails) >= 10 then
    raise exception '로그인을 여러 번 틀렸어요. 10분 뒤에 다시 해 주세요.';
  end if;
  if not exists (select 1 from jip_admins where username = trim(u) and pass_hash = crypt(trim(p), pass_hash)) then
    insert into jip_admin_fails default values;
    return null;
  end if;
  t := encode(gen_random_bytes(32), 'hex');
  insert into jip_admin_sessions(token, username, expires_at) values (t, trim(u), now() + interval '8 hours');
  return t;
end $$;

create or replace function public.jip_admin_who(t text) returns text
language sql stable security definer set search_path = public, pg_temp as $$
  select username from jip_admin_sessions where token = t and expires_at > now()
$$;

create or replace function public.jip_admin_password(t text, old_p text, new_p text) returns boolean
language plpgsql security definer set search_path = public, extensions, pg_temp as $$
declare u text := jip_admin_who(t);
begin
  if u is null then raise exception '다시 로그인해 주세요.'; end if;
  if length(trim(coalesce(new_p, ''))) < 10 then raise exception '새 비밀번호는 10자 이상으로 해 주세요.'; end if;
  if not exists (select 1 from jip_admins where username = u and pass_hash = crypt(trim(old_p), pass_hash)) then
    raise exception '지금 비밀번호가 맞지 않아요.';
  end if;
  update jip_admins set pass_hash = crypt(trim(new_p), gen_salt('bf', 10)), updated_at = now() where username = u;
  delete from jip_admin_sessions where username = u and token <> t;  -- 다른 기기의 로그인은 끊는다
  return true;
end $$;

create or replace function public.jip_admin_logout(t text) returns void
language sql security definer set search_path = public, pg_temp as $$
  delete from jip_admin_sessions where token = t
$$;

-- 고른 기간의 모든 숫자를 한 번에. prev 는 바로 앞 같은 길이의 기간이다.
create or replace function public.jip_admin_stats(t text, d1 date, d2 date) returns jsonb
language plpgsql stable security definer set search_path = public, pg_temp as $$
declare n integer := d2 - d1 + 1;
begin
  if jip_admin_who(t) is null then raise exception '다시 로그인해 주세요.'; end if;
  if n is null or n < 1 or n > 800 then raise exception '날짜를 다시 골라 주세요.'; end if;
  return jsonb_build_object(
    'first', (select min(day) from jip_visits),
    'days', (select jsonb_agg(jsonb_build_array(g::date, coalesce(v.people, 0), coalesce(v.visits, 0), coalesce(v.hits, 0)) order by g)
               from generate_series(d1::timestamp, d2::timestamp, interval '1 day') g
               left join jip_visits v on v.day = g::date and v.kind = 'total'),
    'prev', (select jsonb_build_array(coalesce(sum(people), 0), coalesce(sum(visits), 0), coalesce(sum(hits), 0))
               from jip_visits where kind = 'total' and day between d1 - n and d1 - 1),
    'by', (select coalesce(jsonb_object_agg(kind, items), '{}'::jsonb) from (
             select kind, jsonb_agg(jsonb_build_array(key, people, visits, hits) order by hits desc, visits desc, key) as items
               from (select kind, key, sum(people) as people, sum(visits) as visits, sum(hits) as hits,
                            row_number() over (partition by kind order by sum(hits) desc, sum(visits) desc, key) as rn
                       from jip_visits where kind <> 'total' and day between d1 and d2 group by kind, key) r
              where rn <= 30 group by kind) k));
end $$;

revoke all on function public.jip_visit(text, boolean, boolean, text, text, boolean) from public;
revoke all on function public.jip_admin_seed(text, text) from public, anon, authenticated;
revoke all on function public.jip_admin_who(text) from public, anon, authenticated;
revoke all on function public.jip_admin_login(text, text) from public;
revoke all on function public.jip_admin_password(text, text, text) from public;
revoke all on function public.jip_admin_logout(text) from public;
revoke all on function public.jip_admin_stats(text, date, date) from public;
grant execute on function public.jip_admin_seed(text, text) to service_role;
grant execute on function public.jip_visit(text, boolean, boolean, text, text, boolean) to anon, authenticated;
grant execute on function public.jip_admin_login(text, text) to anon, authenticated;
grant execute on function public.jip_admin_password(text, text, text) to anon, authenticated;
grant execute on function public.jip_admin_logout(text) to anon, authenticated;
grant execute on function public.jip_admin_stats(text, date, date) to anon, authenticated;
