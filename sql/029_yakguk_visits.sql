-- 문연약국 방문자 통계(2026-12-26). 사람을 알아볼 수 있는 값(IP·쿠키 ID·브라우저 정보)은 두지 않고
-- 날짜별 합계만 센다. 한 줄 = (날짜, 갈래, 값) 의 수.
--   kind 'total'  key 'pv'(본 쪽 수) · 'uv'(그날 처음 온 사람 수 — 브라우저가 마지막 온 날짜로 가린다)
--   kind 'hour'   key '00'~'23'(한국 시각, 본 쪽 수)
--   kind 'ref'    key 들어온 곳(google·naver·daum·직접 …, 밖에서 들어올 때만)
--   kind 'page'   key 쪽 주소(/seoul/ …)
--   kind 'device' key mobile·tablet·pc (그날 처음 온 사람 기준)
-- 화면(site/app.js)이 yakguk_hit 를 부르고, 관리자 화면이 yakguk_admin_stats 로 기간 합계를 본다.

create table if not exists public.yakguk_visits (
  day  date not null,
  kind text not null,
  key  text not null,
  n    integer not null default 0,
  primary key (day, kind, key)
);
alter table public.yakguk_visits enable row level security;
revoke all on public.yakguk_visits from anon, authenticated;  -- 읽기·쓰기는 아래 함수로만

create or replace function public.yakguk_hit(p text, r text, d text, fresh boolean) returns void
language plpgsql security definer set search_path = public as $$
declare
  t   timestamptz := now();
  dy  date := (t at time zone 'Asia/Seoul')::date;
  hr  text := to_char(t at time zone 'Asia/Seoul', 'HH24');
  pg  text := left(coalesce(p, ''), 80);
  rf  text := left(regexp_replace(lower(coalesce(r, '')), '[^a-z0-9가-힣._-]', '', 'g'), 40);
  dv  text := case when d in ('mobile', 'tablet', 'pc') then d else 'pc' end;
begin
  if pg !~ '^/[a-z0-9가-힣·/_.() -]*$' then pg := '/'; end if;
  insert into yakguk_visits as v(day, kind, key, n) values
      (dy, 'total', 'pv', 1), (dy, 'hour', hr, 1), (dy, 'page', pg, 1)
    on conflict (day, kind, key) do update set n = v.n + 1;
  if fresh then
    insert into yakguk_visits as v(day, kind, key, n) values (dy, 'total', 'uv', 1), (dy, 'device', dv, 1)
      on conflict (day, kind, key) do update set n = v.n + 1;
  end if;
  if rf <> '' then
    insert into yakguk_visits as v(day, kind, key, n) values (dy, 'ref', rf, 1)
      on conflict (day, kind, key) do update set n = v.n + 1;
  end if;
end $$;
revoke all on function public.yakguk_hit(text, text, text, boolean) from public;
grant execute on function public.yakguk_hit(text, text, text, boolean) to anon, authenticated;

-- 기간(d1~d2, 둘 다 포함) 합계. 날짜별 줄, 시간대·들어온 곳·쪽(위 30)·기기.
create or replace function public.yakguk_admin_stats(t text, d1 date, d2 date) returns jsonb
language plpgsql stable security definer set search_path = public as $$
begin
  if yakguk_admin_who(t) is null then raise exception '다시 로그인해 주세요.'; end if;
  if d2 < d1 or d2 - d1 > 400 then raise exception '기간을 다시 골라 주세요.'; end if;
  return jsonb_build_object(
    'days', coalesce((select jsonb_agg(jsonb_build_object('day', g.day, 'pv', g.pv, 'uv', g.uv) order by g.day)
       from (select s.day::date as day,
                    coalesce(sum(v.n) filter (where v.key = 'pv'), 0) as pv,
                    coalesce(sum(v.n) filter (where v.key = 'uv'), 0) as uv
               from generate_series(d1, d2, interval '1 day') s(day)
               left join yakguk_visits v on v.day = s.day::date and v.kind = 'total'
              group by s.day) g), '[]'::jsonb),
    'hour', coalesce((select jsonb_object_agg(key, n) from (select key, sum(n) n from yakguk_visits
       where day between d1 and d2 and kind = 'hour' group by key) x), '{}'::jsonb),
    'device', coalesce((select jsonb_object_agg(key, n) from (select key, sum(n) n from yakguk_visits
       where day between d1 and d2 and kind = 'device' group by key) x), '{}'::jsonb),
    'ref', coalesce((select jsonb_agg(jsonb_build_array(key, n) order by n desc) from (select key, sum(n) n from yakguk_visits
       where day between d1 and d2 and kind = 'ref' group by key order by 2 desc limit 15) x), '[]'::jsonb),
    'page', coalesce((select jsonb_agg(jsonb_build_array(key, n) order by n desc) from (select key, sum(n) n from yakguk_visits
       where day between d1 and d2 and kind = 'page' group by key order by 2 desc limit 30) x), '[]'::jsonb)
  );
end $$;
revoke all on function public.yakguk_admin_stats(text, date, date) from public;
grant execute on function public.yakguk_admin_stats(text, date, date) to anon, authenticated;
