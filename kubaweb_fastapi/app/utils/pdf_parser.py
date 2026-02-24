"""
46기 지원서 PDF 파싱 유틸리티
- 지원자 이름과 페이지 매핑
- 나이, 학과, 학번, 동아리 경력 추출
"""
import os
import re
import json
import base64
import fitz  # PyMuPDF
from datetime import datetime
from typing import Optional, List, Dict
from pathlib import Path

PDF_PATH = "/home/gksdm/kubaweb_fastapi/interview/2.3 지원서 .pdf"
CACHE_PATH = "/home/gksdm/kubaweb_fastapi/data/pdf_cache.json"

# 특별 처리가 필요한 지원자들 (이름이 PDF에서 다르게 표기되는 경우)
SPECIAL_CANDIDATES = {
    '자리나': {'search_terms': ['자리나', 'Zarina', 'zarina'], 'page_offset': 0},
    '송준의': {'search_terms': ['송준의'], 'page_offset': 0}
}


def parse_candidate_info(text: str) -> dict:
    """페이지 텍스트에서 지원자 정보 추출"""
    info = {
        'name': '',
        'student_id': '',
        'birth_year': '',
        'age': 0,
        'major': '',
        'grade': '',
        'status': '',  # 재학/복학/휴학
        'address': '',
        'phone': '',
        'email': '',
        'club_experience': '',
        'semester_plan': '',
        'language': '',
        'language_level': '',
        'test_score': '',
        'overseas_experience': '',
        'buddy_preference': '',
        'media_volunteer': False,
    }
    
    # 이름
    name_match = re.search(r'이름\s*\n?\s*([가-힣]{2,4})\s', text[:600])
    if name_match:
        info['name'] = name_match.group(1)
    
    # 학번 (10자리)
    sid_match = re.search(r'학번[^\d]*(\d{10})', text[:1000])
    if sid_match:
        info['student_id'] = sid_match.group(1)
        # 학번에서 입학년도 추출
        year = sid_match.group(1)[:4]
        info['admission_year'] = year
    
    # 생년월일
    birth_match = re.search(r'생년월일\s*\n?\s*(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일', text[:1000])
    if birth_match:
        info['birth_year'] = birth_match.group(1)
        info['age'] = datetime.now().year - int(birth_match.group(1)) + 1  # 한국 나이
    
    # 전공
    major_match = re.search(r'전공\s*\n?\s*([가-힣A-Za-z\s]{2,20}?)\s*\n', text[:1000])
    if major_match:
        info['major'] = major_match.group(1).strip()
    
    # 학년
    grade_match = re.search(r'\((\d)\)학년\s*\((\d)\)학기', text[:1000])
    if grade_match:
        info['grade'] = f"{grade_match.group(1)}학년 {grade_match.group(2)}학기"
    
    # 재학/복학/휴학
    status_match = re.search(r'\(\s*(재학|복학|휴학)\s*[/\s]', text[:1000])
    if status_match:
        info['status'] = status_match.group(1)
    
    # 주소
    addr_match = re.search(r'주소[^\n]*\n?\s*\(?실거주지\)?\s*\n?\s*([^\n]+)', text[:1200])
    if addr_match:
        info['address'] = addr_match.group(1).strip()[:50]
    
    # 전화번호
    phone_match = re.search(r'(010\s*[-–]\s*\d{3,4}\s*[-–]\s*\d{4})', text[:1200])
    if phone_match:
        info['phone'] = phone_match.group(1).replace(' ', '')
    
    # 이메일
    email_match = re.search(r'([a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+)', text[:1500])
    if email_match:
        info['email'] = email_match.group(1)
    
    # 동아리/단체 활동 경력
    club_match = re.search(r'동아리.*?경력\s*\n?\s*([^\n]{3,200})', text[:2000], re.DOTALL)
    if club_match:
        info['club_experience'] = club_match.group(1).strip()[:150]
    
    # 학기 계획
    plan_match = re.search(r'학기\s*계획\s*\n?\s*([^\n]{3,200})', text[:2000])
    if plan_match:
        info['semester_plan'] = plan_match.group(1).strip()[:150]
    
    # 구사가능언어
    lang_match = re.search(r'구사가능언어권\s*\n?\s*회화능력[^\n]*\n?\s*([가-힣]+)\s*\n?\s*\(\s*(상|중|하)', text[:2500])
    if lang_match:
        info['language'] = lang_match.group(1)
        info['language_level'] = lang_match.group(2)
    
    # 토익 등 점수
    score_match = re.search(r'(토익|TOEIC|토플|TOEFL|IELTS)[^\d]*(\d+)', text[:2500])
    if score_match:
        info['test_score'] = f"{score_match.group(1)} {score_match.group(2)}"
    
    # 해외거주경험
    overseas_match = re.search(r'해외거주경험[^\n]*\n[^\n]*장소[^\n]*시일[^\n]*기간[^\n]*\n\s*([^\n]+)', text[:3000])
    if overseas_match:
        overseas_text = overseas_match.group(1).strip()
        if overseas_text and len(overseas_text) > 3:
            info['overseas_experience'] = overseas_text[:100]
    
    # 미디어 부원 희망
    if '□ Media Volunteer' in text or 'Media Volunteer' in text:
        # 체크되어 있는지 확인 (체크박스 표시 패턴)
        if re.search(r'[☑✓✔√]\s*Media', text) or re.search(r'카메라\s*모델\s*[:：]\s*\S+', text):
            info['media_volunteer'] = True
    
    return info


