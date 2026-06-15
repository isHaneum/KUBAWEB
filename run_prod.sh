#!/bin/bash
# 프로덕션 서버 실행 스크립트
# 포트 8502에서 실행

cd /home/gksdm/kubaweb_fastapi
source venv/bin/activate

export KUBA_ENV="production"
export KUBA_DATA_DIR="/home/gksdm/kubaweb_fastapi/data"

echo "🚀 프로덕션 서버 시작 (포트 8502)"
echo "   접속: https://kuba46.art"
echo "   환경: $KUBA_ENV"
echo ""

# 프로덕션 실행: --workers 2 으로 동시 요청 처리 능력 향상, --reload 제거
nohup uvicorn app.main:app \
    --host 0.0.0.0 \
    --port 8502 \
    --workers 4 \
    --limit-concurrency 1000 \
    --limit-max-requests 50000 \
    --timeout-keep-alive 30 \
    --log-level warning \
    > /tmp/uvicorn_prod.log 2>&1 &
echo "서버 PID: $!"
echo "로그: /tmp/uvicorn_prod.log"
