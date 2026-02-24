#!/bin/bash
# 개발 환경 변경사항을 프로덕션에 적용하는 스크립트

echo "📦 프로덕션 배포 시작..."

# 1. 프로덕션 서버 종료
pkill -9 -f "uvicorn.*8502" 2>/dev/null
sleep 1

# 2. 프로덕션 서버 재시작
cd /home/gksdm/kubaweb_fastapi
source venv/bin/activate

export KUBA_ENV="production"
export KUBA_DATA_DIR="/home/gksdm/kubaweb_fastapi/data"

nohup uvicorn app.main:app --host 0.0.0.0 --port 8502 --reload --log-level error > /tmp/uvicorn_prod.log 2>&1 &

sleep 2

# 서버 상태 확인
if curl -s http://localhost:8502/health > /dev/null 2>&1; then
    echo "✅ 프로덕션 서버 배포 완료!"
else
    echo "⚠️ 서버 시작 확인 중... (몇 초 후 다시 확인하세요)"
fi

echo "로그 확인: tail -f /tmp/uvicorn_prod.log"
