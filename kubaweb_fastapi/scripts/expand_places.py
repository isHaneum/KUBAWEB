"""
미션 장소 확장 스크립트
- 서울 구별 장소 (~100개)
- 경기 시/군별 장소 (5개씩)
- 그 외 지역 (~20개)
- 안암역에서의 이동 시간
- 카페/술집 하위 카테고리
"""
import json
import os

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_FILE = os.path.join(SCRIPT_DIR, '..', 'data', 'activity_places.json')

# ===== 서울 지역 장소 (구 3개씩 묶어 그룹) =====
SEOUL_PLACES = [
    # 종로구/중구/용산구 (도심)
    {"name": "경복궁", "name_en": "Gyeongbokgung Palace", "category": "미션", "location": "종로구", "region": "서울", "region_group": "종로·중구·용산", "food_type": "문화유적", "sub_type": "궁궐", "description": "조선의 법궁. 한복 입고 무료 입장 가능", "description_en": "Main Joseon dynasty palace. Free entry in hanbok", "travel_time": "30분", "address": "서울 종로구 사직로 161", "rating": 4.7},
    {"name": "북촌 한옥마을", "name_en": "Bukchon Hanok Village", "category": "미션", "location": "종로구", "region": "서울", "region_group": "종로·중구·용산", "food_type": "문화거리", "sub_type": "한옥마을", "description": "600년 역사의 전통 한옥 마을", "description_en": "600-year-old traditional hanok village", "travel_time": "25분", "address": "서울 종로구 계동길 37", "rating": 4.5},
    {"name": "인사동 쌈지길", "name_en": "Insadong Ssamziegil", "category": "미션", "location": "종로구", "region": "서울", "region_group": "종로·중구·용산", "food_type": "복합쇼핑몰", "sub_type": "공예거리", "description": "전통 공예품과 먹거리 복합 문화 공간", "description_en": "Traditional craft & food complex", "travel_time": "25분", "address": "서울 종로구 인사동길 44", "rating": 4.3},
    {"name": "창덕궁 후원", "name_en": "Changdeokgung Secret Garden", "category": "미션", "location": "종로구", "region": "서울", "region_group": "종로·중구·용산", "food_type": "문화유적", "sub_type": "궁궐", "description": "유네스코 세계문화유산. 비밀의 정원", "description_en": "UNESCO World Heritage secret garden", "travel_time": "25분", "address": "서울 종로구 율곡로 99", "rating": 4.8},
    {"name": "광장시장", "name_en": "Gwangjang Market", "category": "미션", "location": "종로구", "region": "서울", "region_group": "종로·중구·용산", "food_type": "전통시장", "sub_type": "먹거리", "description": "한국 최초의 상설시장. 빈대떡, 마약김밥 유명", "description_en": "Korea's first permanent market. Famous for bindaetteok", "travel_time": "20분", "address": "서울 종로구 창경궁로 88", "rating": 4.5},
    {"name": "명동 거리", "name_en": "Myeongdong Street", "category": "미션", "location": "중구", "region": "서울", "region_group": "종로·중구·용산", "food_type": "복합쇼핑몰", "sub_type": "번화가", "description": "한국 최대의 쇼핑 거리. K-뷰티 천국", "description_en": "Korea's biggest shopping district", "travel_time": "35분", "address": "서울 중구 명동길", "rating": 4.4},
    {"name": "남산타워", "name_en": "Namsan Tower", "category": "미션", "location": "중구", "region": "서울", "region_group": "종로·중구·용산", "food_type": "관광명소", "sub_type": "전망대", "description": "서울 360도 전망. 사랑의 자물쇠", "description_en": "360° Seoul panorama. Love locks", "travel_time": "40분", "address": "서울 용산구 남산공원길 105", "rating": 4.6},
    {"name": "을지로 노가리 골목", "name_en": "Euljiro Nogari Alley", "category": "미션", "location": "중구", "region": "서울", "region_group": "종로·중구·용산", "food_type": "문화거리", "sub_type": "먹거리", "description": "레트로 감성의 을지로. 노가리+맥주 골목", "description_en": "Retro Euljiro. Dried fish & beer alley", "travel_time": "25분", "address": "서울 중구 을지로 일대", "rating": 4.2},
    {"name": "용산 아이파크몰", "name_en": "Yongsan I'Park Mall", "category": "미션", "location": "용산구", "region": "서울", "region_group": "종로·중구·용산", "food_type": "복합쇼핑몰", "sub_type": "쇼핑", "description": "대형 복합 쇼핑몰. CGV, 서점 포함", "description_en": "Large shopping complex with CGV, bookstore", "travel_time": "40분", "address": "서울 용산구 한강대로23길 55", "rating": 4.3},
    {"name": "이태원 경리단길", "name_en": "Gyeongridan-gil", "category": "미션", "location": "용산구", "region": "서울", "region_group": "종로·중구·용산", "food_type": "문화거리", "sub_type": "외국인거리", "description": "다국적 레스토랑과 카페가 밀집한 거리", "description_en": "Multicultural restaurant & cafe street", "travel_time": "45분", "address": "서울 용산구 회나무로 일대", "rating": 4.3},
    {"name": "국립중앙박물관", "name_en": "National Museum of Korea", "category": "미션", "location": "용산구", "region": "서울", "region_group": "종로·중구·용산", "food_type": "문화시설", "sub_type": "전시/디자인", "description": "한국 최대 박물관. 무료 입장", "description_en": "Korea's largest museum. Free admission", "travel_time": "45분", "address": "서울 용산구 서빙고로 137", "rating": 4.7},

    # 성동구/광진구/동대문구 (동부)
    {"name": "성수동 카페거리", "name_en": "Seongsu-dong Cafe Street", "category": "미션", "location": "성동구", "region": "서울", "region_group": "성동·광진·동대문", "food_type": "카페", "sub_type": "카페거리", "description": "핫한 카페와 갤러리의 성지. 서울숲 근처", "description_en": "Trendy cafes & galleries near Seoul Forest", "travel_time": "25분", "address": "서울 성동구 성수동 일대", "rating": 4.5},
    {"name": "서울숲", "name_en": "Seoul Forest", "category": "미션", "location": "성동구", "region": "서울", "region_group": "성동·광진·동대문", "food_type": "야외활동", "sub_type": "공원", "description": "도심 속 대규모 공원. 사슴 먹이주기 체험", "description_en": "Large urban park. Deer feeding experience", "travel_time": "25분", "address": "서울 성동구 뚝섬로 273", "rating": 4.6},
    {"name": "뚝섬 한강공원", "name_en": "Ttukseom Hangang Park", "category": "미션", "location": "성동구", "region": "서울", "region_group": "성동·광진·동대문", "food_type": "야외활동", "sub_type": "공원", "description": "한강 자전거, 수영장, 음식 배달 가능", "description_en": "Han River cycling, pool, food delivery", "travel_time": "30분", "address": "서울 광진구 자양동", "rating": 4.4},
    {"name": "건대 커먼그라운드", "name_en": "Common Ground", "category": "미션", "location": "광진구", "region": "서울", "region_group": "성동·광진·동대문", "food_type": "복합쇼핑몰", "sub_type": "쇼핑", "description": "컨테이너 쇼핑몰. 영화관 있음", "description_en": "Container mall with cinema", "travel_time": "20분", "address": "서울 광진구 아차산로 200", "rating": 4.3},
    {"name": "건대 먹자골목", "name_en": "Konkuk Univ. Food Alley", "category": "미션", "location": "광진구", "region": "서울", "region_group": "성동·광진·동대문", "food_type": "문화거리", "sub_type": "먹거리", "description": "대학가 맛집 밀집 지역", "description_en": "University area restaurant cluster", "travel_time": "20분", "address": "서울 광진구 화양동", "rating": 4.2},
    {"name": "동대문 DDP", "name_en": "DDP (Dongdaemun Design Plaza)", "category": "미션", "location": "동대문구", "region": "서울", "region_group": "성동·광진·동대문", "food_type": "문화시설", "sub_type": "전시/디자인", "description": "자하 하디드 설계. 야경이 아름다운 랜드마크", "description_en": "Designed by Zaha Hadid. Beautiful night view", "travel_time": "20분", "address": "서울 중구 을지로 281", "rating": 4.5},
    {"name": "경동시장", "name_en": "Gyeongdong Market", "category": "미션", "location": "동대문구", "region": "서울", "region_group": "성동·광진·동대문", "food_type": "전통시장", "sub_type": "먹거리", "description": "한약재, 건어물 등 전통 시장", "description_en": "Traditional market with herbal medicine, dried fish", "travel_time": "15분", "address": "서울 동대문구 왕산로 31길", "rating": 4.1},

    # 마포구/서대문구/은평구 (서부)
    {"name": "홍대 거리", "name_en": "Hongdae Street", "category": "미션", "location": "마포구", "region": "서울", "region_group": "마포·서대문·은평", "food_type": "문화거리", "sub_type": "번화가", "description": "예술과 클럽 문화의 중심. 버스킹 공연", "description_en": "Art & club culture hub. Busking performances", "travel_time": "40분", "address": "서울 마포구 와우산로 일대", "rating": 4.5},
    {"name": "연남동 연트럴파크", "name_en": "Yeonnam-dong Yeontralpurk", "category": "미션", "location": "마포구", "region": "서울", "region_group": "마포·서대문·은평", "food_type": "야외활동", "sub_type": "공원", "description": "경의선 폐선부지 공원. 카페와 맛집 즐비", "description_en": "Gyeongui Line Forest Park with cafes", "travel_time": "40분", "address": "서울 마포구 연남동", "rating": 4.5},
    {"name": "망원 한강공원", "name_en": "Mangwon Hangang Park", "category": "미션", "location": "마포구", "region": "서울", "region_group": "마포·서대문·은평", "food_type": "야외활동", "sub_type": "공원", "description": "한강 피크닉 명소. 망원시장 근처", "description_en": "Han River picnic spot near Mangwon Market", "travel_time": "45분", "address": "서울 마포구 마포나루길 467", "rating": 4.5},
    {"name": "신촌 연세로", "name_en": "Sinchon Yonsei-ro", "category": "미션", "location": "서대문구", "region": "서울", "region_group": "마포·서대문·은평", "food_type": "문화거리", "sub_type": "번화가", "description": "대학가 번화가. 보행자 전용 거리", "description_en": "University district pedestrian street", "travel_time": "35분", "address": "서울 서대문구 연세로 일대", "rating": 4.2},
    {"name": "서대문형무소", "name_en": "Seodaemun Prison History Hall", "category": "미션", "location": "서대문구", "region": "서울", "region_group": "마포·서대문·은평", "food_type": "문화시설", "sub_type": "전시/디자인", "description": "일제강점기 역사 체험 공간", "description_en": "Japanese colonial era history museum", "travel_time": "30분", "address": "서울 서대문구 통일로 251", "rating": 4.4},
    {"name": "은평 한옥마을", "name_en": "Eunpyeong Hanok Village", "category": "미션", "location": "은평구", "region": "서울", "region_group": "마포·서대문·은평", "food_type": "문화거리", "sub_type": "한옥마을", "description": "한옥카페거리와 북한산 초입 풍경", "description_en": "Hanok cafe street near Bukhansan", "travel_time": "50분", "address": "서울 은평구 진관동", "rating": 4.3},

    # 강남구/서초구/송파구 (강남)
    {"name": "코엑스몰", "name_en": "COEX Mall", "category": "미션", "location": "강남구", "region": "서울", "region_group": "강남·서초·송파", "food_type": "복합쇼핑몰", "sub_type": "쇼핑", "description": "지하 복합 쇼핑몰. 별마당 도서관 유명", "description_en": "Underground mall. Famous Starfield Library", "travel_time": "50분", "address": "서울 강남구 영동대로 513", "rating": 4.5},
    {"name": "가로수길", "name_en": "Garosu-gil", "category": "미션", "location": "강남구", "region": "서울", "region_group": "강남·서초·송파", "food_type": "문화거리", "sub_type": "카페거리", "description": "은행나무 가로수와 카페, 편집숍 거리", "description_en": "Ginkgo tree-lined street with cafes & boutiques", "travel_time": "50분", "address": "서울 강남구 신사동", "rating": 4.4},
    {"name": "압구정 로데오거리", "name_en": "Apgujeong Rodeo Street", "category": "미션", "location": "강남구", "region": "서울", "region_group": "강남·서초·송파", "food_type": "복합쇼핑몰", "sub_type": "번화가", "description": "트렌디한 패션 거리. 갤러리아 백화점", "description_en": "Trendy fashion street. Galleria Dept Store", "travel_time": "50분", "address": "서울 강남구 압구정로 일대", "rating": 4.3},
    {"name": "잠실 롯데월드타워", "name_en": "Lotte World Tower", "category": "미션", "location": "송파구", "region": "서울", "region_group": "강남·서초·송파", "food_type": "관광명소", "sub_type": "전망대", "description": "123층 전망대 서울스카이. 한국 최고층 빌딩", "description_en": "Seoul Sky observatory. Tallest building in Korea", "travel_time": "55분", "address": "서울 송파구 올림픽로 300", "rating": 4.6},
    {"name": "롯데월드 어드벤처", "name_en": "Lotte World Adventure", "category": "미션", "location": "송파구", "region": "서울", "region_group": "강남·서초·송파", "food_type": "테마파크", "sub_type": "놀이공원", "description": "실내 테마파크. 매직아일랜드, 호수공원", "description_en": "Indoor theme park with Magic Island", "travel_time": "55분", "address": "서울 송파구 올림픽로 240", "rating": 4.4},
    {"name": "석촌호수", "name_en": "Seokchon Lake", "category": "미션", "location": "송파구", "region": "서울", "region_group": "강남·서초·송파", "food_type": "야외활동", "sub_type": "호수공원", "description": "벚꽃 명소. 잠실 롯데타워 뷰", "description_en": "Cherry blossom spot with Lotte Tower view", "travel_time": "55분", "address": "서울 송파구 잠실로 148", "rating": 4.5},
    {"name": "방배동 카페골목", "name_en": "Bangbae Cafe Alley", "category": "미션", "location": "서초구", "region": "서울", "region_group": "강남·서초·송파", "food_type": "카페", "sub_type": "카페거리", "description": "조용한 동네 카페 골목. 서래마을 근처", "description_en": "Quiet neighborhood cafe alley near Seorae", "travel_time": "50분", "address": "서울 서초구 방배동", "rating": 4.2},
    {"name": "예술의전당", "name_en": "Seoul Arts Center", "category": "미션", "location": "서초구", "region": "서울", "region_group": "강남·서초·송파", "food_type": "문화시설", "sub_type": "전시/디자인", "description": "공연, 전시, 서예 등 종합 예술 문화 공간", "description_en": "Comprehensive arts & culture center", "travel_time": "55분", "address": "서울 서초구 남부순환로 2406", "rating": 4.6},

    # 영등포구/동작구/관악구 (남서부)
    {"name": "여의도 한강공원", "name_en": "Yeouido Hangang Park", "category": "미션", "location": "영등포구", "region": "서울", "region_group": "영등포·동작·관악", "food_type": "야외활동", "sub_type": "공원", "description": "벚꽃 축제, 불꽃놀이, 자전거 라이딩", "description_en": "Cherry blossoms, fireworks, cycling", "travel_time": "50분", "address": "서울 영등포구 여의동로 330", "rating": 4.6},
    {"name": "더 현대 서울", "name_en": "The Hyundai Seoul", "category": "미션", "location": "영등포구", "region": "서울", "region_group": "영등포·동작·관악", "food_type": "복합쇼핑몰", "sub_type": "쇼핑", "description": "초대형 백화점. 실내 정원 사운즈 포레스트", "description_en": "Mega department store with indoor garden", "travel_time": "50분", "address": "서울 영등포구 여의대로 108", "rating": 4.6},
    {"name": "타임스퀘어", "name_en": "Times Square", "category": "미션", "location": "영등포구", "region": "서울", "region_group": "영등포·동작·관악", "food_type": "복합쇼핑몰", "sub_type": "쇼핑", "description": "영등포 대형 쇼핑몰. 아트리움 서점", "description_en": "Large shopping mall with atrium bookstore", "travel_time": "45분", "address": "서울 영등포구 영중로 15", "rating": 4.3},
    {"name": "노량진 수산시장", "name_en": "Noryangjin Fish Market", "category": "미션", "location": "동작구", "region": "서울", "region_group": "영등포·동작·관악", "food_type": "전통시장", "sub_type": "수산시장", "description": "신선한 회 즉석 구매 및 취식 가능", "description_en": "Fresh sashimi market. Buy & eat on site", "travel_time": "45분", "address": "서울 동작구 노들로 674", "rating": 4.3},
    {"name": "샤로수길", "name_en": "Sharosu-gil", "category": "미션", "location": "관악구", "region": "서울", "region_group": "영등포·동작·관악", "food_type": "문화거리", "sub_type": "카페거리", "description": "서울대 앞 카페 거리. 이색 카페 다수", "description_en": "SNU area cafe street with unique cafes", "travel_time": "55분", "address": "서울 관악구 관악로 일대", "rating": 4.1},

    # 노원구/도봉구/강북구 (북부)
    {"name": "북한산 등산", "name_en": "Bukhansan Hiking", "category": "미션", "location": "강북구", "region": "서울", "region_group": "노원·도봉·강북", "food_type": "야외활동", "sub_type": "자연", "description": "서울 도심에서 즐기는 등산. 다양한 코스", "description_en": "Mountain hiking in Seoul. Various trails", "travel_time": "35분", "address": "서울 강북구 삼양로 181길 116", "rating": 4.7},
    {"name": "4.19 기념 도서관 카페", "name_en": "4.19 Memorial Library Cafe", "category": "미션", "location": "강북구", "region": "서울", "region_group": "노원·도봉·강북", "food_type": "카페", "sub_type": "카페", "description": "역사와 함께하는 뷰 좋은 카페", "description_en": "Cafe with great view at historical memorial", "travel_time": "25분", "address": "서울 강북구 4.19로 105", "rating": 4.2},
    {"name": "노원 불암산 나비정원", "name_en": "Nowon Butterfly Garden", "category": "미션", "location": "노원구", "region": "서울", "region_group": "노원·도봉·강북", "food_type": "야외활동", "sub_type": "공원", "description": "나비와 자연 체험. 불암산 산책로 연결", "description_en": "Butterfly garden connected to Bulam trail", "travel_time": "40분", "address": "서울 노원구 한글비석로12길", "rating": 4.2},
    {"name": "도봉산", "name_en": "Dobongsan Mountain", "category": "미션", "location": "도봉구", "region": "서울", "region_group": "노원·도봉·강북", "food_type": "야외활동", "sub_type": "자연", "description": "암벽 등산 명소. 뛰어난 경치", "description_en": "Rock climbing spot with outstanding scenery", "travel_time": "45분", "address": "서울 도봉구 도봉산길 86", "rating": 4.6},

    # 구로구/금천구/양천구/강서구 (서남부)
    {"name": "구로 디지털단지 먹자골목", "name_en": "Guro Digital Complex Food St", "category": "미션", "location": "구로구", "region": "서울", "region_group": "구로·금천·양천·강서", "food_type": "문화거리", "sub_type": "먹거리", "description": "직장인 맛집 밀집 지역. 가성비 좋음", "description_en": "Office worker restaurant hub. Great value", "travel_time": "55분", "address": "서울 구로구 디지털로 일대", "rating": 4.0},
    {"name": "마곡나루 서울식물원", "name_en": "Seoul Botanic Park", "category": "미션", "location": "강서구", "region": "서울", "region_group": "구로·금천·양천·강서", "food_type": "야외활동", "sub_type": "공원", "description": "열대 식물원과 호수 공원. 무료 개방 구역 있음", "description_en": "Tropical garden & lake park. Free areas", "travel_time": "60분", "address": "서울 강서구 마곡동로 161", "rating": 4.5},

    # 성북구/종로구 (고려대 근처)
    {"name": "성북동 카페거리", "name_en": "Seongbuk-dong Cafe Street", "category": "미션", "location": "성북구", "region": "서울", "region_group": "성북·종로", "food_type": "카페", "sub_type": "카페거리", "description": "고즈넉한 성북동의 한옥 카페 거리", "description_en": "Tranquil hanok cafe street in Seongbuk-dong", "travel_time": "15분", "address": "서울 성북구 성북동 일대", "rating": 4.3},
    {"name": "보문동 벚꽃길", "name_en": "Bomun Cherry Blossom Rd", "category": "미션", "location": "성북구", "region": "서울", "region_group": "성북·종로", "food_type": "야외활동", "sub_type": "공원", "description": "봄에 벚꽃이 아름다운 산책로", "description_en": "Beautiful cherry blossom walking path in spring", "travel_time": "10분", "address": "서울 성북구 보문동", "rating": 4.3},
    {"name": "낙산공원 성곽길", "name_en": "Naksan Park Fortress Trail", "category": "미션", "location": "종로구", "region": "서울", "region_group": "성북·종로", "food_type": "야외활동", "sub_type": "벽화마을", "description": "서울 성곽 따라 걷기. 야경 명소", "description_en": "Walk along Seoul Fortress wall. Night view", "travel_time": "15분", "address": "서울 종로구 낙산길 41", "rating": 4.5},
    {"name": "대학로 마로니에 공원", "name_en": "Marronnier Park", "category": "미션", "location": "종로구", "region": "서울", "region_group": "성북·종로", "food_type": "문화시설", "sub_type": "전시/디자인", "description": "공연 문화의 중심. 소극장 밀집", "description_en": "Theater district hub. Many small theaters", "travel_time": "15분", "address": "서울 종로구 대학로 104", "rating": 4.2},

    # 추가 서울 장소들
    {"name": "이화벽화마을", "name_en": "Ihwa Mural Village", "category": "미션", "location": "종로구", "region": "서울", "region_group": "성북·종로", "food_type": "문화거리", "sub_type": "벽화마을", "description": "아기자기한 벽화와 조형물이 있는 마을", "description_en": "Cute murals and sculptures village", "travel_time": "15분", "address": "서울 종로구 이화동", "rating": 4.2},
    {"name": "동묘 벼룩시장", "name_en": "Dongmyo Flea Market", "category": "미션", "location": "종로구", "region": "서울", "region_group": "성동·광진·동대문", "food_type": "전통시장", "sub_type": "먹거리", "description": "빈티지 의류와 골동품 시장. 레트로 감성", "description_en": "Vintage clothing & antique market", "travel_time": "15분", "address": "서울 종로구 종로 일대", "rating": 4.1},
    {"name": "한양도성 순성길", "name_en": "Hanyangdoseong Trail", "category": "미션", "location": "성북구", "region": "서울", "region_group": "성북·종로", "food_type": "야외활동", "sub_type": "자연", "description": "조선시대 한양도성 따라 걷는 역사 트레일", "description_en": "Walk along Joseon-era city wall", "travel_time": "20분", "address": "서울 성북구 성북로 일대", "rating": 4.5},
    {"name": "합정동 카페거리", "name_en": "Hapjeong Cafe Street", "category": "미션", "location": "마포구", "region": "서울", "region_group": "마포·서대문·은평", "food_type": "카페", "sub_type": "카페거리", "description": "힙한 카페와 레스토랑 밀집 지역", "description_en": "Hip cafes and restaurants area", "travel_time": "40분", "address": "서울 마포구 합정동", "rating": 4.3},
    {"name": "망원시장", "name_en": "Mangwon Market", "category": "미션", "location": "마포구", "region": "서울", "region_group": "마포·서대문·은평", "food_type": "전통시장", "sub_type": "먹거리", "description": "로컬 분위기 가득. 간식과 반찬 천국", "description_en": "Local vibe market. Snacks & side dishes paradise", "travel_time": "40분", "address": "서울 마포구 망원동 일대", "rating": 4.4},
    {"name": "반포 한강공원 (달빛 무지개 분수)", "name_en": "Banpo Bridge Rainbow Fountain", "category": "미션", "location": "서초구", "region": "서울", "region_group": "강남·서초·송파", "food_type": "야외활동", "sub_type": "공원", "description": "세계 최장 교량 분수. 야간 조명쇼", "description_en": "World's longest bridge fountain. Night light show", "travel_time": "45분", "address": "서울 서초구 신반포로 11길 40", "rating": 4.6},
    {"name": "봉은사", "name_en": "Bongeunsa Temple", "category": "미션", "location": "강남구", "region": "서울", "region_group": "강남·서초·송파", "food_type": "문화유적", "sub_type": "전통/예술", "description": "강남 도심 속 천년 고찰. 템플스테이 가능", "description_en": "1000-year-old temple in Gangnam. Temple stay", "travel_time": "50분", "address": "서울 강남구 봉은사로 531", "rating": 4.5},
    {"name": "올림픽공원", "name_en": "Olympic Park", "category": "미션", "location": "송파구", "region": "서울", "region_group": "강남·서초·송파", "food_type": "야외활동", "sub_type": "공원", "description": "88올림픽 기념 공원. 넓은 잔디와 조형물", "description_en": "1988 Olympic memorial park", "travel_time": "55분", "address": "서울 송파구 올림픽로 424", "rating": 4.6},
]

