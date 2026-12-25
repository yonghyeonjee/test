#!/bin/bash
# 나라지원 지킴이. systemd 타이머(jiwon-watchdog.timer)가 1분마다 돌린다.
#
# 2026-10-08 02:00 UTC: Node 가 죽지는 않았는데 답을 안 했다. 힙이 상한(512MB)까지 자라 RSS 625MB 가 되자
# MemoryHigh(640MB) 에 걸려 커널이 되돌려 보내기(throttle)만 하고 죽이지는 않았다 — 기계는 스왑을 긁고
# 3000 포트는 15초가 지나도 응답이 없었다. Restart=always 는 "죽어야" 다시 띄우므로 이런 상태는 못 잡는다.
# 그래서 바깥에서 묻는다: 10초 안에 robots.txt(가벼운 쪽)를 못 받는 일이 연달아 두 번이면 다시 띄운다.
# 배포가 다시 띄우는 3초 사이에 한 번 실패하는 것은 한 번뿐이라 건드리지 않는다.
# 2026-10-30: 살아 있다는 것만으로는 모자란다. 10/6·8·10 에는 Node 가 답은 했는데 그 답이 Next 기본 오류 화면
# ("Application error…")을 200 으로 낸 것이었고, 구글은 그 화면을 쪽 내용으로 저장해 다른 사이트의 같은 오류 화면과
# 한 묶음(카지노 표준)으로 묶었다. 구글 쪽 설명으로는 그런 묶음에서 빠져나오기 어렵다. 그래서 첫 화면 본문에 우리 글이
# 있고 오류 문구가 없는지도 본다. 첫 화면은 ISR 캐시라 가볍다. 두 번 연속 내용이 이상하면 다시 띄운다(아래 같은 셈).
# 2026-12-26 사이트 이름이 "K나라지원"에서 "나라지원"으로 돌아갔다. 첫 화면에서 찾는 글자를 "나라지원"으로 둔다 —
# 두 이름 모두에 들어 있어, 이 파일과 사이트 가운데 어느 쪽이 먼저 바뀌어도 멀쩡한 서버를 다시 띄우지 않는다.
STATE=/run/jiwon-watchdog.fails
BODY=$(curl -s -m 10 -H "Host: jiwon.knowhow-it.com" http://127.0.0.1:3000/ 2>/dev/null)
if curl -sf -m 10 -o /dev/null http://127.0.0.1:3000/robots.txt    && printf '%s' "$BODY" | grep -q "나라지원"    && ! printf '%s' "$BODY" | grep -qE "Application error|Internal Server Error|client-side exception"; then
  echo 0 > "$STATE"
  exit 0
fi
n=$(( $(cat "$STATE" 2>/dev/null || echo 0) + 1 ))
echo "$n" > "$STATE"
# 2026-11-15 CPU 버스트가 바닥나 느린 것(steal)이면 다시 띄우지 않는다. 다시 띄우면 메모리 캐시가 비어 첫 화면부터
# 새로 그리느라 CPU 를 더 쓰고, 그 사이 또 10초를 넘겨 다시 띄우는 일이 되풀이됐다(11/14 15:56~17:12 열 번).
# 메모리가 높은 경우(10/8 같은 힙 부풂)는 그대로 다시 띄운다.
CPU60=$(awk '/^some/{for(i=1;i<=NF;i++) if($i ~ /^avg60=/){split($i,a,"="); print int(a[2])}}' /proc/pressure/cpu 2>/dev/null || echo 0)
MEM=$(systemctl show jiwon -p MemoryCurrent --value 2>/dev/null || echo 0)
if [ "$n" -ge 2 ] && [ "${CPU60:-0}" -ge 30 ] && [ "${MEM:-0}" -lt 471859200 ]; then
  logger -t jiwon-watchdog "느림 ${n}회 연속이지만 CPU 압박 ${CPU60}%·메모리 ${MEM} — CPU 부족이라 다시 띄우지 않음"
  exit 0
fi
if [ "$n" -ge 2 ]; then
  logger -t jiwon-watchdog "3000 포트가 10초 안에 답하지 않거나 첫 화면이 오류 화면 ${n}회 연속 — jiwon 다시 띄움 (메모리 $(systemctl show jiwon -p MemoryCurrent --value 2>/dev/null))"
  systemctl restart jiwon
  echo 0 > "$STATE"
fi
