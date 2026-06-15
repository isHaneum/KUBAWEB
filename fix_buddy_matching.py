import csv
from collections import defaultdict

# 파일 읽기
input_file = '/home/gksdm/kubaweb_fastapi/data/버디매칭 최종본.csv'
output_file = '/home/gksdm/kubaweb_fastapi/data/버디매칭_수정본.csv'

with open(input_file, 'r', encoding='utf-8') as f:
    reader = csv.reader(f)
    rows = list(reader)

# 새로운 rows 생성
new_rows = []
new_rows.append(rows[0])  # 헤더

# 여성/남성 분리 및 올바른 매칭 적용
current_buddy = ""
is_male_section = False
buddy_counts = defaultdict(int)

print("=== 버디 매칭 재구성 중 ===\n")

for i, row in enumerate(rows[1:], start=2):
    # 빈 행 스킵
    if len(row) < 13:
        new_rows.append(row)
        continue
    
    # "남자배정" 확인
    if row[0] and '남자' in row[0]:
        is_male_section = True
        current_buddy = ""  # 남자 섹션 시작시 초기화
        new_rows.append(row)
        print(f">>> 남자 섹션 시작 (Line {i})\n")
        continue
    
    # 학번이 없으면 스킵
    if not row[2]:
        new_rows.append(row)
        continue
    
    # 현재 행의 버디 이름 확인
    buddy_name = row[12].strip() if len(row) > 12 else ''
    
    # 새로운 버디 이름이 있으면 업데이트
    if buddy_name:
        current_buddy = buddy_name
        print(f"Line {i}: 새 버디 [{current_buddy}] 시작")
    
    # 현재 버디를 적용
    if current_buddy:
        new_row = row.copy()
        if len(new_row) > 12:
            new_row[12] = current_buddy
        else:
            while len(new_row) <= 12:
                new_row.append('')
            new_row[12] = current_buddy
        
        buddy_counts[current_buddy] += 1
        new_rows.append(new_row)
    else:
        new_rows.append(row)

# 파일 저장
with open(output_file, 'w', encoding='utf-8', newline='') as f:
    writer = csv.writer(f)
    writer.writerows(new_rows)

print(f"\n=== 매칭 완료 ===")
print(f"총 학생 수: {len(new_rows)-1}명")
print(f"출력 파일: {output_file}")

# 매칭 통계
print(f"\n=== 조원별 매칭 통계 (총 {len(buddy_counts)}명) ===")
for buddy, count in sorted(buddy_counts.items()):
    print(f"{buddy}: {count}명")

# 여성/남성 구분 통계
female_count = sum(count for buddy, count in buddy_counts.items() if not ('조' in buddy and any(c in buddy for c in '가김나남노류문박도배변서성송신양염오윤이임장정조차천최하허홍주지천하하')))
male_count = sum(count for buddy, count in buddy_counts.items() if '조' in buddy and any(c in buddy for c in '가김나남노류문박도배변서성송신양염오윤이임장정조차천최하허홍주지천하하'))

# 더 정확한 구분
female_buddies = {}
male_buddies = {}
current_section = 'female'

for buddy, count in sorted(buddy_counts.items()):
    # "1조 주승빈"부터는 남성
    if '주승빈' in buddy or '정우석' in buddy or '가석진' in buddy:
        current_section = 'male'
    
    if current_section == 'female':
        female_buddies[buddy] = count
    else:
        male_buddies[buddy] = count

print(f"\n=== 성별 구분 통계 ===")
print(f"여성 조원: {len(female_buddies)}명, 버디: {sum(female_buddies.values())}명")
print(f"남성 조원: {len(male_buddies)}명, 버디: {sum(male_buddies.values())}명")
