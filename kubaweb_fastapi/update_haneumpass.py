#!/usr/bin/env python3
"""
유한음 비밀번호 업데이트 스크립트
"""
import pandas as pd
import hashlib
import secrets
from pathlib import Path

def hash_password(password: str):
    """비밀번호 해시 생성"""
    salt = secrets.token_hex(16)
    pw_hash = hashlib.sha256((password + salt).encode()).hexdigest()
    return pw_hash, salt

def update_haneum_password():
    """유한음 비밀번호를 'itisbetter2'로 업데이트"""
    csv_path = Path("/home/gksdm/kubaweb/data/users.csv")
    
    if not csv_path.exists():
        print(f"❌ 파일을 찾을 수 없습니다: {csv_path}")
        return False
    
    # CSV 읽기
    df = pd.read_csv(csv_path)
    print(f"📊 전체 사용자 수: {len(df)}")
    
    # 유한음 중복 확인
    haneum_mask = df["이름"] == "유한음"
    haneum_count = haneum_mask.sum()
    print(f"🔍 '유한음' 사용자 수: {haneum_count}")
    
    if haneum_count == 0:
        print("❌ 유한음 사용자를 찾을 수 없습니다.")
        return False
    
    # 백업
    backup_path = csv_path.parent / f"users_backup_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.csv"
    df.to_csv(backup_path, index=False)
    print(f"💾 백업 완료: {backup_path}")
    
    # 중복 제거 - 첫 번째만 남기고 나머지 삭제
    if haneum_count > 1:
        # 첫 번째 유한음의 인덱스
        first_idx = df[haneum_mask].index[0]
        # 나머지 유한음 삭제
        df = df[~haneum_mask | (df.index == first_idx)]
        print(f"🗑️  중복된 유한음 {haneum_count - 1}개 제거")
    
    # 새 비밀번호 설정
    new_password = "itisbetter2"
    pw_hash, salt = hash_password(new_password)
    
    # 유한음 비밀번호 업데이트
    haneum_mask = df["이름"] == "유한음"
    df.loc[haneum_mask, "비밀번호해시"] = pw_hash
    df.loc[haneum_mask, "솔트"] = salt
    df.loc[haneum_mask, "조"] = "운영진"
    df.loc[haneum_mask, "역할"] = "admin"
    
    # 저장
    df.to_csv(csv_path, index=False)
    print(f"\n✨ 유한음 비밀번호가 'itisbetter2'로 업데이트되었습니다.")
    print(f"📝 Hash: {pw_hash}")
    print(f"🔑 Salt: {salt}")
    return True

if __name__ == "__main__":
    import sys
    success = update_haneum_password()
    sys.exit(0 if success else 1)
