"""
드래프트 API
모든 조장/부장 접근 가능 (WebSocket 브로드캐스트 기반 실시간 드래프트)
"""
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse, StreamingResponse
from app.database import load_csv, save_csv
from app.auth.dependencies import get_current_user
from app.api.interview import check_interview_access
import pandas as pd
from datetime import datetime
from io import BytesIO
import urllib.parse

router = APIRouter(prefix="/api/draft", tags=["draft"])


def check_draft_access(user):
    """드래프트 접근 권한 확인 - 모든 조의 조장/부장 허용"""
    allowed, team_id, role = check_interview_access(user)
    if not allowed:
        raise HTTPException(status_code=403, detail="드래프트 접근 권한이 없습니다. (조장/부장만 가능)")
    return True


@router.get("/applicants")
async def get_applicants(request: Request):
    """지원자 목록 조회"""
    user = get_current_user(request)
    check_draft_access(user)
    
    df = load_csv("draft_applicants")
    if df.empty:
        return {"applicants": []}
    
    # 필수 컬럼 확인
    required_cols = ["이름", "성별", "학년", "학과", "상태", "주량", "면접_태도", "적극성", "첫인상", "총점"]
    for col in required_cols:
        if col not in df.columns:
            df[col] = "" if col in ["이름", "성별", "학과", "상태"] else 0
    
    applicants = []
    for _, row in df.iterrows():
        applicants.append({
            "name": row.get("이름", ""),
            "gender": row.get("성별", ""),
            "grade": int(row.get("학년", 1)) if pd.notna(row.get("학년")) else 1,
            "dept": row.get("학과", ""),
            "status": row.get("상태", "대기"),
            "drinking": int(row.get("주량", 0)) if pd.notna(row.get("주량")) else 0,
            "attitude": int(row.get("면접_태도", 5)) if pd.notna(row.get("면접_태도")) else 5,
            "activity": int(row.get("적극성", 3)) if pd.notna(row.get("적극성")) else 3,
            "first_impression": int(row.get("첫인상", 5)) if pd.notna(row.get("첫인상")) else 5,
            "total": int(row.get("총점", 0)) if pd.notna(row.get("총점")) else 0
        })
    
    return {"applicants": applicants}


@router.post("/evaluate")
async def evaluate_applicant(request: Request):
    """지원자 평가 저장"""
    user = get_current_user(request)
    check_draft_access(user)
    
    data = await request.json()
    name = data.get("name")
    
    df = load_csv("draft_applicants")
    if name not in df["이름"].values:
        return {"success": False, "message": "지원자를 찾을 수 없습니다."}
    
    idx = df[df["이름"] == name].index[0]
    
    # 평가 업데이트
    df.at[idx, "주량"] = data.get("drinking", 0)
    df.at[idx, "면접_태도"] = data.get("attitude", 5)
    df.at[idx, "적극성"] = data.get("activity", 3)
    df.at[idx, "첫인상"] = data.get("first_impression", 5)
    df.at[idx, "총점"] = data.get("total", 0)
    
    save_csv("draft_applicants", df)
    
    return {"success": True, "message": f"{name} 평가가 저장되었습니다."}


@router.get("/selections")
async def get_selections(request: Request):
    """드래프트 선택 기록 조회"""
    user = get_current_user(request)
    check_draft_access(user)
    
    df = load_csv("draft_selections")
    if df.empty:
        return {"selections": []}
    
    selections = []
    for _, row in df.iterrows():
        selections.append({
            "round": row.get("라운드", 0),
            "order": row.get("순서", 0),
            "group": row.get("조", ""),
            "applicant": row.get("지원자", ""),
            "time": row.get("선택시간", ""),
            "evaluator": row.get("평가자", "")
        })
    
    return {"selections": selections}


@router.post("/select")
async def select_applicant(request: Request):
    """지원자 선택 (드래프트)"""
    user = get_current_user(request)
    check_draft_access(user)
    
    data = await request.json()
    applicant_name = data.get("applicant")
    group = data.get("group")
    round_num = data.get("round", 1)
    order = data.get("order", 1)
    
    # 지원자 상태 업데이트
    df_app = load_csv("draft_applicants")
    if applicant_name not in df_app["이름"].values:
        return {"success": False, "message": "지원자를 찾을 수 없습니다."}
    
    idx = df_app[df_app["이름"] == applicant_name].index[0]
    df_app.at[idx, "상태"] = f"{group} 선택됨"
    save_csv("draft_applicants", df_app)
    
    # 선택 기록 저장
    df_sel = load_csv("draft_selections")
    new_selection = {
        "라운드": round_num,
        "순서": order,
        "조": group,
        "지원자": applicant_name,
        "선택시간": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "평가자": user.name
    }
    df_sel = pd.concat([df_sel, pd.DataFrame([new_selection])], ignore_index=True)
    save_csv("draft_selections", df_sel)
    
    return {"success": True, "message": f"{applicant_name}이(가) {group}에 선택되었습니다."}