def build_candidate_index():
    """전체 PDF에서 지원자 인덱스 생성"""
    if not os.path.exists(PDF_PATH):
        return []
    
    doc = fitz.open(PDF_PATH)
    candidates = []
    current_candidate = None
    
    for i in range(len(doc)):
        page = doc[i]
        text = page.get_text()
        
        # 첫 페이지 패턴 확인 (이름과 학번이 있는 페이지)
        if '이름' in text[:200] and ('학번' in text[:400] or '생년월일' in text[:600]):
            # 새 지원자 시작
            info = parse_candidate_info(text)
            if info['name'] and len(info['name']) >= 2:
                # 이전 지원자 저장
                if current_candidate:
                    candidates.append(current_candidate)
                
                current_candidate = {
                    'name': info['name'],
                    'start_page': i + 1,
                    'end_page': i + 1,
                    'info': info
                }
        elif current_candidate:
            # 현재 지원자의 추가 페이지
            current_candidate['end_page'] = i + 1
    
    # 마지막 지원자 저장
    if current_candidate:
        candidates.append(current_candidate)
    
    total_pages = len(doc)
    doc.close()
    
    # 캐시 저장
    os.makedirs(os.path.dirname(CACHE_PATH), exist_ok=True)
    with open(CACHE_PATH, 'w', encoding='utf-8') as f:
        json.dump({
            'updated_at': datetime.now().isoformat(),
            'total_pages': total_pages,
            'candidates': candidates
        }, f, ensure_ascii=False, indent=2)
    
    return candidates


def get_candidate_index():
    """캐시된 인덱스 반환 또는 새로 생성"""
    if os.path.exists(CACHE_PATH):
        try:
            with open(CACHE_PATH, 'r', encoding='utf-8') as f:
                data = json.load(f)
                # 1시간 이내 캐시면 사용
                updated = datetime.fromisoformat(data['updated_at'])
                if (datetime.now() - updated).seconds < 3600:
                    return data['candidates']
        except:
            pass
    
    return build_candidate_index()


def find_candidate_pages(name: str) -> dict:
    """이름으로 지원자 페이지 범위 찾기"""
    candidates = get_candidate_index()
    
    for c in candidates:
        if c['name'] == name:
            return c
        # 부분 매칭 (동명이인 구분용)
        if name in c['name'] or c['name'] in name:
            return c
    
    return None


# 2.2 지원서 매핑 (2/2 면접자)
PDF_2_2_MAPPING = {
    '이가인': 7, '김승준': 10, '백지우': 13, '박수연': 16, '이예현': 19, '우가연': 22,
    '이지민': 25, '가석진': 28, '김채우': 31, '노은아': 34, '이지은': 37, '박진성': 40,
    '한아름': 49, '박규민': 52, 'Lena': 55, 'lena': 55, 'Lena Yang': 55, '양혜주': 55,
    '안예나': 58, '황민성': 61, '신동민': 64, '이은해': 67, '이주오': 70, '김건호': 73,
    '이언소': 76, '유민': 79, '이민지': 82, '정현서': 85, '라소예': 89, '이성곤': 92,
    '김영규': 95, '조현빈': 99, '주현태': 103, '류영선': 105, '이유리': 108, '김정현': 111,
    '조채윤': 114, '오정인': 118, '백지원': 121, '성주희': 124, '양예현': 127, '김민재': 130,
    '이예은': 136, '최발레리아': 139, '이민재': 142, '윤태희': 145, '김준영': 43, '권성주': 1, '김여원': 4
}