# ===== 경기도 장소 (시/군별 5개씩) =====
GYEONGGI_PLACES = [
    # 수원시
    {"name": "수원 화성", "name_en": "Suwon Hwaseong Fortress", "category": "미션", "location": "수원시", "region": "경기", "food_type": "문화유적", "sub_type": "궁궐", "description": "유네스코 세계문화유산. 성곽 따라 산책", "description_en": "UNESCO World Heritage. Walk along fortress", "travel_time": "1시간 20분", "address": "경기 수원시 팔달구 정조로 910", "rating": 4.7},
    {"name": "수원 통닭거리", "name_en": "Suwon Chicken Street", "category": "미션", "location": "수원시", "region": "경기", "food_type": "문화거리", "sub_type": "먹거리", "description": "원조 수원 왕갈비통닭 거리", "description_en": "Original Suwon fried chicken street", "travel_time": "1시간 20분", "address": "경기 수원시 팔달구 팔달문시장", "rating": 4.4},
    {"name": "광교호수공원", "name_en": "Gwanggyo Lake Park", "category": "미션", "location": "수원시", "region": "경기", "food_type": "야외활동", "sub_type": "호수공원", "description": "대규모 호수 공원. 산책과 자전거", "description_en": "Large lake park for walking & cycling", "travel_time": "1시간 30분", "address": "경기 수원시 영통구 광교호수공원로 57", "rating": 4.5},
    {"name": "행궁동 벽화마을", "name_en": "Haenggung-dong Mural Village", "category": "미션", "location": "수원시", "region": "경기", "food_type": "문화거리", "sub_type": "벽화마을", "description": "예술 벽화와 로컬 카페가 공존하는 마을", "description_en": "Art murals & local cafes coexist", "travel_time": "1시간 20분", "address": "경기 수원시 팔달구 행궁동", "rating": 4.3},
    {"name": "수원 월화원", "name_en": "Wolhwawon Garden", "category": "미션", "location": "수원시", "region": "경기", "food_type": "문화유적", "sub_type": "공원", "description": "중국풍 전통정원. 포토존 인기", "description_en": "Chinese-style traditional garden", "travel_time": "1시간 25분", "address": "경기 수원시 팔달구 동수원로 399", "rating": 4.2},
    # 고양시
    {"name": "일산 호수공원", "name_en": "Ilsan Lake Park", "category": "미션", "location": "고양시", "region": "경기", "food_type": "야외활동", "sub_type": "호수공원", "description": "아시아 최대 인공 호수 공원", "description_en": "Asia's largest artificial lake park", "travel_time": "1시간", "address": "경기 고양시 일산동구 호수로 595", "rating": 4.5},
    {"name": "스타필드 고양", "name_en": "Starfield Goyang", "category": "미션", "location": "고양시", "region": "경기", "food_type": "복합쇼핑몰", "sub_type": "쇼핑", "description": "초대형 복합 쇼핑몰", "description_en": "Mega shopping complex", "travel_time": "1시간 10분", "address": "경기 고양시 덕양구 고양대로 1955", "rating": 4.4},
    {"name": "킨텍스", "name_en": "KINTEX", "category": "미션", "location": "고양시", "region": "경기", "food_type": "문화시설", "sub_type": "전시/디자인", "description": "한국 최대 전시장. 각종 전시회, 박람회", "description_en": "Korea's largest exhibition center", "travel_time": "1시간 10분", "address": "경기 고양시 일산서구 킨텍스로 217-60", "rating": 4.3},
    {"name": "행주산성", "name_en": "Haengju Sanseong Fortress", "category": "미션", "location": "고양시", "region": "경기", "food_type": "문화유적", "sub_type": "궁궐", "description": "임진왜란 역사 유적. 한강 뷰 산책로", "description_en": "Imjin War historical site. Han River view", "travel_time": "55분", "address": "경기 고양시 덕양구 행주로 15번길 89", "rating": 4.4},
    {"name": "원마운트", "name_en": "One Mount", "category": "미션", "location": "고양시", "region": "경기", "food_type": "테마파크", "sub_type": "놀이공원", "description": "워터파크 + 스노우파크 테마파크", "description_en": "Water park + Snow park theme park", "travel_time": "1시간 10분", "address": "경기 고양시 일산서구 한류월드로 300", "rating": 4.1},
    # 성남시
    {"name": "판교 카카오프렌즈 매장", "name_en": "Pangyo Kakao Friends Store", "category": "미션", "location": "성남시", "region": "경기", "food_type": "복합쇼핑몰", "sub_type": "쇼핑", "description": "카카오프렌즈 대형 매장. 한정판 굿즈", "description_en": "Kakao Friends flagship store", "travel_time": "1시간", "address": "경기 성남시 분당구 판교역로 166", "rating": 4.3},
    {"name": "판교 현대백화점", "name_en": "Hyundai Dept Pangyo", "category": "미션", "location": "성남시", "region": "경기", "food_type": "복합쇼핑몰", "sub_type": "쇼핑", "description": "판교 IT밸리 옆 대형 백화점", "description_en": "Large dept store near Pangyo IT Valley", "travel_time": "1시간", "address": "경기 성남시 분당구 판교역로 146번길 20", "rating": 4.4},
    {"name": "탄천 자전거길", "name_en": "Tancheon Bicycle Path", "category": "미션", "location": "성남시", "region": "경기", "food_type": "야외활동", "sub_type": "자전거", "description": "한강까지 이어지는 자전거 도로", "description_en": "Bicycle path connecting to Han River", "travel_time": "50분", "address": "경기 성남시 분당구 탄천 일대", "rating": 4.3},
    {"name": "분당 중앙공원", "name_en": "Bundang Central Park", "category": "미션", "location": "성남시", "region": "경기", "food_type": "야외활동", "sub_type": "공원", "description": "분당의 대표 공원. 호수와 분수", "description_en": "Bundang's main park with lake & fountain", "travel_time": "55분", "address": "경기 성남시 분당구 공원로 69", "rating": 4.3},
    {"name": "남한산성", "name_en": "Namhansanseong", "category": "미션", "location": "성남시", "region": "경기", "food_type": "문화유적", "sub_type": "궁궐", "description": "유네스코 세계유산. 성곽 트레킹", "description_en": "UNESCO Heritage. Fortress trekking", "travel_time": "1시간", "address": "경기 성남시 수정구 남한산성면", "rating": 4.6},
    # 용인시
    {"name": "에버랜드", "name_en": "Everland", "category": "미션", "location": "용인시", "region": "경기", "food_type": "테마파크", "sub_type": "놀이공원", "description": "한국 최대 테마파크. T익스프레스", "description_en": "Korea's largest theme park. T-Express roller coaster", "travel_time": "1시간 30분", "address": "경기 용인시 처인구 포곡읍 에버랜드로 199", "rating": 4.6},
    {"name": "한국민속촌", "name_en": "Korean Folk Village", "category": "미션", "location": "용인시", "region": "경기", "food_type": "문화유적", "sub_type": "전통/예술", "description": "전통 가옥과 문화 체험. 전통 음식", "description_en": "Traditional houses & culture experience", "travel_time": "1시간 30분", "address": "경기 용인시 기흥구 민속촌로 90", "rating": 4.5},
    {"name": "캐리비안베이", "name_en": "Caribbean Bay", "category": "미션", "location": "용인시", "region": "경기", "food_type": "테마파크", "sub_type": "놀이공원", "description": "대규모 워터파크. 파도풀과 슬라이드", "description_en": "Large water park with wave pool", "travel_time": "1시간 30분", "address": "경기 용인시 처인구 포곡읍 에버랜드로 199", "rating": 4.4},
    {"name": "경기도 어린이 박물관", "name_en": "Gyeonggi Children's Museum", "category": "미션", "location": "용인시", "region": "경기", "food_type": "문화시설", "sub_type": "전시/디자인", "description": "체험형 박물관. 가족 나들이 추천", "description_en": "Interactive museum. Recommended for families", "travel_time": "1시간 20분", "address": "경기 용인시 기흥구 상갈로 6", "rating": 4.3},
    {"name": "용인 자연휴양림", "name_en": "Yongin Natural Recreation Forest", "category": "미션", "location": "용인시", "region": "경기", "food_type": "야외활동", "sub_type": "자연", "description": "산림욕과 트레킹을 즐길 수 있는 휴양림", "description_en": "Forest bathing & trekking recreation area", "travel_time": "1시간 30분", "address": "경기 용인시 처인구 모현읍", "rating": 4.3},
    # 파주시
    {"name": "파주 프리미엄 아울렛", "name_en": "Paju Premium Outlets", "category": "미션", "location": "파주시", "region": "경기", "food_type": "복합쇼핑몰", "sub_type": "쇼핑", "description": "대규모 아울렛 쇼핑몰. 다양한 브랜드", "description_en": "Large outlet mall with diverse brands", "travel_time": "1시간 20분", "address": "경기 파주시 탄현면 필승로 200", "rating": 4.4},
    {"name": "헤이리 예술마을", "name_en": "Heyri Art Village", "category": "미션", "location": "파주시", "region": "경기", "food_type": "문화시설", "sub_type": "전시/디자인", "description": "갤러리, 박물관, 카페 복합 예술 마을", "description_en": "Art village with galleries, museums, cafes", "travel_time": "1시간 20분", "address": "경기 파주시 탄현면 헤이리마을길 93", "rating": 4.3},
    {"name": "임진각 평화누리", "name_en": "Imjingak Peace Park", "category": "미션", "location": "파주시", "region": "경기", "food_type": "문화유적", "sub_type": "전시/디자인", "description": "분단 역사 체험. DMZ 투어 출발점", "description_en": "DMZ tour starting point. Division history", "travel_time": "1시간 30분", "address": "경기 파주시 문산읍 임진각로 148-53", "rating": 4.4},
    {"name": "파주 북소리 마을", "name_en": "Paju Book City", "category": "미션", "location": "파주시", "region": "경기", "food_type": "문화시설", "sub_type": "전시/디자인", "description": "출판 도시 파주. 서점과 디자인 건축 투어", "description_en": "Publishing city with bookstores & architecture", "travel_time": "1시간 15분", "address": "경기 파주시 회동길 145", "rating": 4.2},
    {"name": "감악산 출렁다리", "name_en": "Gamaksan Suspension Bridge", "category": "미션", "location": "파주시", "region": "경기", "food_type": "야외활동", "sub_type": "자연", "description": "150m 출렁다리에서 보는 절경", "description_en": "150m suspension bridge with scenic views", "travel_time": "1시간 30분", "address": "경기 파주시 적성면 감악산", "rating": 4.4},
]

