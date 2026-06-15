#!/usr/bin/env python3
"""Parse 버디매칭 최종본.pdf to buddy_matching.json - Single-pass version"""
import fitz, re, json
from collections import defaultdict

PDF_PATH = "/home/gksdm/kubaweb_fastapi/data/버디매칭 최종본.pdf"
OUT_PATH = "/home/gksdm/kubaweb_fastapi/data/buddy_matching.json"

doc = fitz.open(PDF_PATH)
print(f"Total pages: {len(doc)}")

def extract_markers(page):
    """Extract group markers from text spans at X > 390"""
    text_dict = page.get_text("dict")
    spans = []
    for blk in text_dict["blocks"]:
        if "lines" not in blk:
            continue
        for line in blk["lines"]:
            for span in line["spans"]:
                t = span["text"].strip()
                if t:
                    spans.append((span["bbox"][0], span["bbox"][1], t))
    spans.sort(key=lambda s: (s[1], s[0]))
    
    right = [(x, y, t) for x, y, t in spans if x > 390]
    
    skip_words = {'Female', 'Male', 'IFemale', 'IMale', '성별', 'SEP', 'VSP',
                  ')', '(', '경영대학', '문과대학', '공과대학', '정경대학',
                  '이과대학', '국제대학', '경전원', '사범대학', '포니정',
                  '한국어센터', '경영 대학', '경전 원', '공과대 학'}
    
    markers = []
    i = 0
    while i < len(right):
        x0, y0, t0 = right[i]
        group = [(x0, y0, t0)]
        j = i + 1
        while j < len(right) and abs(right[j][1] - y0) < 10:
            group.append(right[j])
            j += 1
        
        texts = [s[2] for s in group]
        combined = ''.join(texts)
        
        if all(any(t.startswith(sw) or t == sw for sw in skip_words) for t in texts):
            i = j
            continue
        
        m = re.match(r'^(\d)[조저]\s*(.+)', combined)
        if m:
            markers.append((y0, m.group(1) + '조', m.group(2).strip()))
        elif combined in ('Lena Yang', 'LenaYang'):
            markers.append((y0, '1조', 'Lena Yang'))
        else:
            for x, y, t in group:
                m2 = re.match(r'^(\d)[조저]\s+(.+)', t)
                if m2:
                    markers.append((y, m2.group(1) + '조', m2.group(2).strip()))
        i = j
    
    return markers

def is_header(row, keywords):
    s = str(row)
    return any(k in s for k in keywords)

# ──────────────────────────────────────────
# Single-pass: extract entries + markers per block
# ──────────────────────────────────────────
all_entries = []
all_markers = []  # (global_entry_idx, group, member_name)