# 2.3 지원서 매핑 (2/3 면접자)
PDF_2_3_MAPPING = {
    '남유진': 1, '김진서': 4, '이서정': 7, '이경서': 10, '장여진': 13, '은지민': 16,
    '진민영': 19, '정환희': 22, '김나현': 25, '최연재': 28, '김민석': 31, '이강민주': 34,
    '김혜심': 37, '하승민': 40, '최희원': 43, '자리나': 46, '이보리': 49, '윤세연': 52,
    '양가은': 55, '허지승': 58, '이채영': 61, '김시현': 64, '김이경': 67, '이우재': 70,
    '박승아': 73, '신지원': 76, '김벼리': 79, '양지혜': 82, '선혜연': 85, '정하린': 88,
    '홍승현': 91, '이은경': 94, '김나영': 97, '김도윤': 100, '정우석': 103, '송준의': 106,
    '김나연': 109, '박선후': 112, '양지현': 115, '김지유': 118, '강주원': 121, '임세연': 124
}

# 2.4 지원서 매핑 (2/4 면접자)
PDF_2_4_MAPPING = {
    '송치언': 1, '조여정': 4, '주승빈': 22, '박수연(23)': 10, '김유경': 13, '지성민': 16, '임도현': 19,
    '김성지': 25, '조나영': 28, '정성윤': 31, '윤자빈': 34, '백승민': 37, '김수환': 40,
    '하인경': 43, '이동근': 46, '하성원': 49, '안영서': 52, '이정민': 55, '이선종': 58,
    '조민경': 61, '안효신': 65, '이아진': 69, '장준호': 72, '김태은': 75, '정지연': 80,
    '한성재': 83, '한상혁': 86, '최솔지': 89, '정민철': 7
}

# 2.5 지원서 매핑 (2/5 면접자)
PDF_2_5_MAPPING = {
    '한규서': 1, '박효준': 4, '김진하': 7, '박은아': 10, '차성경': 13, '이건준': 16, '박성민': 19, '한정현': 22,
    '주나연': 25, '변정수': 28, '이용준': 31, '강건': 34, '노지호': 37, '곽민지': 40, '박소윤': 43,
    '이다현': 46, '곽승연': 49, '정수안': 52, '이원희': 55, '정현영': 59, '임지후': 65,
    '전윤호': 68, '이승헌': 71, '염채윤': 73
}

# 4-6.pdf 매핑 (목요일 마지막 면접)
PDF_4_6_MAPPING = {
    '송예나': 1, '배정현': 4, '김하랑': 7, '최서원': 10, '김시은': 13
}

# 2.6 지원서 매핑 (2/6 면접자)
PDF_2_6_MAPPING = {
    '김선규': 1, '김상우': 3, '박시현': 6, '정서연': 9, '류예은': 12, '윤혜성': 15, '천재인': 18,
    '정윤지': 21, '강한나': 24, '양현진': 27, '박윤원': 30, '이승훈': 33, '황서윤': 36,
    '임수현': 39, '신지성': 42, '도현록': 45, '김태오': 48, '김규리': 51, '응우엔 팜 화이안': 55, '응우엔팜화이안': 55,
    '김수린': 58, '나지연': 61, '백동민': 63, '문병석': 66, '이소민': 69, '김예린': 72, '전상민': 75,
    '김윤재': 79, '임예원': 82, '김도연': 85, '하지원': 88
}