# ===== 그 외 지역 (~20개) =====
OTHER_PLACES = [
    {"name": "남이섬", "name_en": "Nami Island", "category": "미션", "location": "춘천시", "region": "그 외", "region_detail": "강원도", "food_type": "관광명소", "sub_type": "자연", "description": "겨울연가 촬영지. 메타세쿼이아 길", "description_en": "Winter Sonata filming location. Metasequoia path", "travel_time": "1시간 40분", "address": "강원 춘천시 남산면 남이섬길 1", "rating": 4.6},
    {"name": "춘천 닭갈비골목", "name_en": "Chuncheon Dakgalbi Street", "category": "미션", "location": "춘천시", "region": "그 외", "region_detail": "강원도", "food_type": "문화거리", "sub_type": "먹거리", "description": "원조 춘천 닭갈비 먹자골목", "description_en": "Original Chuncheon dakgalbi restaurant street", "travel_time": "1시간 30분", "address": "강원 춘천시 금강로 62번길", "rating": 4.5},
    {"name": "강릉 경포대", "name_en": "Gangneung Gyeongpodae", "category": "미션", "location": "강릉시", "region": "그 외", "region_detail": "강원도", "food_type": "관광명소", "sub_type": "자연", "description": "동해 바다 일출 명소. 경포호수 산책", "description_en": "East Sea sunrise spot. Gyeongpo Lake walk", "travel_time": "2시간 30분", "address": "강원 강릉시 경포로 365", "rating": 4.7},
    {"name": "강릉 안목해변 카페거리", "name_en": "Anmok Beach Cafe Street", "category": "미션", "location": "강릉시", "region": "그 외", "region_detail": "강원도", "food_type": "카페", "sub_type": "카페거리", "description": "바다를 바라보며 커피 한잔. 강릉 커피 성지", "description_en": "Coffee by the sea. Gangneung coffee mecca", "travel_time": "2시간 30분", "address": "강원 강릉시 창해로14번길 20-1", "rating": 4.6},
    {"name": "속초 중앙시장", "name_en": "Sokcho Jungang Market", "category": "미션", "location": "속초시", "region": "그 외", "region_detail": "강원도", "food_type": "전통시장", "sub_type": "먹거리", "description": "닭강정, 오징어순대 등 먹거리 풍부", "description_en": "Rich street food: fried chicken, squid sundae", "travel_time": "3시간", "address": "강원 속초시 중앙로 147번길", "rating": 4.5},
    {"name": "설악산", "name_en": "Seoraksan Mountain", "category": "미션", "location": "속초시", "region": "그 외", "region_detail": "강원도", "food_type": "야외활동", "sub_type": "자연", "description": "한국 최고의 단풍 명산. 케이블카 운행", "description_en": "Korea's best autumn foliage mountain", "travel_time": "3시간", "address": "강원 속초시 설악산로 1091", "rating": 4.8},
    {"name": "인천 차이나타운", "name_en": "Incheon Chinatown", "category": "미션", "location": "인천", "region": "그 외", "region_detail": "인천", "food_type": "문화거리", "sub_type": "외국인거리", "description": "한국 유일의 차이나타운. 짜장면 원조", "description_en": "Korea's only Chinatown. Original jajangmyeon", "travel_time": "1시간 30분", "address": "인천 중구 차이나타운로 59번길", "rating": 4.3},
    {"name": "인천 월미도", "name_en": "Wolmido Island", "category": "미션", "location": "인천", "region": "그 외", "region_detail": "인천", "food_type": "관광명소", "sub_type": "놀이공원", "description": "바닷가 놀이공원과 해산물 거리", "description_en": "Seaside amusement park & seafood street", "travel_time": "1시간 40분", "address": "인천 중구 월미문화로 36", "rating": 4.2},
    {"name": "전주 한옥마을", "name_en": "Jeonju Hanok Village", "category": "미션", "location": "전주시", "region": "그 외", "region_detail": "전라북도", "food_type": "문화거리", "sub_type": "한옥마을", "description": "700여 채의 한옥 마을. 전주비빔밥의 본고장", "description_en": "700+ hanok village. Birthplace of bibimbap", "travel_time": "2시간 30분", "address": "전북 전주시 완산구 기린대로 99", "rating": 4.7},
    {"name": "경주 불국사", "name_en": "Bulguksa Temple, Gyeongju", "category": "미션", "location": "경주시", "region": "그 외", "region_detail": "경상북도", "food_type": "문화유적", "sub_type": "궁궐", "description": "유네스코 세계유산. 신라의 불교 예술", "description_en": "UNESCO Heritage. Silla Buddhist art", "travel_time": "3시간 30분", "address": "경북 경주시 불국로 385", "rating": 4.8},
    {"name": "부산 해운대", "name_en": "Haeundae Beach, Busan", "category": "미션", "location": "부산", "region": "그 외", "region_detail": "부산", "food_type": "관광명소", "sub_type": "자연", "description": "한국 최고의 해변. 해수욕과 야경", "description_en": "Korea's best beach. Swimming & night view", "travel_time": "4시간 (KTX 2시간 30분)", "address": "부산 해운대구 해운대해변로 264", "rating": 4.7},
    {"name": "부산 감천문화마을", "name_en": "Gamcheon Culture Village, Busan", "category": "미션", "location": "부산", "region": "그 외", "region_detail": "부산", "food_type": "문화거리", "sub_type": "벽화마을", "description": "한국의 산토리니. 알록달록한 집들", "description_en": "Korea's Santorini. Colorful houses", "travel_time": "4시간 (KTX 2시간 30분)", "address": "부산 사하구 감내2로 203", "rating": 4.6},
    {"name": "부산 자갈치시장", "name_en": "Jagalchi Fish Market, Busan", "category": "미션", "location": "부산", "region": "그 외", "region_detail": "부산", "food_type": "전통시장", "sub_type": "수산시장", "description": "한국 최대 수산시장. 활어회 추천", "description_en": "Korea's largest fish market. Fresh sashimi", "travel_time": "4시간 (KTX 2시간 30분)", "address": "부산 중구 자갈치해안로 52", "rating": 4.5},
    {"name": "여수 밤바다", "name_en": "Yeosu Night Sea", "category": "미션", "location": "여수시", "region": "그 외", "region_detail": "전라남도", "food_type": "관광명소", "sub_type": "자연", "description": "해상 케이블카와 아름다운 야경", "description_en": "Ocean cable car & beautiful night view", "travel_time": "4시간 (KTX 2시간 40분)", "address": "전남 여수시 돌산읍 돌산로 3600-1", "rating": 4.7},
    {"name": "대전 성심당", "name_en": "Sungsimdang Bakery, Daejeon", "category": "미션", "location": "대전", "region": "그 외", "region_detail": "대전", "food_type": "카페", "sub_type": "제과,베이커리", "description": "한국 3대 빵집. 튀김소보로, 부추빵 유명", "description_en": "Top 3 bakery in Korea. Famous soboro & chive bread", "travel_time": "2시간 (KTX 1시간)", "address": "대전 중구 대종로 480번길 15", "rating": 4.8},
    {"name": "제주 성산일출봉", "name_en": "Seongsan Ilchulbong, Jeju", "category": "미션", "location": "제주", "region": "그 외", "region_detail": "제주도", "food_type": "관광명소", "sub_type": "자연", "description": "유네스코 세계자연유산. 일출 명소", "description_en": "UNESCO Natural Heritage. Sunrise peak", "travel_time": "비행기 1시간 + 차 1시간", "address": "제주 서귀포시 성산읍 성산리 1", "rating": 4.8},
    {"name": "제주 카페거리 (애월)", "name_en": "Aewol Cafe Street, Jeju", "category": "미션", "location": "제주", "region": "그 외", "region_detail": "제주도", "food_type": "카페", "sub_type": "카페/자연", "description": "바다를 바라보는 감성 카페 거리", "description_en": "Emotional cafe street overlooking the sea", "travel_time": "비행기 1시간 + 차 40분", "address": "제주 제주시 애월읍 애월해안로", "rating": 4.6},
    {"name": "담양 메타세쿼이아길", "name_en": "Damyang Metasequoia Road", "category": "미션", "location": "담양군", "region": "그 외", "region_detail": "전라남도", "food_type": "야외활동", "sub_type": "자연", "description": "한국의 가장 아름다운 가로수길", "description_en": "Korea's most beautiful tree-lined road", "travel_time": "3시간 30분", "address": "전남 담양군 담양읍 학동리 633", "rating": 4.7},
    {"name": "안동 하회마을", "name_en": "Hahoe Village, Andong", "category": "미션", "location": "안동시", "region": "그 외", "region_detail": "경상북도", "food_type": "문화유적", "sub_type": "한옥마을", "description": "유네스코 세계유산. 전통 탈춤 공연", "description_en": "UNESCO Heritage. Traditional mask dance", "travel_time": "3시간 30분", "address": "경북 안동시 풍천면 하회종가길 40", "rating": 4.6},
    {"name": "양양 서핑비치", "name_en": "Yangyang Surfing Beach", "category": "미션", "location": "양양군", "region": "그 외", "region_detail": "강원도", "food_type": "야외활동", "sub_type": "자연", "description": "한국 서핑 메카. 초보자 강습 가능", "description_en": "Korea's surfing mecca. Beginner lessons available", "travel_time": "2시간 30분", "address": "강원 양양군 현남면 인구해변길", "rating": 4.5},
]

