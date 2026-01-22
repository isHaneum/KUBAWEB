"""
KUBA 캘린더 데이터베이스 관리
CSV 파일 초기화, 로드, 저장 기능
"""
import pandas as pd
import os
from config import FILES


# 엑셀 파일 경로 (나중에 업로드할 파일)
MEMBER_FILES = {
    "korean": "/home/gksdm/kubaweb/data/korean_members.xlsx",
    "foreign": "/home/gksdm/kubaweb/data/foreign_members.xlsx"
}


def init_files():
    """CSV 파일들을 초기화합니다."""
    # data 폴더 생성
    os.makedirs("/home/gksdm/kubaweb/data", exist_ok=True)
    
    if not os.path.exists(FILES["activity"]):
        pd.DataFrame(columns=["이름", "조", "날짜", "유형", "내용", "사진", "승인 상태"]).to_csv(
            FILES["activity"], index=False
        )
    if not os.path.exists(FILES["schedule"]):
        pd.DataFrame(columns=["일정명", "시작일", "종료일", "필참 여부", "시작 시간", "지각 마감"]).to_csv(FILES["schedule"], index=False)
    if not os.path.exists(FILES["votes"]):
        pd.DataFrame(
            columns=[
                "vote_id", "조", "제목", "설명", "날짜옵션", "마감일",
                "생성자", "생성일", "복수선택", "상태", "확정일"
            ]
        ).to_csv(FILES["votes"], index=False)
    if not os.path.exists(FILES["vote_responses"]):
        pd.DataFrame(columns=["vote_id", "이름", "선택날짜", "투표일"]).to_csv(
            FILES["vote_responses"], index=False
        )
    if not os.path.exists(FILES["vote_attendance"]):
        pd.DataFrame(columns=["vote_id", "이름", "참여여부", "응답일"]).to_csv(
            FILES["vote_attendance"], index=False
        )
    if not os.path.exists(FILES["attendance"]):
        pd.DataFrame(columns=["일정명", "날짜", "이름", "조", "체크시간", "상태"]).to_csv(
            FILES["attendance"], index=False
        )
    if not os.path.exists(FILES["notices"]):
        pd.DataFrame(columns=["제목", "내용", "중요", "작성자", "작성일"]).to_csv(
            FILES["notices"], index=False
        )
    if not os.path.exists(FILES["notice_reactions"]):
        pd.DataFrame(columns=["notice_id", "user", "like", "heart", "check"]).to_csv(
            FILES["notice_reactions"], index=False
        )


def load_csv(key):
    """지정된 키의 CSV 파일을 로드합니다."""
    init_files()
    try:
        return pd.read_csv(FILES[key])
    except:
        return pd.DataFrame()


def save_csv(key, df):
    """지정된 키로 DataFrame을 CSV 파일에 저장합니다."""
    df.to_csv(FILES[key], index=False)


def load_members(member_type="korean"):
    """
    멤버 엑셀 파일을 로드합니다.
    member_type: "korean" 또는 "foreign"
    반환: 이름 리스트
    """
    file_path = MEMBER_FILES.get(member_type)
    if file_path and os.path.exists(file_path):
        try:
            df = pd.read_excel(file_path)
            # '이름' 컬럼이 있다고 가정
            if '이름' in df.columns:
                return df['이름'].dropna().tolist()
            elif 'name' in df.columns:
                return df['name'].dropna().tolist()
            else:
                # 첫 번째 컬럼 사용
                return df.iloc[:, 0].dropna().tolist()
        except Exception as e:
            print(f"Error loading members: {e}")
            return []
    return []


def search_members(query, member_type="all"):
    """
    쿼리로 멤버 검색
    query: 검색어
    member_type: "korean", "foreign", "all"
    """
    results = []
    
    if member_type in ["korean", "all"]:
        korean_members = load_members("korean")
        results.extend([m for m in korean_members if query.lower() in m.lower()])
    
    if member_type in ["foreign", "all"]:
        foreign_members = load_members("foreign")
        results.extend([m for m in foreign_members if query.lower() in m.lower()])
    
    return results