for block in range(len(doc) // 3):
    p1, p2, p3 = block * 3, block * 3 + 1, block * 3 + 2
    
    # 1) Extract markers from page 3 TEXT (uses get_text, no table state issue)
    page3_markers = extract_markers(doc[p3])
    
    # 2) Extract tables ONE AT A TIME — extract data immediately
    #    PyMuPDF find_tables() may invalidate prior table objects
    
    # Page 3 FIRST (need both raw data AND cell positions for marker mapping)
    t3_found = doc[p3].find_tables()
    if not t3_found.tables:
        print(f"Block {block}: no table on page {p3}")
        continue
    tab3 = t3_found.tables[0]
    raw3 = tab3.extract()
    # Get 3rd physical column Y positions
    col_groups = defaultdict(list)
    for ri in range(tab3.row_count):
        cell = tab3.cells[ri * tab3.col_count]
        x = round(cell[0])
        y = cell[1]
        col_groups[x].append((ri, y))
    max_x = max(col_groups.keys())
    third_col_rows = sorted(col_groups[max_x], key=lambda r: r[1])
    
    # Page 1
    t1_found = doc[p1].find_tables()
    if not t1_found.tables:
        print(f"Block {block}: no table on page {p1}")
        continue
    raw1 = t1_found.tables[0].extract()
    
    # Page 2
    t2_found = doc[p2].find_tables()
    if not t2_found.tables:
        print(f"Block {block}: no table on page {p2}")
        continue
    raw2 = t2_found.tables[0].extract()
    
    # Header detection
    h1 = 1 if is_header(raw1[0], ['시작년도', '학번', '풀네임']) else 0
    h2 = 1 if is_header(raw2[0], ['지역', '나라', '출 신', '출신']) else 0
    h3 = 1 if is_header(raw3[0], ['이메일', '국 적', '국적', '성별']) else 0
    
    d1 = raw1[h1:]
    d2 = raw2[h2:]
    d3 = raw3[h3:]
    n = min(len(d1), len(d2), len(d3))
    
    # Remove header from third column Y positions
    if h3 and third_col_rows:
        min_y = min(r[1] for r in third_col_rows)
        tc_data = [(ri, y) for ri, y in third_col_rows if y > min_y + 5]
    else:
        tc_data = list(third_col_rows)
    tc_data.sort(key=lambda r: r[1])
    num_tc = len(tc_data)
    
    # Map markers to sequential entry indices
    global_offset = len(all_entries)
    for marker_y, grp, member_name in page3_markers:
        best_idx = 0
        best_dist = 99999
        for li, (ri, ry) in enumerate(tc_data):
            d = abs(marker_y - ry)
            if d < best_dist:
                best_dist = d
                best_idx = li
        
        if num_tc > 1:
            seq = round(best_idx * (n - 1) / (num_tc - 1))
        else:
            seq = 0
        
        all_markers.append((global_offset + seq, grp, member_name))
    
    # Build entries
    for i in range(n):
        r1, r2, r3 = d1[i], d2[i], d3[i]
        
        sid = str(r1[2] or '').strip()
        if 'E+' in sid or 'e+' in sid:
            try:
                sid = str(int(float(sid)))
            except:
                pass
        
        nationality = str(r3[1] or '').strip()
        gender = str(r3[2] or '').strip()
        if gender.startswith('I'):
            gender = gender[1:]
        if nationality.startswith('p'):
            nationality = nationality[1:]
        if 'OF AMER' in nationality and not nationality.endswith('AMERICA'):
            nationality = 'UNITED STATES OF AMERICA'
        
        university = str(r2[2] or '').strip()
        if university and university[0].islower() and len(university) > 1:
            university = university.lstrip('abcdefghijklmnopqrstuvwxyz')
        
        entry = {
            "name": str(r1[3] or '').strip(),
            "student_id": sid,
            "program": str(r1[4] or '').strip(),
            "region": str(r2[0] or '').strip(),
            "country": str(r2[1] or '').strip(),
            "university": university,
            "email1": str(r2[3] or '').strip() if len(r2) > 3 else '',
            "email2": str(r3[0] or '').strip(),
            "nationality": nationality,
            "gender": gender,
            "contact_status": "미연락",
            "notes": ""
        }
        all_entries.append(entry)
    
    print(f"Block {block}: h={h1},{h2},{h3}, n={n}, entries={len(all_entries)}, markers={len(page3_markers)}")

print(f"\nTotal entries: {len(all_entries)}")
print(f"Entry 0: name={all_entries[0]['name']}, country={all_entries[0]['country']}")
print(f"Entry 1: name={all_entries[1]['name']}, country={all_entries[1]['country']}")

# Assign entries to members
all_markers.sort(key=lambda m: m[0])
print(f"\nTotal markers: {len(all_markers)}")

result = {}
for i, (start_idx, grp, member_name) in enumerate(all_markers):
    end_idx = all_markers[i + 1][0] if i + 1 < len(all_markers) else len(all_entries)
    buddies = []
    for bi in range(start_idx, min(end_idx, len(all_entries))):
        b = dict(all_entries[bi])
        b["matched_group"] = grp
        b["matched_member"] = member_name
        buddies.append(b)
    result[member_name] = buddies

# Summary
print(f"\nTotal members: {len(result)}")
total_assigned = sum(len(v) for v in result.values())
print(f"Assigned: {total_assigned} / {len(all_entries)}")

for gn in range(1, 8):
    g = f"{gn}조"
    mems = [(n, len(b)) for n, b in result.items() if b and b[0]["matched_group"] == g]
    total = sum(c for _, c in mems)
    print(f"  {g}: {len(mems)}명, {total} buddies → {[(n, c) for n, c in mems]}")

# Quality check
first_m = list(result.keys())[0]
fb = result[first_m][0]
print(f"\n{first_m}'s 1st buddy: {fb['name']} | {fb['nationality']} | {fb['email2']}")

with open(OUT_PATH, "w", encoding="utf-8") as f:
    json.dump(result, f, ensure_ascii=False, indent=2)
print(f"\nSaved to {OUT_PATH}")
