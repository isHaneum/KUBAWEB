#!/usr/bin/env python3
"""
운영진 정보 업데이트 스크립트
"""
import pandas as pd
import sys
from pathlib import Path

# 운영진 구조
STAFF_STRUCTURE = {
    # 1조
    "정동욱": {"조": "1조", "역할": "leader", "직책": ""},
    "신수빈": {"조": "1조", "역할": "leader", "직책": "커뮤니케이션부장"},
    
    # 2조
    "곽희수": {"조": "2조", "역할": "leader", "직책": ""},
    "유정훈": {"조": "2조", "역할": "leader", "직책": "홍보부장"},
    
    # 3조
    "최지은": {"조": "3조", "역할": "leader", "직책": ""},
    "박찬호": {"조": "3조", "역할": "leader", "직책": "조직부장"},
    
    # 4조
    "이상엽": {"조": "4조", "역할": "leader", "직책": ""},
    "김민서": {"조": "4조", "역할": "leader", "직책": "기획부장"},
    
    # 5조
    "정택현": {"조": "5조", "역할": "leader", "직책": ""},
    "이수진": {"조": "5조", "역할": "leader", "직책": "총무부장"},
    
    # 6조
    "정동훈": {"조": "6조", "역할": "leader", "직책": ""},
    "조형진": {"조": "6조", "역할": "leader", "직책": "미디어부장"},
    
    # 7조
    "유한음": {"조": "7조", "역할": "admin", "직책": ""},  # 회장
    "박민주": {"조": "7조", "역할": "leader", "직책": ""},
}

def update_users():
    """사용자 데이터 업데이트"""
    csv_path = Path("/home/gksdm/kubaweb/data/users.csv")
    
    if not csv_path.exists():
        print(f"❌ 파일을 찾을 수 없습니다: {csv_path}")
        return False
    
    # CSV 읽기
    df = pd.read_csv(csv_path)
    print(f"📊 전체 사용자 수: {len(df)}")
    
    # 백업
    backup_path = csv_path.parent / f"users_backup_{pd.Timestamp.now().strftime('%Y%m%d_%H%M%S')}.csv"
    df.to_csv(backup_path, index=False)
    print(f"💾 백업 완료: {backup_path}")
    
    # 업데이트
    updated_count = 0
    for name, info in STAFF_STRUCTURE.items():
        mask = df["이름"] == name
        if mask.any():
            # 기존 사용자 업데이트
            df.loc[mask, "조"] = info["조"]
            df.loc[mask, "역할"] = info["역할"]
            df.loc[mask, "직책"] = info["직책"]
            updated_count += 1
            print(f"✅ {name}: {info['조']} - {info['역할']} - {info['직책'] or '조장'}")
        else:
            print(f"⚠️  {name}: 사용자를 찾을 수 없습니다")
    
    # 저장
    df.to_csv(csv_path, index=False)
    print(f"\n✨ 총 {updated_count}명의 운영진 정보가 업데이트되었습니다.")
    return True

if __name__ == "__main__":
    success = update_users()
    sys.exit(0 if success else 1)