def main():
    # 기존 데이터 로드
    with open(DATA_FILE, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    existing_places = data.get('places', [])
    # ID can be int or string like "mission_001", "cafe_001"
    def extract_num(pid):
        if isinstance(pid, int): return pid
        s = str(pid)
        nums = ''.join(c for c in s if c.isdigit())
        return int(nums) if nums else 0
    max_num = max((extract_num(p.get('id', 0)) for p in existing_places), default=0)
    
    # 기존 장소에 region 필드 추가 (없는 경우)
    for p in existing_places:
        if 'region' not in p:
            loc = p.get('location', '')
            if '안암' in loc or '성북' in loc:
                p['region'] = '안암/성북'
            elif any(x in loc for x in ['강남', '서초', '송파', '마포', '종로', '중구', '용산', '성동', '영등포', '동작', '은평', '광진', '동대문', '구로', '금천', '양천', '강서', '노원', '도봉', '강북', '관악']):
                p['region'] = '서울'
            elif '용인' in loc:
                p['region'] = '경기'
            else:
                p['region'] = '서울'
        if 'travel_time' not in p:
            loc = p.get('location', '')
            if '안암' in loc or '성북' in loc:
                p['travel_time'] = '도보 5-15분'
            elif any(x in loc for x in ['종로', '동대문']):
                p['travel_time'] = '15-25분'
            elif any(x in loc for x in ['성동', '광진', '마포']):
                p['travel_time'] = '25-35분'
            elif any(x in loc for x in ['강남', '서초', '송파', '영등포', '용산']):
                p['travel_time'] = '40-55분'
            else:
                p['travel_time'] = '30-50분'
        # 카페/술집 하위 분류 추가
        if 'sub_category' not in p:
            cat = p.get('category', '')
            st = p.get('sub_type', '') if isinstance(p.get('sub_type', ''), str) else ''
            if cat == '카페' or (isinstance(cat, list) and '카페' in cat):
                if any(x in st for x in ['동물', '고양이', '강아지', '라쿤']):
                    p['sub_category'] = '동물카페'
                elif any(x in st for x in ['만화', '코믹', '보드게임']):
                    p['sub_category'] = '만화카페'
                elif any(x in st for x in ['스타벅스', '이디야', '투썸', '빽다방', '메가커피', '할리스', '커피빈', '폴바셋', '공차']):
                    p['sub_category'] = '프랜차이즈'
                elif any(x in st for x in ['테마', '디저트']):
                    p['sub_category'] = '테마카페'
                else:
                    p['sub_category'] = '개인카페'
            elif cat == '술집' or (isinstance(cat, list) and '술집' in cat):
                if any(x in st for x in ['칵테일바', '와인바', '위스키']):
                    p['sub_category'] = '바'
                elif any(x in st for x in ['유흥주점', '대형']):
                    p['sub_category'] = '대형술집'
                elif any(x in st for x in ['일본식주점', '이자카야', '일식']):
                    p['sub_category'] = '이자카야'
                elif any(x in st for x in ['실내포장마차', '포차']):
                    p['sub_category'] = '포장마차'
                elif any(x in st for x in ['호프', '맥주']):
                    p['sub_category'] = '호프/맥주'
                else:
                    p['sub_category'] = '호프/맥주'
    
    # 새 장소 추가
    new_id = max_num + 1
    all_new_places = SEOUL_PLACES + GYEONGGI_PLACES + OTHER_PLACES
    
    for p in all_new_places:
        p['id'] = new_id
        new_id += 1
        # 기본 필드
        if 'photos' not in p: p['photos'] = []
        if 'tags' not in p: p['tags'] = [p.get('food_type', ''), p.get('sub_type', '')]
        if 'tags_en' not in p: p['tags_en'] = [p.get('food_type', ''), p.get('sub_type', '')]
        if 'budget' not in p: p['budget'] = '보통'
        if 'budget_display' not in p: p['budget_display'] = '₩₩'
        if 'budget_display_en' not in p: p['budget_display_en'] = '$$'
        if 'capacity' not in p: p['capacity'] = 10
        if 'name_roman' not in p: p['name_roman'] = p.get('name_en', '')
        if 'sub_category' not in p: p['sub_category'] = ''
        if 'region_group' not in p: p['region_group'] = ''
        if 'kakao_place_url' not in p: p['kakao_place_url'] = ''
        if 'kakao_query' not in p: p['kakao_query'] = p['name']
        if 'lat' not in p: p['lat'] = 0
        if 'lng' not in p: p['lng'] = 0
        if 'food_type_en' not in p: p['food_type_en'] = p.get('food_type', '')
        if 'sub_type_en' not in p: p['sub_type_en'] = p.get('sub_type', '')
        if 'menu_recommendations' not in p: p['menu_recommendations'] = ''
        if 'price_range' not in p: p['price_range'] = ''
    
    # 기존 + 신규 합침
    data['places'] = existing_places + all_new_places
    
    # 필터에 region 추가
    if 'filters' not in data:
        data['filters'] = {}
    data['filters']['regions'] = [
        {"label": "전체", "label_en": "All"},
        {"label": "안암/성북", "label_en": "Anam/Seongbuk"},
        {"label": "서울", "label_en": "Seoul"},
        {"label": "경기", "label_en": "Gyeonggi"},
        {"label": "그 외", "label_en": "Other"}
    ]
    data['filters']['sub_categories'] = {
        "카페": [
            {"label": "전체", "label_en": "All"},
            {"label": "개인카페", "label_en": "Independent"},
            {"label": "프랜차이즈", "label_en": "Franchise"},
            {"label": "동물카페", "label_en": "Animal Cafe"},
            {"label": "만화카페", "label_en": "Comic Cafe"},
            {"label": "테마카페", "label_en": "Theme Cafe"}
        ],
        "술집": [
            {"label": "전체", "label_en": "All"},
            {"label": "호프/맥주", "label_en": "Beer/Pub"},
            {"label": "바", "label_en": "Bar/Cocktail"},
            {"label": "이자카야", "label_en": "Izakaya"},
            {"label": "포장마차", "label_en": "Pojangmacha"},
            {"label": "대형술집", "label_en": "Large Venue"}
        ]
    }
    
    # 백업 & 저장
    import shutil
    shutil.copy2(DATA_FILE, DATA_FILE + '.bak')
    
    with open(DATA_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    
    print(f"기존 장소: {len(existing_places)}")
    print(f"서울 추가: {len(SEOUL_PLACES)}")
    print(f"경기 추가: {len(GYEONGGI_PLACES)}")
    print(f"그 외 추가: {len(OTHER_PLACES)}")
    print(f"총 장소: {len(data['places'])}")
    print("완료!")


if __name__ == "__main__":
    main()
