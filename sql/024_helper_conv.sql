-- 2026-12-01 적용됨 (Supabase apply_migration; 사용자 요청 "이용자수도 좀 보고").
--
-- 도우미 이용자 수를 세려고 대화 번호(conv)를 붙인다. 도우미 창을 열 때마다 화면이 새로 만드는 무작위 값이고,
-- 브라우저에 남기지 않는다 — 같은 사람이 다시 열면 다른 번호다. 그래서 "몇 번의 대화"를 셀 뿐 사람을 가리키지 않는다.
--   kind 에 더한 값: open(창을 열었다, question 없음) · chip(첫 화면의 자주 묻는 질문 단추를 눌렀다, answer = 질문 번호)

alter table public.helper_question add column if not exists conv text;
alter table public.helper_question alter column question drop not null;
create index if not exists helper_question_conv_idx on public.helper_question (conv);
