#!/usr/bin/env python3
"""
버디매칭 최종본.csv를 정확히 파싱하여 buddy_matching.json을 재생성하는 스크립트.

CSV 구조 규칙:
- 12번째 컬럼(인덱스 12)에 조원 이름이 나옴 (예: "1조 정윤지")
- 해당 조원 이름이 나온 행부터 다음 조원 이름이 나올 때까지 모든 학생이 그 조원에게 매칭
- "남자배정" 행이 나오면 남자 섹션 시작 (조원 이름 초기화)
- 기존 JSON의 contact_status, notes 보존
"""

import csv
import json
import os
from collections import defaultdict, OrderedDict

# 파일 경로
# 원본 백업 CSV 사용 (이전에 수정하기 전 원본)
ORIGINAL_CSV = '/home/gksdm/kubaweb_fastapi/data/버디매칭 최종본_원본백업_20260215_142358.csv'
BUDDY_JSON = '/home/gksdm/kubaweb_fastapi/data/buddy_matching.json'
OUTPUT_JSON = '/home/gksdm/kubaweb_fastapi/data/buddy_matching_new.json'

# ── 1. 기존 JSON에서 contact_status, notes 보존 ──
old_status = {}  # key: (member_name, buddy_name) -> {contact_status, notes}
if os.path.exists(BUDDY_JSON):
    with open(BUDDY_JSON, 'r', encoding='utf-8') as f:
        old_data = json.load(f)
    for member_name, buddies in old_data.items():
        for buddy in buddies:
            buddy_name = buddy.get('name', '')
            key = (member_name, buddy_name)
            old_status[key] = {
                'contact_status': buddy.get('contact_status', '미연락'),
                'notes': buddy.get('notes', ''),
            }
    print(f"기존 JSON에서 {len(old_status)}개 상태 정보 로드")

# ── 2. CSV 파싱 ──
with open(ORIGINAL_CSV, 'r', encoding='utf-8-sig') as f:
    reader = csv.reader(f)
    rows = list(reader)

header = rows[0]
print(f"헤더: {header[:13]}")
print(f"총 {len(rows)} 행")

# ── 3. 매칭 데이터 구성 ──
# 결과: {조원이름: [버디 정보, ...]}
matching = OrderedDict()
current_member = None  # 현재 매칭 조원 이름 (예: "정윤지")
current_group = None   # 현재 조 (예: "1조")
is_male_section = False

# 각 조원의 정보: 조원이름 -> 조 번호
member_groups = {}

for i, row in enumerate(rows[1:], start=2):
    # 빈 행 또는 너무 짧은 행 스킵
    if len(row) < 12:
        continue
    
    # "남자배정" 확인
    raw_first = row[0].strip()
    if '남자' in raw_first:
        is_male_section = True
        current_member = None
        current_group = None
        continue
    
    # 학번이 없으면 스킵 (빈 행 등)
    if not row[2].strip():
        continue
    
    # 12번째 컬럼에서 조원 이름 확인
    buddy_col = row[12].strip() if len(row) > 12 else ''
    
    if buddy_col:
        # 조 번호와 조원 이름 분리
        # 형식: "1조 정윤지" 또는 "Lena Yang" 등
        parts = buddy_col.split(' ', 1)
        if len(parts) == 2 and parts[0].endswith('조'):
            current_group = parts[0]  # "1조"
            current_member = parts[1].strip()  # "정윤지"
        else:
            # "Lena Yang"같은 경우 - 이전 그룹 유지
            current_member = buddy_col
            if current_group is None:
                current_group = "1조"  # 기본값
        
        member_groups[current_member] = current_group
    
    if current_member is None:
        continue
    
    # 학생 정보 추출
    student_name = row[3].strip() if len(row) > 3 else ''
    student_id = row[2].strip() if len(row) > 2 else ''
    program = row[4].strip() if len(row) > 4 else ''
    region = row[5].strip() if len(row) > 5 else ''
    country = row[6].strip() if len(row) > 6 else ''
    university = row[7].strip() if len(row) > 7 else ''
    email1 = row[8].strip() if len(row) > 8 else ''
    email2 = row[9].strip() if len(row) > 9 else ''
    nationality = row[10].strip() if len(row) > 10 else ''
    gender = row[11].strip() if len(row) > 11 else ''
    
    # 기존 상태 보존
    existing = old_status.get((current_member, student_name), {})
    contact_status = existing.get('contact_status', '미연락')
    notes = existing.get('notes', '')
    
    buddy_info = {
        'name': student_name,
        'student_id': student_id,
        'program': program,
        'region': region,
        'country': country,
        'university': university,
        'email1': email1,
        'email2': email2,
        'nationality': nationality,
        'gender': gender,
        'contact_status': contact_status,
        'notes': notes,
        'matched_group': current_group,
        'matched_member': current_member,
    }
    
    if current_member not in matching:
        matching[current_member] = []
    matching[current_member].append(buddy_info)

# ── 4. 결과 출력 ──
print(f"\n=== 매칭 결과 ===")
print(f"총 조원 수: {len(matching)}")

total_buddies = 0
group_totals = defaultdict(lambda: {'members': 0, 'buddies': 0})

for member, buddies in matching.items():
    grp = member_groups.get(member, '?')
    count = len(buddies)
    total_buddies += count
    group_totals[grp]['members'] += 1
    group_totals[grp]['buddies'] += count

print(f"총 버디 수: {total_buddies}")

print(f"\n=== 조별 통계 ===")
for grp in sorted(group_totals.keys()):
    info = group_totals[grp]
    avg = info['buddies'] / info['members'] if info['members'] > 0 else 0
    print(f"{grp}: {info['members']}조원, {info['buddies']}버디 (평균 {avg:.1f}명/조원)")

print(f"\n=== 조원별 버디 수 ===")
for member, buddies in matching.items():
    grp = member_groups.get(member, '?')
    print(f"{grp} {member}: {len(buddies)}명")

# ── 5. JSON 저장 ──
with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
    json.dump(matching, f, ensure_ascii=False, indent=2)

print(f"\n✓ 저장 완료: {OUTPUT_JSON}")
