#!/bin/bash
# 매일 아침 7시: 오늘의 별자리 운세 캐시 갱신
# cron: 0 7 * * * /home/gksdm/kubaweb_fastapi/scripts/refresh_fortune.sh >> /home/gksdm/kubaweb_fastapi/data/fortune_refresh.log 2>&1

set -euo pipefail

DATE=$(date +%Y%m%d)
NOW=$(date +%H:%M:%S)
CACHE=/home/gksdm/kubaweb_fastapi/data/fortune_cache.json

echo "[$DATE $NOW] 별자리 운세 갱신 시작"

# 기존 캐시는 마지막 성공본이므로 선삭제하지 않는다.
RESPONSE=$(curl -sS --max-time 30 "http://localhost:8502/api/fortune" || true)

if [ -z "$RESPONSE" ]; then
    echo "[$DATE $(date +%H:%M:%S)] 갱신 실패: API 응답 없음"
    exit 1
fi

if PARSED=$(printf '%s' "$RESPONSE" | python3 -c 'import json,sys; d=json.load(sys.stdin); data=d.get("data") or []; source=d.get("source", ""); fetched=d.get("date", ""); assert isinstance(data, list) and len(data) > 0; print(f"{fetched}|{source}")' 2>/dev/null); then
    FETCHED_DATE=${PARSED%%|*}
    SOURCE=${PARSED#*|}
    if [ -f "$CACHE" ]; then
        echo "[$DATE $(date +%H:%M:%S)] 갱신 성공 (fetched: $FETCHED_DATE, source: $SOURCE, cache: preserved)"
    else
        echo "[$DATE $(date +%H:%M:%S)] 갱신 성공 (fetched: $FETCHED_DATE, source: $SOURCE, cache: missing)"
    fi
else
    echo "[$DATE $(date +%H:%M:%S)] 갱신 실패: ${RESPONSE:0:200}"
    exit 1
fi
