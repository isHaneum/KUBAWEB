#!/bin/bash
# 일일 데이터 백업 스크립트

BACKUP_DIR="/home/gksdm/kubaweb_fastapi/backups"
DATA_DIR="/home/gksdm/kubaweb_fastapi/data"
DATE=$(date +%Y-%m-%d)
TIME=$(date +%H%M%S)

# 백업 디렉토리 생성
mkdir -p "$BACKUP_DIR/$DATE"

# 데이터 백업
cp -r "$DATA_DIR"/* "$BACKUP_DIR/$DATE/" 2>/dev/null

# 타임스탬프 파일 생성
echo "Backup created at $(date)" > "$BACKUP_DIR/$DATE/backup_info.txt"

echo "✅ 백업 완료: $BACKUP_DIR/$DATE"

# 30일 이상 된 백업 삭제 (선택)
find "$BACKUP_DIR" -type d -mtime +30 -exec rm -rf {} \; 2>/dev/null

# 백업 목록 표시
echo ""
echo "📁 최근 백업 목록:"
ls -la "$BACKUP_DIR" | tail -10