def get_candidate_pdf_pages(name: str, start_page: Optional[int] = None, max_pages: int = 3) -> List[Dict]:
    """지원자의 PDF 페이지를 이미지로 변환하여 반환"""
    try:
        interview_dir = Path(__file__).parent.parent.parent / "interview"
        
        # 이름에서 괄호 제거 (예: "이름(영문명)" -> "이름")
        clean_name = name.split('(')[0].strip() if '(' in name else name
        
        # 별도 파일들
        if "권성주" in clean_name:
            pdf_path = interview_dir / "(20-01)2020100022 권성주.pdf"
            if pdf_path.exists():
                print(f"[PDF] 권성주 별도 파일 로드: {pdf_path}")
                return _convert_standalone_pdf(pdf_path, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 권성주 파일 없음: {pdf_path}")
        elif "김여원" in clean_name:
            pdf_path = interview_dir / "(23-08 )2023130209김여원 pdf.pdf"
            if pdf_path.exists():
                print(f"[PDF] 김여원 별도 파일 로드: {pdf_path}")
                return _convert_standalone_pdf(pdf_path, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 김여원 파일 없음: {pdf_path}")
        elif "정지민" in clean_name:
            pdf_path = interview_dir / "(22- 20 )2022170630 정지민.pdf"
            if pdf_path.exists():
                print(f"[PDF] 정지민 별도 파일 로드: {pdf_path}")
                return _convert_standalone_pdf(pdf_path, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 정지민 파일 없음: {pdf_path}")
        elif "주승빈" in clean_name:
            pdf_path = interview_dir / "(22- 17 )2022170211 주승빈.pdf"
            if pdf_path.exists():
                print(f"[PDF] 주승빈 별도 파일 로드: {pdf_path}")
                return _convert_standalone_pdf(pdf_path, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 주승빈 파일 없음: {pdf_path}")
        
        # Lena Yang - 2.2 지원서
        elif "Lena" in name or "lena" in name.lower():
            pdf_path = interview_dir / "2.2 지원서.pdf"
            if pdf_path.exists():
                print(f"[PDF] Lena Yang 2.2 지원서.pdf 로드 (55-57페이지)")
                return _convert_pdf_with_range(pdf_path, 55, 57, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 2.2 지원서.pdf 파일 없음: {pdf_path}")
        
        # 2.2 지원서 매핑 (괄호 제거한 이름으로 검색)
        elif clean_name in PDF_2_2_MAPPING:
            pdf_path = interview_dir / "2.2 지원서.pdf"
            if pdf_path.exists():
                page_start = PDF_2_2_MAPPING[clean_name]
                print(f"[PDF] {clean_name} 2.2 지원서.pdf 로드 ({page_start}페이지)")
                return _convert_pdf_with_range(pdf_path, page_start, page_start + 2, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 2.2 지원서.pdf 파일 없음: {pdf_path}")
        
        # 2.4 지원서 매핑 (괄호 제거한 이름으로 검색)
        elif clean_name in PDF_2_4_MAPPING:
            pdf_path = interview_dir / "2.4 지원서.pdf"
            if pdf_path.exists():
                page_start = PDF_2_4_MAPPING[clean_name]
                print(f"[PDF] {clean_name} 2.4 지원서.pdf 로드 ({page_start}페이지)")
                return _convert_pdf_with_range(pdf_path, page_start, page_start + 2, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 2.4 지원서.pdf 파일 없음: {pdf_path}")
        
        # 2.5 지원서 매핑 (괄호 제거한 이름으로 검색)
        elif clean_name in PDF_2_5_MAPPING:
            pdf_path = interview_dir / "2.5 지원서.pdf"
            if pdf_path.exists():
                page_start = PDF_2_5_MAPPING[clean_name]
                print(f"[PDF] {clean_name} 2.5 지원서.pdf 로드 ({page_start}페이지)")
                return _convert_pdf_with_range(pdf_path, page_start, page_start + 2, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 2.5 지원서.pdf 파일 없음: {pdf_path}")
        
        # 2.6 지원서 매핑 (괄호 제거한 이름으로 검색)
        elif clean_name in PDF_2_6_MAPPING:
            pdf_path = interview_dir / "2.6 지원서.pdf"
            if pdf_path.exists():
                page_start = PDF_2_6_MAPPING[clean_name]
                print(f"[PDF] {clean_name} 2.6 지원서.pdf 로드 ({page_start}페이지)")
                return _convert_pdf_with_range(pdf_path, page_start, page_start + 2, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 2.6 지원서.pdf 파일 없음: {pdf_path}")
        
        # 4-6.pdf 매핑
        elif clean_name in PDF_4_6_MAPPING:
            pdf_path = interview_dir / "4-6.pdf"
            if pdf_path.exists():
                page_start = PDF_4_6_MAPPING[clean_name]
                print(f"[PDF] {clean_name} 4-6.pdf 로드 ({page_start}페이지)")
                return _convert_pdf_with_range(pdf_path, page_start, page_start + 2, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 4-6.pdf 파일 없음: {pdf_path}")
        
        # 자리나, 송준의 - 2.3 지원서
        elif "자리나" in clean_name:
            pdf_path = interview_dir / "2.3 지원서 .pdf"
            if pdf_path.exists():
                print(f"[PDF] 자리나 2.3 지원서 .pdf 로드 (45페이지)")
                return _convert_pdf_with_range(pdf_path, 45, 47, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 2.3 지원서 .pdf 파일 없음: {pdf_path}")
        elif "송준의" in clean_name:
            pdf_path = interview_dir / "2.3 지원서 .pdf"
            if pdf_path.exists():
                print(f"[PDF] 송준의 2.3 지원서 .pdf 로드 (106페이지)")
                return _convert_pdf_with_range(pdf_path, 106, 108, start_page, max_pages)
            else:
                print(f"[PDF ERROR] 2.3 지원서 .pdf 파일 없음: {pdf_path}")
        
        # 일반 지원자 - 2.3 지원서 .pdf에서 찾기
        pdf_path = interview_dir / "2.3 지원서 .pdf"
        if not pdf_path.exists():
            print(f"[PDF ERROR] 46기 지원서.pdf 파일 없음: {pdf_path}")
            return []
        
        # 페이지 범위 찾기
        page_range = find_candidate_pages(name)
        if not page_range:
            print(f"[PDF ERROR] {name} 페이지 범위를 찾을 수 없음")
            return []
        
        print(f"[PDF] {name} 페이지 범위: {page_range['start_page']}-{page_range['end_page']}")
        
        start, end = page_range['start_page'], page_range['end_page']
        
        # 시작 페이지 지정된 경우
        if start_page is not None:
            start = start_page - 1  # 0-based index
            end = min(start + max_pages - 1, end - 1)
        else:
            start = start - 1  # 0-based index
            end = min(start + max_pages - 1, end - 1)
        
        doc = fitz.open(str(pdf_path))
        total_pages = page_range['end_page'] - page_range['start_page'] + 1
        
        images = []
        for page_num in range(start, end + 1):
            if page_num >= len(doc):
                break
            
            page = doc[page_num]
            pix = page.get_pixmap(matrix=fitz.Matrix(300/72, 300/72))  # 300 DPI
            img_data = pix.tobytes("png")
            img_b64 = base64.b64encode(img_data).decode('utf-8')
            
            images.append({
                "page": page_num + 1,
                "data": f"data:image/png;base64,{img_b64}",
                "total_pages": total_pages
            })
        
        doc.close()
        return images
        
    except Exception as e:
        print(f"PDF 이미지 변환 오류 ({name}): {e}")
        return []


def _convert_standalone_pdf(pdf_path: Path, start_page: Optional[int] = None, max_pages: int = 3) -> List[Dict]:
    """별도 PDF 파일 변환 (권성주, 김여원용)"""
    try:
        doc = fitz.open(str(pdf_path))
        total_pages = len(doc)
        
        # 시작 페이지 처리
        start = (start_page - 1) if start_page else 0
        end = min(start + max_pages - 1, total_pages - 1)
        
        images = []
        for page_num in range(start, end + 1):
            page = doc[page_num]
            pix = page.get_pixmap(matrix=fitz.Matrix(300/72, 300/72))
            img_data = pix.tobytes("png")
            img_b64 = base64.b64encode(img_data).decode('utf-8')
            
            images.append({
                "page": page_num + 1,
                "data": f"data:image/png;base64,{img_b64}",
                "total_pages": total_pages
            })
        
        doc.close()
        return images
    except Exception as e:
        print(f"PDF 변환 오류: {e}")
        return []


def extract_candidate_info_from_pdf(name: str) -> dict:
    """PDF에서 지원자 정보 추출 (학과, 학번, 생년월일)"""
    info = {"student_id": "", "major": "", "birth_date": ""}
    
    try:
        interview_dir = Path(__file__).parent.parent.parent / "interview"
        clean_name = name.split('(')[0].strip() if '(' in name else name
        
        # 별도 파일 체크
        if "정지민" in clean_name:
            # 파일명: (22- 20 )2022170630 정지민.pdf
            info["student_id"] = "2022170630"  # 파일명에서 추출
            info["major"] = "정치외교학과"  # 수동 입력 (PDF 한글 깨짐)
            info["birth_date"] = "2001.11.20"
            print(f"[PDF Info] 정지민 별도 파일 (파일명 기반): {info}")
            return info
        
        elif "주승빈" in clean_name:
            # 파일명: (22- 17 )2022170211 주승빈.pdf
            info["student_id"] = "2022170211"  # 파일명에서 추출
            info["major"] = "경영학과"  # 수동 입력 (PDF 한글 깨짐)
            info["birth_date"] = "2002.08.05"
            print(f"[PDF Info] 주승빈 별도 파일 (파일명 기반): {info}")
            return info
        
        # 어떤 PDF 파일에서 찾을지 결정
        pdf_file = None
        start_page = None
        
        # 매핑에서 찾기 (우선순위: 2.2 -> 2.3 -> 2.4 -> 2.5 -> 2.6 -> 4-6)
        def find_in_mapping(mapping):
            for k, v in mapping.items():
                if k == clean_name or k == name or k in clean_name or clean_name in k or k in name or name in k:
                    return v
            return None
        
        page = find_in_mapping(PDF_2_2_MAPPING)
        if page:
            pdf_file = interview_dir / "2.2 지원서.pdf"
            start_page = page
        else:
            page = find_in_mapping(PDF_2_3_MAPPING)
            if page:
                pdf_file = interview_dir / "2.3 지원서 .pdf"
                start_page = page
            else:
                page = find_in_mapping(PDF_2_4_MAPPING)
                if page:
                    pdf_file = interview_dir / "2.4 지원서.pdf"
                    start_page = page
                else:
                    page = find_in_mapping(PDF_2_5_MAPPING)
                    if page:
                        pdf_file = interview_dir / "2.5 지원서.pdf"
                        start_page = page
                    else:
                        page = find_in_mapping(PDF_2_6_MAPPING)
                        if page:
                            pdf_file = interview_dir / "2.6 지원서.pdf"
                            start_page = page
                        else:
                            page = find_in_mapping(PDF_4_6_MAPPING)
                            if page:
                                pdf_file = interview_dir / "4-6.pdf"
                                start_page = page
        
        if not pdf_file or not pdf_file.exists():
            print(f"[PDF Info] 파일 없음: {name} -> {pdf_file}")
            return info
        
        if not start_page:
            start_page = 1
        
        doc = fitz.open(str(pdf_file))
        if start_page > len(doc):
            doc.close()
            return info
        
        # 해당 페이지 텍스트 추출
        page = doc[start_page - 1]
        text = page.get_text()
        
        # 학번 추출 (10자리, 공백/줄바꿈 허용)
        # "학번 (10 자리) 2023200033" 같은 패턴 처리
        sid_patterns = [
            r'학번[^\d]{0,30}([2][0][0-2][0-9][ \n]*[0-9][ \n]*[0-9][ \n]*[0-9][ \n]*[0-9][ \n]*[0-9][ \n]*[0-9][ \n]*[0-9][ \n]*[0-9][ \n]*[0-9])',  # 2020-2029 시작, 공백 허용
            r'학번[^\d]{0,30}(\d{10})',  # 연속 10자리
            r'(\d{4}[0-2]\d{5})',  # 패턴: 2020170001 같은 형식
        ]
        
        for pattern in sid_patterns:
            sid_match = re.search(pattern, text[:2000])
            if sid_match:
                # 공백/줄바꿈 제거
                student_id = re.sub(r'[\s\n]', '', sid_match.group(1))
                if len(student_id) == 10 and student_id.startswith('20'):
                    info["student_id"] = student_id
                    break
        
        # 전공 추출 (다양한 패턴 시도)
        major_patterns = [
            r'전공\s*\n?\s*([가-힣A-Za-z\s]{2,25}?)(?:\s*\n|\s{2,})',
            r'학과\s*\n?\s*([가-힣A-Za-z\s]{2,25}?)(?:\s*\n|\s{2,})',
            r'([\uAC00-\uD7A3]+(?:학과|학부|전공))',  # OO학과, OO학부, OO전공 패턴
        ]
        for pattern in major_patterns:
            major_match = re.search(pattern, text[:2000])
            if major_match:
                major = major_match.group(1).strip()
                # 불필요한 키워드 제거
                major = re.sub(r'(학년|학기|학번|이름|성별|생년월일)', '', major).strip()
                if len(major) >= 2 and len(major) <= 20:
                    info["major"] = major
                    break
        
        # 생년월일 추출 (다양한 형식 지원)
        # 1. YYYY년 MM월 DD일
        birth_match = re.search(r'생년월일\s*\n?\s*(\d{4})\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일', text[:2500])
        if birth_match:
            year = birth_match.group(1)
            month = birth_match.group(2).zfill(2)
            day = birth_match.group(3).zfill(2)
            info["birth_date"] = f"{year}.{month}.{day}"
        else:
            # 2. YYYY.MM.DD, YYYY/MM/DD, YYYY-MM-DD
            alt_birth = re.search(r'생년월일[^\d]*(\d{4})[-./](\d{1,2})[-./](\d{1,2})', text[:2500])
            if alt_birth:
                year = alt_birth.group(1)
                month = alt_birth.group(2).zfill(2)
                day = alt_birth.group(3).zfill(2)
                info["birth_date"] = f"{year}.{month}.{day}"
            else:
                # 3. YYYYMMDD (8자리 연속)
                alt_birth2 = re.search(r'생년월일[^\d]*(\d{4})(\d{2})(\d{2})', text[:2500])
                if alt_birth2:
                    year = alt_birth2.group(1)
                    month = alt_birth2.group(2)
                    day = alt_birth2.group(3)
                    info["birth_date"] = f"{year}.{month}.{day}"
                else:
                    # 4. YYMMDD (6자리) - 앞자리로 19/20 판단
                    alt_birth3 = re.search(r'생년월일[^\d]*(\d{2})(\d{2})(\d{2})\b', text[:2500])
                    if alt_birth3:
                        yy = alt_birth3.group(1)
                        year = ('20' if int(yy) <= 30 else '19') + yy
                        month = alt_birth3.group(2)
                        day = alt_birth3.group(3)
                        info["birth_date"] = f"{year}.{month}.{day}"
        
        doc.close()
        return info
    except Exception as e:
        print(f"[PDF Info] 추출 오류 ({name}): {e}")
        return info


def _convert_pdf_with_range(pdf_path: Path, range_start: int, range_end: int, 
                            start_page: Optional[int] = None, max_pages: int = 3) -> List[Dict]:
    """PDF 파일의 특정 페이지 범위 변환 (Lena Yang 등)"""
    try:
        doc = fitz.open(str(pdf_path))
        total_pages = range_end - range_start + 1
        
        # 범위 내에서 시작 페이지 처리
        if start_page:
            actual_start = range_start + start_page - 2  # 0-based, 범위 내 상대 위치
        else:
            actual_start = range_start - 1  # 0-based
        
        actual_end = min(actual_start + max_pages - 1, range_end - 1)
        
        images = []
        for page_num in range(actual_start, actual_end + 1):
            if page_num >= len(doc):
                break
            
            page = doc[page_num]
            pix = page.get_pixmap(matrix=fitz.Matrix(300/72, 300/72))
            img_data = pix.tobytes("png")
            img_b64 = base64.b64encode(img_data).decode('utf-8')
            
            images.append({
                "page": page_num - range_start + 2,  # 범위 내 페이지 번호
                "data": f"data:image/png;base64,{img_b64}",
                "total_pages": total_pages
            })
        
        doc.close()
        return images
    except Exception as e:
        print(f"PDF 범위 변환 오류: {e}")
        return []


if __name__ == "__main__":
    # 테스트
    candidates = build_candidate_index()
    print(f"총 {len(candidates)}명 파싱 완료")
    for c in candidates[:10]:
        print(f"  {c['name']}: {c['start_page']}-{c['end_page']}p, {c['info'].get('major', '')}, {c['info'].get('age', '')}세")


# 증명사진 캐시 디렉토리
PORTRAIT_CACHE_DIR = "/home/gksdm/kubaweb_fastapi/data/portrait_cache"


def get_candidate_portrait(name: str) -> Optional[str]:
    """PDF에서 지원자 증명사진을 추출하여 base64 문자열 반환
    
    Returns:
        base64 이미지 문자열 (data:image/...) 또는 None
    """
    try:
        interview_dir = Path(__file__).parent.parent.parent / "interview"
        clean_name = name.split('(')[0].strip() if '(' in name else name
        
        # 캐시 확인
        os.makedirs(PORTRAIT_CACHE_DIR, exist_ok=True)
        safe_name = re.sub(r'[^\w가-힣]', '_', name)
        cache_file = os.path.join(PORTRAIT_CACHE_DIR, f"{safe_name}.txt")
        if os.path.exists(cache_file):
            with open(cache_file, 'r') as f:
                cached = f.read().strip()
                if cached:
                    return cached
        
        # PDF 파일과 시작 페이지 찾기
        pdf_file, start_page = _find_candidate_pdf(clean_name, name, interview_dir)
        
        if not pdf_file or not pdf_file.exists():
            print(f"[Portrait] 파일 없음: {name}")
            return None
        
        if not start_page:
            start_page = 1
        
        doc = fitz.open(str(pdf_file))
        page_idx = start_page - 1
        
        if page_idx >= len(doc):
            doc.close()
            return None
        
        page = doc[page_idx]
        portrait_b64 = None
        
        # 방법 1: 임베디드 이미지에서 증명사진 추출
        images = page.get_images(full=True)
        for img in images:
            try:
                xref = img[0]
                base_image = doc.extract_image(xref)
                w, h = base_image['width'], base_image['height']
                ratio = h / w if w > 0 else 0
                # 세로가 더 긴 사진 (증명사진 비율)
                if 1.0 < ratio < 2.5 and w > 80 and h > 80 and len(base_image['image']) > 3000:
                    img_b64 = base64.b64encode(base_image['image']).decode('utf-8')
                    ext = base_image.get('ext', 'png')
                    portrait_b64 = f"data:image/{ext};base64,{img_b64}"
                    break
            except Exception as e:
                continue
        
        # 방법 2: 이미지가 없으면 사진 영역 크롭 렌더링
        if not portrait_b64:
            clip = fitz.Rect(20, 150, 140, 330)
            mat = fitz.Matrix(2, 2)  # 2x scale
            pix = page.get_pixmap(matrix=mat, clip=clip)
            img_data = pix.tobytes("png")
            if len(img_data) > 2000:  # 의미 있는 데이터인지 확인
                img_b64 = base64.b64encode(img_data).decode('utf-8')
                portrait_b64 = f"data:image/png;base64,{img_b64}"
        
        doc.close()
        
        # 캐시 저장
        if portrait_b64:
            with open(cache_file, 'w') as f:
                f.write(portrait_b64)
        
        return portrait_b64
    except Exception as e:
        print(f"[Portrait] 추출 오류 ({name}): {e}")
        return None


def _find_candidate_pdf(clean_name: str, name: str, interview_dir: Path):
    """지원자의 PDF 파일과 시작 페이지를 찾아 반환"""
    # 별도 파일들
    standalone_files = {
        '권성주': "(20-01)2020100022 권성주.pdf",
        '김여원': "(23-08 )2023130209김여원 pdf.pdf",
        '정지민': "(22- 20 )2022170630 정지민.pdf",
        '주승빈': "(22- 17 )2022170211 주승빈.pdf",
    }
    
    for cname, fname in standalone_files.items():
        if cname in clean_name:
            return interview_dir / fname, 1
    
    # Lena Yang
    if "Lena" in name or "lena" in name.lower():
        return interview_dir / "2.2 지원서.pdf", 55
    
    # 매핑에서 찾기
    def find_in_mapping(mapping):
        for k, v in mapping.items():
            if k == clean_name or k == name:
                return v
        return None
    
    mappings = [
        (PDF_2_2_MAPPING, "2.2 지원서.pdf"),
        (PDF_2_3_MAPPING, "2.3 지원서 .pdf"),
        (PDF_2_4_MAPPING, "2.4 지원서.pdf"),
        (PDF_2_5_MAPPING, "2.5 지원서.pdf"),
        (PDF_2_6_MAPPING, "2.6 지원서.pdf"),
        (PDF_4_6_MAPPING, "4-6.pdf"),
    ]
    
    for mapping, pdf_name in mappings:
        page = find_in_mapping(mapping)
        if page is not None:
            return interview_dir / pdf_name, page
    
    return None, None
