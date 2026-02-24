import requests
import json
import time

lat, lng = 37.5895, 127.0323

keywords = [
    '안암 맛집', '고려대 맛집', '안암 술집', '안암 카페', '고려대 카페',
    '안암 한식', '안암 고기', '안암 치킨', '안암 양꼬치', '고려대 식당',
    '안암 일식', '안암 분식', '안암 피자', '안암 삼겹살', '안암 닭갈비',
    '안암 라멘', '안암 곱창', '안암 이자카야', '안암 파스타', '안암 국밥',
    '안암역 맛집', '안암역 술집', '안암역 카페', '안암 회', '안암 초밥',
    '안암 떡볶이', '안암 BBQ', '안암 보쌈', '안암 족발', '안암 냉면'
]

all_places = {}

session = requests.Session()
session.headers.update({
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Referer': 'https://map.kakao.com/',
    'Accept': 'application/json, text/javascript, */*; q=0.01',
})


def parse_jsonp(text):
    """Parse JSONP response from Kakao Map."""
    if text.startswith('/**/jQuery('):
        text = text[len('/**/jQuery('):]
    elif text.startswith('jQuery('):
        text = text[len('jQuery('):]
    # Find the outermost JSON object
    depth = 0
    end_pos = 0
    for i, c in enumerate(text):
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                end_pos = i + 1
                break
    return json.loads(text[:end_pos])


for keyword in keywords:
    for page in range(1, 4):
        url = 'https://search.map.kakao.com/mapsearch/map.daum'
        params = {
            'callback': 'jQuery',
            'q': keyword,
            'msFlag': 'A',
            'page': page,
            'sort': 0,
        }
        try:
            resp = session.get(url, params=params)
            data = parse_jsonp(resp.text)

            places_list = data.get('place', [])
            if not places_list:
                break

            for d in places_list:
                pid = str(d.get('confirmid', ''))
                if not pid:
                    continue
                if pid not in all_places:
                    # Build category from depth fields
                    cats = []
                    for depth in range(1, 6):
                        c = d.get(f'cate_name_depth{depth}', '')
                        if c:
                            cats.append(c)
                    category = ' > '.join(cats) if cats else ''

                    all_places[pid] = {
                        'id': pid,
                        'name': d.get('name', ''),
                        'category': category,
                        'address': d.get('new_address', '') or d.get('address', ''),
                        'old_address': d.get('address', ''),
                        'phone': d.get('tel', ''),
                        'url': f"https://place.map.kakao.com/{pid}",
                        'lat': d.get('lat', ''),
                        'lng': d.get('lon', ''),
                        'rating': d.get('rating_average', ''),
                        'review_count': d.get('reviewCount', ''),
                    }

            total_count = data.get('place_totalcount', 0)
            if page * 15 >= int(total_count):
                break
        except Exception as e:
            print(f'Error: {keyword} page {page}: {e}')
        time.sleep(0.2)
    print(f'  Searched: "{keyword}" -> total so far: {len(all_places)}')

# Filter to food/cafe/bar categories
food_keywords = ['음식점', '카페', '술집', '주점', '호프', '바', '식당',
                 '레스토랑', '치킨', '피자', '분식', '한식', '일식', '중식',
                 '양식', '패스트푸드', '뷔페', '간식', '디저트', '커피',
                 '베이커리', '맥주', '와인', '이자카야', '포장마차']

food_places = {}
other_places = {}
for k, v in all_places.items():
    cat = v.get('category', '')
    if any(w in cat for w in food_keywords):
        food_places[k] = v
    else:
        other_places[k] = v

print(f'\nTotal unique places: {len(all_places)}')
print(f'Food/cafe/bar places: {len(food_places)}')
print(f'Other places: {len(other_places)}')

# Show some "other" categories to see what we're filtering out
other_cats = set()
for v in other_places.values():
    other_cats.add(v['category'])
if other_cats:
    print(f'\nFiltered-out categories:')
    for c in sorted(other_cats)[:15]:
        print(f'  - {c}')

# Save to file
with open('data/kakao_raw_places.json', 'w', encoding='utf-8') as f:
    json.dump(list(food_places.values()), f, ensure_ascii=False, indent=2)

print(f'\nSaved {len(food_places)} places to data/kakao_raw_places.json')

# Print first 30
print('\n--- Sample places (first 30) ---')
for i, p in enumerate(list(food_places.values())[:30]):
    print(f'{i+1}. {p["name"]} | {p["category"]} | {p["address"]} | {p["phone"]}')
