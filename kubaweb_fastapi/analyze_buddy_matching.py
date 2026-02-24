import csv
from collections import defaultdict

# 파일 읽기
input_file = '/home/gksdm/kubaweb_fastapi/data/버디매칭 최종본.csv'

with open(input_file, 'r', encoding='utf-8') as f:
    reader = csv.reader(f)
    rows = list(reader)

# 헤더
header = rows[0]
print(f"헤더: {header}")
print(f"총 {len(rows)} 줄")

# 여성/남성 분리
female_students = []
male_students = []
is_male_section = False

for i, row in enumerate(rows[1:], start=2):
    if len(row) < 13:
        continue
    
    # "남자배정" 확인
    if row[0] and '남자' in row[0]:
        is_male_section = True
        print(f"\n남자 섹션 시작: line {i}")
        continue
    
    if not row[2]:  # 학번이 없으면 스킵
        continue
        
    if is_male_section:
        male_students.append((i, row))
    else:
        female_students.append((i, row))

print(f"\n여성 버디: {len(female_students)}명")
print(f"남성 버디: {len(male_students)}명")

# 여성 버디 매칭 분석
female_buddy_assignment = defaultdict(list)
current_buddy = None

print("\n=== 여성 버디 매칭 현황 ===")
for line_num, row in female_students:
    buddy_name = row[12].strip() if len(row) > 12 else ''
    student_name = row[3]
    
    if buddy_name:
        current_buddy = buddy_name
        female_buddy_assignment[buddy_name].append((line_num, student_name))
        print(f"Line {line_num}: {student_name} -> {buddy_name}")

print("\n=== 여성 조원별 매칭 수 ===")
for buddy, students in sorted(female_buddy_assignment.items()):
    print(f"{buddy}: {len(students)}명")
    for line_num, student_name in students[:3]:  # 처음 3명만 출력
        print(f"  - {student_name} (line {line_num})")
    if len(students) > 3:
        print(f"  ... 외 {len(students)-3}명")

# 남성 버디 매칭 분석
male_buddy_assignment = defaultdict(list)
current_buddy = None

print("\n=== 남성 버디 매칭 현황 ===")
for line_num, row in male_students:
    buddy_name = row[12].strip() if len(row) > 12 else ''
    student_name = row[3]
    
    if buddy_name:
        current_buddy = buddy_name
        male_buddy_assignment[buddy_name].append((line_num, student_name))
        print(f"Line {line_num}: {student_name} -> {buddy_name}")

print("\n=== 남성 조원별 매칭 수 ===")
for buddy, students in sorted(male_buddy_assignment.items()):
    print(f"{buddy}: {len(students)}명")
    for line_num, student_name in students[:3]:  # 처음 3명만 출력
        print(f"  - {student_name} (line {line_num})")
    if len(students) > 3:
        print(f"  ... 외 {len(students)-3}명")

print(f"\n여성 조원 수: {len(female_buddy_assignment)}")
print(f"남성 조원 수: {len(male_buddy_assignment)}")
print(f"\n목표 분배: 여성 {len(female_students)}명 / 조원 {len(female_buddy_assignment)}명 = 평균 {len(female_students)/max(len(female_buddy_assignment), 1):.1f}명/조원")
print(f"목표 분배: 남성 {len(male_students)}명 / 조원 {len(male_buddy_assignment)}명 = 평균 {len(male_students)/max(len(male_buddy_assignment), 1):.1f}명/조원")