@router.get("/status")
async def get_draft_status(request: Request):
    """현재 드래프트 상태 조회"""
    user = get_current_user(request)
    check_draft_access(user)
    
    df_app = load_csv("draft_applicants")
    df_sel = load_csv("draft_selections")
    
    # 상태별 카운트
    if "상태" in df_app.columns:
        waiting = len(df_app[df_app["상태"] == "대기"])
        selected = len(df_app[df_app["상태"] != "대기"])
    else:
        waiting = len(df_app)
        selected = 0
    
    # 최근 라운드
    current_round = 1
    current_order = 1
    if not df_sel.empty and "라운드" in df_sel.columns:
        current_round = int(df_sel["라운드"].max()) if pd.notna(df_sel["라운드"].max()) else 1
        round_selections = df_sel[df_sel["라운드"] == current_round]
        current_order = len(round_selections) + 1
        if current_order > 7:
            current_round += 1
            current_order = 1
    
    return {
        "waiting": waiting,
        "selected": selected,
        "total": len(df_app),
        "current_round": current_round,
        "current_order": current_order
    }


# 드래프트 상태 저장 경로
import json
import os
DRAFT_STATE_FILE = "/home/gksdm/kubaweb_fastapi/data/draft_state.json"


@router.post("/save-state")
async def save_draft_state(request: Request):
    """드래프트 상태 저장"""
    user = get_current_user(request)
    check_draft_access(user)
    
    try:
        data = await request.json()
        with open(DRAFT_STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return {"success": True}
    except Exception as e:
        return {"success": False, "message": str(e)}


@router.get("/load-state")
async def load_draft_state(request: Request):
    """드래프트 상태 로드"""
    user = get_current_user(request)
    check_draft_access(user)
    
    try:
        if os.path.exists(DRAFT_STATE_FILE):
            with open(DRAFT_STATE_FILE, 'r', encoding='utf-8') as f:
                state = json.load(f)
            return {"state": state}
        return {"state": None}
    except Exception as e:
        return {"state": None, "error": str(e)}


@router.get("/all-candidates")
async def get_all_candidates_for_draft(request: Request):
    """탈락자만 표시 (선발된 사람 제외) - 드래프트용"""
    user = get_current_user(request)
    # 조장/부장 또는 admin 접근 허용
    if not user:
        raise HTTPException(status_code=401, detail="로그인 필요")
    if not user.is_leader and not user.is_admin:
        allowed, team_id, role = check_interview_access(user)
        if not allowed:
            raise HTTPException(status_code=403, detail="접근 권한이 없습니다.")
    
    from app.api.interview import load_team_evaluations, load_summary_data, INTERVIEW_DIR, get_all_candidate_names, check_interview_access as iv_check
    
    # 드래프트 상태에서 선발된 사람 목록 가져오기
    selected_names = set()
    if os.path.exists(DRAFT_STATE_FILE):
        with open(DRAFT_STATE_FILE, 'r', encoding='utf-8') as f:
            state = json.load(f)
        groups = state.get("groups", {})
        for g in range(1, 8):
            gd = groups.get(str(g), {})
            members = gd.get("members", [])
            for name in members:
                if name and name != "N/A":
                    selected_names.add(name)
    
    # 현재 사용자의 조 파악 (자기 조의 등급 데이터를 우선 사용)
    _, my_team_id, _ = iv_check(user)
    
    all_candidates = {}
    
    # 먼저 면접 스케줄의 모든 지원자 초기화
    all_schedule_names = get_all_candidate_names()
    for name in all_schedule_names:
        # 선발된 사람은 제외
        if name in selected_names:
            continue
        all_candidates[name] = {"name": name, "gender": "", "reapply": "x",
                                "student_id": "", "major": "", "birth_date": "",
                                "grade": "", "avg_score": 0}
    
    for team_id in range(1, 8):
        # 평가 데이터에서 이름 수집
        data = load_team_evaluations(team_id)
        evaluations = data.get("evaluations", {})
        for key, val in evaluations.items():
            if val.get("skip_eval"):
                continue
            name = val.get("candidate_name")
            if not name:
                continue
            # 선발된 사람은 제외
            if name in selected_names:
                continue
            if name not in all_candidates:
                all_candidates[name] = {"name": name, "gender": "", "reapply": "x",
                                        "student_id": "", "major": "", "birth_date": "",
                                        "grade": "", "avg_score": 0}
            # 성별 정보 (평가 데이터에서)
            if val.get("gender"):
                all_candidates[name]["gender"] = val["gender"]
            # 평균점수 (최신 평가의 average 사용)
            if val.get("average"):
                all_candidates[name]["avg_score"] = val["average"]
        
        # 종합 데이터(summary)에서 성별/재지원/학번/학과/생년월일 가져오기
        summary = load_summary_data(team_id)
        candidates_extra = summary.get("candidates", {})
        for name, extra in candidates_extra.items():
            # 선발된 사람은 제외
            if name in selected_names:
                continue
            if name not in all_candidates:
                all_candidates[name] = {"name": name, "gender": "", "reapply": "x",
                                        "student_id": "", "major": "", "birth_date": "",
                                        "grade": "", "avg_score": 0}
            if extra.get("gender"):
                all_candidates[name]["gender"] = extra["gender"]
            if extra.get("reapply"):
                all_candidates[name]["reapply"] = extra["reapply"]
            if extra.get("student_id"):
                all_candidates[name]["student_id"] = extra["student_id"]
            if extra.get("major"):
                all_candidates[name]["major"] = extra["major"]
            if extra.get("birth_date"):
                all_candidates[name]["birth_date"] = extra["birth_date"]
            # 등급은 자기 조 데이터만 사용
            if team_id == my_team_id and extra.get("grade"):
                all_candidates[name]["grade"] = extra["grade"]
    
    # 등급 순서로 정렬 (S > A > B > C > D > F > 미지정)
    grade_order = {'S':0, 'A':1, 'B':2, 'C':3, 'D':4, 'F':5, '':6}
    sorted_candidates = sorted(
        all_candidates.values(),
        key=lambda x: (grade_order.get(x.get('grade', ''), 6), -(x.get('avg_score', 0) or 0))
    )
    
    return {"success": True, "candidates": sorted_candidates, "count": len(sorted_candidates)}

@router.get("/download-excel")
async def download_draft_excel(request: Request):
    """드래프트 결과를 엑셀 파일로 다운로드 (이미지와 동일한 형식)"""
    user = get_current_user(request)
    check_draft_access(user)
    
    try:
        # 드래프트 상태 로드
        if not os.path.exists(DRAFT_STATE_FILE):
            raise HTTPException(status_code=404, detail="드래프트 데이터가 없습니다.")
        
        with open(DRAFT_STATE_FILE, 'r', encoding='utf-8') as f:
            state = json.load(f)
        
        groups = state.get("groups", {})
        applicants_list = state.get("applicants", [])
        group_order = state.get("groupOrder", [7, 2, 4, 1, 5, 6, 3])  # 미디어 순서
        
        # 조장 이름 (운영진 소개 페이지와 동일)
        leaders = {
            "1": "정동욱",
            "2": "곽희수", 
            "3": "유정훈",
            "4": "이상엽",
            "5": "정택현",
            "6": "정동훈",
            "7": "유한음"
        }
        
        # 지원자 이름별 성별 맵 생성
        gender_map = {}
        for app in applicants_list:
            name = app.get("name", "")
            gender = app.get("gender", "")
            if name:
                gender_map[name] = gender
        
        # 엑셀 데이터 생성
        output = BytesIO()
        
        with pd.ExcelWriter(output, engine='openpyxl') as writer:
            # 데이터 구조 생성
            # 각 조마다 members를 순서대로 저장 (뽑은 순서)
            max_members = max([len(groups.get(str(g), {}).get("members", [])) for g in range(1, 8)])
            
            # 헤더 행 데이터 준비
            header_row1 = []  # 조 이름 (1조, 2조, ...)
            header_row2 = []  # 조장 이름
            header_row3 = ["미디어순서"]  # 미디어 순서
            
            # 각 조별 데이터 컬럼
            all_columns = []
            
            for g in range(1, 8):
                # 헤더
                header_row1.extend([f"{g}조", ""])
                header_row2.extend([leaders[str(g)], ""])
                
                # 미디어 순서에서 현재 조의 순서 찾기
                order_idx = group_order.index(g) + 1 if g in group_order else 0
                header_row3.extend([order_idx, ""])
                
                # 컬럼 이름
                all_columns.extend([f"{g}조_이름", f"{g}조_성별"])
            
            # 멤버 데이터 구성
            data_dict = {}
            for g in range(1, 8):
                gd = groups.get(str(g), {})
                members = gd.get("members", [])
                
                names = []
                genders = []
                
                for name in members:
                    names.append(name if name else "")
                    if name == "N/A" or not name:
                        genders.append("")
                    else:
                        genders.append(gender_map.get(name, ""))
                
                # 최대 멤버 수까지 빈 행 추가
                while len(names) < max_members:
                    names.append("")
                    genders.append("")
                
                data_dict[f"{g}조_이름"] = names
                data_dict[f"{g}조_성별"] = genders
            
            # 데이터프레임 생성
            df = pd.DataFrame(data_dict, columns=all_columns)
            
            # 엑셀에 쓰기 (index는 순서 번호)
            df.to_excel(writer, sheet_name="드래프트 결과", index=True, index_label="순서")
            
            # 스타일링
            from openpyxl.styles import PatternFill, Font, Alignment, Border, Side
            from openpyxl.utils import get_column_letter
            
            ws = writer.sheets["드래프트 결과"]
            
            # 헤더 3줄 삽입
            ws.insert_rows(1, 3)
            
            # 첫 번째 행: 조 이름
            ws.cell(1, 1, "")  # 순서 컬럼
            for idx, val in enumerate(header_row1, start=2):
                cell = ws.cell(1, idx, val)
                cell.font = Font(bold=True, size=11)
                cell.alignment = Alignment(horizontal="center", vertical="center")
                if val and "조" in val:
                    cell.fill = PatternFill(start_color="E8E8E8", end_color="E8E8E8", fill_type="solid")
            
            # 두 번째 행: 조장 이름
            ws.cell(2, 1, "")
            for idx, val in enumerate(header_row2, start=2):
                cell = ws.cell(2, idx, val)
                cell.font = Font(size=10)
                cell.alignment = Alignment(horizontal="center", vertical="center")
            
            # 세 번째 행: 미디어순서
            for idx, val in enumerate(header_row3, start=1):
                cell = ws.cell(3, idx, val)
                cell.font = Font(bold=True, size=10)
                cell.alignment = Alignment(horizontal="center", vertical="center")
                if idx == 1:
                    cell.fill = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")
            
            # 네 번째 행: 이름/성별 헤더 (원래 헤더)
            for col_idx in range(1, ws.max_column + 1):
                cell = ws.cell(4, col_idx)
                cell.fill = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")
                cell.font = Font(bold=True, size=10)
                cell.alignment = Alignment(horizontal="center", vertical="center")
            
            # 셀 병합 (조 이름, 조장 이름은 2열씩 병합)
            for g in range(1, 8):
                col_start = 2 + (g - 1) * 2
                ws.merge_cells(start_row=1, start_column=col_start, end_row=1, end_column=col_start + 1)
                ws.merge_cells(start_row=2, start_column=col_start, end_row=2, end_column=col_start + 1)
            
            # 데이터 행 색상 적용 (남: 분홍, 여: 파랑)
            pink_fill = PatternFill(start_color="FFB6C1", end_color="FFB6C1", fill_type="solid")
            blue_fill = PatternFill(start_color="ADD8E6", end_color="ADD8E6", fill_type="solid")
            
            for row_idx in range(5, ws.max_row + 1):
                for g in range(1, 8):
                    name_col = 2 + (g - 1) * 2
                    gender_col = name_col + 1
                    
                    name_cell = ws.cell(row_idx, name_col)
                    gender_cell = ws.cell(row_idx, gender_col)
                    
                    gender = gender_cell.value
                    if gender == "남":
                        name_cell.fill = pink_fill
                    elif gender == "여":
                        name_cell.fill = blue_fill
                    
                    # 가운데 정렬
                    name_cell.alignment = Alignment(horizontal="center", vertical="center")
                    gender_cell.alignment = Alignment(horizontal="center", vertical="center")
            
            # 순서 컬럼 가운데 정렬
            for row_idx in range(1, ws.max_row + 1):
                ws.cell(row_idx, 1).alignment = Alignment(horizontal="center", vertical="center")
            
            # 컬럼 너비 조정
            ws.column_dimensions['A'].width = 6  # 순서
            for g in range(1, 8):
                name_col_letter = get_column_letter(2 + (g - 1) * 2)
                gender_col_letter = get_column_letter(2 + (g - 1) * 2 + 1)
                ws.column_dimensions[name_col_letter].width = 10  # 이름
                ws.column_dimensions[gender_col_letter].width = 6  # 성별
            
            # 하단에 남/여/계 합계 추가
            summary_start_row = ws.max_row + 2
            
            ws.cell(summary_start_row, 1, "남")
            ws.cell(summary_start_row + 1, 1, "여")
            ws.cell(summary_start_row + 2, 1, "계")
            
            for row_idx in [summary_start_row, summary_start_row + 1, summary_start_row + 2]:
                cell = ws.cell(row_idx, 1)
                cell.font = Font(bold=True)
                cell.alignment = Alignment(horizontal="center", vertical="center")
                cell.fill = PatternFill(start_color="F0F0F0", end_color="F0F0F0", fill_type="solid")
            
            for g in range(1, 8):
                gd = groups.get(str(g), {})
                male_count = gd.get("male", 0)
                female_count = gd.get("female", 0)
                total_count = male_count + female_count
                
                # 이름 컬럼에 합계 표시 (성별 컬럼은 비움)
                name_col = 2 + (g - 1) * 2
                
                ws.cell(summary_start_row, name_col, male_count)
                ws.cell(summary_start_row + 1, name_col, female_count)
                ws.cell(summary_start_row + 2, name_col, total_count)
                
                for row_idx in [summary_start_row, summary_start_row + 1, summary_start_row + 2]:
                    cell = ws.cell(row_idx, name_col)
                    cell.alignment = Alignment(horizontal="center", vertical="center")
                    cell.font = Font(bold=True)
                    cell.fill = PatternFill(start_color="F0F0F0", end_color="F0F0F0", fill_type="solid")
        
        output.seek(0)
        
        filename = f"드래프트결과_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

        # HTTP headers must be latin-1; include both an ASCII fallback filename
        # and an RFC5987 encoded UTF-8 filename* so non-ASCII names work.
        try:
            ascii_fname = filename.encode('ascii')
            ascii_fname = filename
        except Exception:
            # remove non-ascii for fallback
            ascii_fname = ''.join([c for c in filename if ord(c) < 128]) or 'draft.xlsx'

        quoted = urllib.parse.quote(filename)
        content_disp = f"attachment; filename=\"{ascii_fname}\"; filename*=UTF-8''{quoted}"

        return StreamingResponse(
            output,
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"Content-Disposition": content_disp}
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"엑셀 생성 오류: {str(e)}")


