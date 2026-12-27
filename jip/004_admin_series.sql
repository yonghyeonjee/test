-- 내집셈 관리자 "날짜별 흐름"과 순위(2026-12-27). 읽기만 하는 함수 하나를 더한다. 표는 003_visits.sql 그대로다.
-- k 갈래(src · ref · page · device · hour), m 세는 것(people · visits · hits).
-- 돌려주는 것: [날짜, 값, 수] 줄들. 기간 합계가 큰 12개만(시간은 24개 모두). 나머지는 화면이 전체 합계에서 빼 (기타)로 둔다.
create or replace function public.jip_admin_series(t text, d1 date, d2 date, k text, m text) returns jsonb
language plpgsql stable security definer set search_path = public, pg_temp as $$
begin
  if jip_admin_who(t) is null then raise exception '다시 로그인해 주세요.'; end if;
  if d1 is null or d2 is null or d2 < d1 or d2 - d1 >= 800 then raise exception '날짜를 다시 골라 주세요.'; end if;
  if k is null or k not in ('src', 'ref', 'page', 'device', 'hour') or m is null or m not in ('people', 'visits', 'hits') then
    raise exception '없는 자료예요.';
  end if;
  return (
    with r as (
      select day, key, case m when 'people' then people when 'visits' then visits else hits end as n
        from jip_visits where kind = k and day between d1 and d2
    ), top as (
      select key from r group by key having sum(n) > 0 order by sum(n) desc, key limit case when k = 'hour' then 24 else 12 end
    )
    select coalesce(jsonb_agg(jsonb_build_array(r.day, r.key, r.n) order by r.day), '[]'::jsonb)
      from r join top using (key) where r.n > 0);
end $$;

revoke all on function public.jip_admin_series(text, date, date, text, text) from public;
grant execute on function public.jip_admin_series(text, date, date, text, text) to anon, authenticated;
