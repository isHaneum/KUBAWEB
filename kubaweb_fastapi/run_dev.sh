#!/bin/bash
# 개발 서버 실행 스크립트
# 포트 8503에서 실행 (프로덕션은 8502)

cd /home/gksdm/kubaweb_fastapi
source venv/bin/activate

export KUBA_ENV="development"
export KUBA_DATA_DIR="/home/gksdm/kubaweb_fastapi/data_dev"

# 개발용 데이터 디렉토리 생성 (없으면)
mkdir -p "$KUBA_DATA_DIR/interview_teams"

# 프로덕션 데이터 복사 (최초 1회)
if [ ! -f "$KUBA_DATA_DIR/users.csv" ]; then
    echo "프로덕션 데이터를 개발 환경으로 복사 중..."
    cp -r /home/gksdm/kubaweb_fastapi/data/* "$KUBA_DATA_DIR/" 2>/dev/null || true
fi

echo "🔧 개발 서버 시작 (포트 8503)"
echo "   접속: http://localhost:8503"
echo "   환경: $KUBA_ENV"
echo "   데이터: $KUBA_DATA_DIR"
echo ""

uvicorn app.main:app --host 0.0.0.0 --port 8503 --reload