@router.post("/trade")
async def trade_members(request: Request):
    """두 조원을 트레이드 (조 교환)"""
    user = get_current_user(request)
    check_draft_access(user)
    
    try:
        data = await request.json()
        name1 = data.get("name1", "").strip()
        name2 = data.get("name2", "").strip()
        
        if not name1 or not name2:
            return {"success": False, "message": "두 사람의 이름을 모두 입력해주세요."}
        
        if name1 == name2:
            return {"success": False, "message": "같은 사람끼리는 트레이드할 수 없습니다."}
        
        # 드래프트 상태 로드
        if not os.path.exists(DRAFT_STATE_FILE):
            return {"success": False, "message": "드래프트 데이터가 없습니다."}
        
        with open(DRAFT_STATE_FILE, 'r', encoding='utf-8') as f:
            state = json.load(f)
        
        groups = state.get("groups", {})
        
        # 두 사람이 속한 조 찾기
        group1 = None
        group2 = None
        
        for g in range(1, 8):
            gd = groups.get(str(g), {})
            members = gd.get("members", [])
            
            if name1 in members:
                group1 = str(g)
            if name2 in members:
                group2 = str(g)
        
        if not group1:
            return {"success": False, "message": f"{name1}을(를) 찾을 수 없습니다."}
        if not group2:
            return {"success": False, "message": f"{name2}을(를) 찾을 수 없습니다."}
        
        if group1 == group2:
            return {"success": False, "message": "같은 조 내에서는 트레이드할 수 없습니다."}
        
        # N/A는 트레이드 불가
        if name1 == "N/A" or name2 == "N/A":
            return {"success": False, "message": "N/A는 트레이드할 수 없습니다."}
        
        # 트레이드 실행
        gd1 = groups[group1]
        gd2 = groups[group2]
        
        idx1 = gd1["members"].index(name1)
        idx2 = gd2["members"].index(name2)
        
        # 조원 교환
        gd1["members"][idx1] = name2
        gd2["members"][idx2] = name1
        
        # 성별 카운트 업데이트를 위해 임시로 전체 재계산 (실제 성별 정보가 필요함)
        # 여기서는 간단히 남/여 카운트만 교환
        # 실제로는 지원자 데이터에서 성별 정보를 가져와야 함
        
        # 상태 저장
        with open(DRAFT_STATE_FILE, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        
        return {
            "success": True,
            "message": f"{name1} ({group1}조) ↔ {name2} ({group2}조) 트레이드 완료"
        }
    
    except Exception as e:
        return {"success": False, "message": f"트레이드 오류: {str(e)}"}