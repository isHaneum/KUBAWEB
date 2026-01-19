"""
KUBA 장소 추천 모듈
활동 장소 추천 기능
"""
import requests
from bs4 import BeautifulSoup


# 안암/고대 근처 추천 장소 (정적 데이터)
RECOMMENDED_PLACES = {
    "밥집": [
        {"name": "고파스타", "location": "안암역", "category": "양식", "rating": "4.5"},
        {"name": "봉추찜닭", "location": "고대앞", "category": "한식", "rating": "4.3"},
        {"name": "서브웨이 안암역점", "location": "안암역", "category": "샌드위치", "rating": "4.2"},
        {"name": "육쌈냉면", "location": "고대앞", "category": "한식", "rating": "4.4"},
        {"name": "맘스터치 안암점", "location": "안암역", "category": "패스트푸드", "rating": "4.0"},
        {"name": "스시히로바", "location": "안암동", "category": "일식", "rating": "4.6"},
        {"name": "돈까스클럽", "location": "고대앞", "category": "일식", "rating": "4.5"},
    ],
    "카페": [
        {"name": "스타벅스 고려대점", "location": "고대앞", "category": "카페", "rating": "4.2"},
        {"name": "이디야 안암점", "location": "안암역", "category": "카페", "rating": "4.0"},
        {"name": "투썸플레이스 고대앞점", "location": "고대앞", "category": "카페", "rating": "4.3"},
        {"name": "카페온더플랜", "location": "안암동", "category": "카페", "rating": "4.5"},
        {"name": "할리스 고대점", "location": "고대앞", "category": "카페", "rating": "4.1"},
    ],
    "술집": [
        {"name": "포차 익스프레스", "location": "고대앞", "category": "술집", "rating": "4.2"},
        {"name": "청춘소반", "location": "안암동", "category": "막걸리", "rating": "4.4"},
        {"name": "88포차", "location": "고대앞", "category": "포차", "rating": "4.0"},
    ],
    "놀거리": [
        {"name": "고대 중앙도서관", "location": "교내", "category": "공부", "rating": "4.8"},
        {"name": "노래방 무인텔", "location": "안암역", "category": "노래방", "rating": "4.1"},
        {"name": "피씨방 게임존", "location": "고대앞", "category": "PC방", "rating": "4.0"},
        {"name": "당구장 풀하우스", "location": "안암동", "category": "당구", "rating": "4.2"},
    ]
}


def get_recommendations(category: str = None):
    """
    추천 장소를 반환합니다.
    
    Args:
        category: 카테고리 (밥집, 카페, 술집, 놀거리) - None이면 전체
    
    Returns:
        추천 장소 리스트
    """
    if category and category in RECOMMENDED_PLACES:
        return RECOMMENDED_PLACES[category]
    
    # 전체 반환
    all_places = []
    for places in RECOMMENDED_PLACES.values():
        all_places.extend(places)
    return all_places


def search_places(query: str):
    """
    장소명으로 검색합니다.
    
    Args:
        query: 검색어
    
    Returns:
        검색된 장소 리스트
    """
    results = []
    for category, places in RECOMMENDED_PLACES.items():
        for place in places:
            if (query.lower() in place['name'].lower() or 
                query.lower() in place['category'].lower() or
                query.lower() in place['location'].lower()):
                results.append({**place, 'category_type': category})
    return results


def get_random_recommendation(category: str = None):
    """
    랜덤 추천 장소를 반환합니다.
    """
    import random
    places = get_recommendations(category)
    if places:
        return random.choice(places)
    return None


# 네이버 카페 크롤링 (로그인 필요 - 추후 구현)
def crawl_kuba_cafe():
    """
    KUBA 네이버 카페에서 추천 장소를 크롤링합니다.
    주의: 네이버 카페는 로그인이 필요하므로 쿠키/세션 관리 필요
    
    현재는 정적 데이터 사용, 추후 API 또는 크롤링으로 대체 가능
    """
    # TODO: 네이버 로그인 후 크롤링 구현
    # 현재는 정적 데이터 반환
    return get_recommendations()
