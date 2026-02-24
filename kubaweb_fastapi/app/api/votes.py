"""
투표 API - kubaweb 기능 포팅
"""
from fastapi import APIRouter, Request, Form, HTTPException
from datetime import datetime
import csv
import os
from pathlib import Path

router = APIRouter(prefix="/votes", tags=["votes"])

# 데이터 파일 경로
DATA_DIR = Path(__file__).parent.parent.parent / "data"
VOTES_FILE = DATA_DIR / "votes.csv"
RESPONSES_FILE = DATA_DIR / "vote_responses.csv"

def ensure_files():
    """CSV 파일이 없으면 생성"""
    DATA_DIR.mkdir(exist_ok=True)
    
    if not VOTES_FILE.exists():
        with open(VOTES_FILE, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['id', 'title', 'description', 'options', 'deadline', 'multiple', 'author', 'created'])
            writer.writeheader()
    
    if not RESPONSES_FILE.exists():
        with open(RESPONSES_FILE, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=['vote_id', 'user', 'date', 'timestamp'])
            writer.writeheader()

def get_votes():
    """투표 목록 가져오기"""
    ensure_files()
    votes = []
    with open(VOTES_FILE, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            votes.append(row)
    return votes

def save_votes(votes):
    """투표 목록 저장"""
    ensure_files()
    with open(VOTES_FILE, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['id', 'title', 'description', 'options', 'deadline', 'multiple', 'author', 'created'])
        writer.writeheader()
        writer.writerows(votes)

def get_responses():
    """투표 응답 가져오기"""
    ensure_files()
    responses = []
    with open(RESPONSES_FILE, 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            responses.append(row)
    return responses

def save_responses(responses):
    """투표 응답 저장"""
    ensure_files()
    with open(RESPONSES_FILE, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=['vote_id', 'user', 'date', 'timestamp'])
        writer.writeheader()
        writer.writerows(responses)


@router.get("/")
async def list_votes(request: Request):
    """투표 목록 조회"""
    user = request.state.user
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    votes = get_votes()
    responses = get_responses()
    
    result = []
    for vote in votes:
        options_str = vote.get('options', '')
        options = options_str.split('|') if options_str else []
        
        # 각 옵션별 투표 수 계산
        option_data = []
        for opt in options:
            count = len([r for r in responses if r['vote_id'] == vote['id'] and r['date'] == opt])
            selected = any(r['vote_id'] == vote['id'] and r['date'] == opt and r['user'] == user.name for r in responses)
            option_data.append({
                'date': opt,
                'count': count,
                'selected': selected
            })
        
        # 마감 여부 확인
        deadline = vote.get('deadline', '')
        try:
            deadline_dt = datetime.strptime(deadline, '%Y-%m-%d')
            is_closed = datetime.now() > deadline_dt
        except:
            is_closed = False
        
        result.append({
            'id': vote['id'],
            'title': vote['title'],
            'description': vote.get('description', ''),
            'options': option_data,
            'deadline': deadline,
            'multiple': vote.get('multiple', 'false') == 'true',
            'author': vote.get('author', ''),
            'status': '마감됨' if is_closed else '진행중'
        })
    
    return {"votes": result}


@router.post("/")
async def create_vote(request: Request):
    """새 투표 생성 (조장/관리자만)"""
    user = request.state.user
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    if not user.is_admin and not user.is_leader:
        raise HTTPException(status_code=403, detail="권한이 없습니다")
    
    form = await request.form()
    title = form.get("title", "")
    description = form.get("description", "")
    multiple = form.get("multiple") in ("true", "on", True)
    
    # 날짜 옵션 수집 - dates[] 배열 또는 date1/date2/date3/date4 지원
    options = []
    dates_list = form.getlist("dates[]")
    if dates_list:
        options = [d for d in dates_list if d]
    else:
        for key in ["date1", "date2", "date3", "date4"]:
            val = form.get(key, "")
            if val:
                options.append(val)
    
    if not title or len(options) < 1:
        raise HTTPException(status_code=400, detail="제목과 최소 1개의 날짜 옵션이 필요합니다")
    
    votes = get_votes()
    
    # 새 ID 생성
    new_id = str(max([int(v['id']) for v in votes] + [0]) + 1)
    
    options_str = '|'.join(options)
    
    # 마감일은 마지막 옵션 날짜로
    deadline = max(options) if options else options[0]
    
    new_vote = {
        'id': new_id,
        'title': title,
        'description': description,
        'options': options_str,
        'deadline': deadline,
        'multiple': 'true' if multiple else 'false',
        'author': user.name,
        'created': datetime.now().strftime('%Y-%m-%d %H:%M')
    }
    
    votes.append(new_vote)
    save_votes(votes)
    
    return {"success": True, "id": new_id}


@router.post("/{vote_id}/vote")
async def submit_vote(
    request: Request,
    vote_id: str,
    date: str = Form(...)
):
    """투표하기"""
    user = request.state.user
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    votes = get_votes()
    vote = next((v for v in votes if v['id'] == vote_id), None)
    
    if not vote:
        raise HTTPException(status_code=404, detail="투표를 찾을 수 없습니다")
    
    responses = get_responses()
    is_multiple = vote.get('multiple', 'false') == 'true'
    
    # 기존 응답 확인
    existing = [r for r in responses if r['vote_id'] == vote_id and r['user'] == user.name and r['date'] == date]
    
    if existing:
        # 이미 투표한 경우 취소
        responses = [r for r in responses if not (r['vote_id'] == vote_id and r['user'] == user.name and r['date'] == date)]
    else:
        # 복수 선택 불가능이면 기존 투표 제거
        if not is_multiple:
            responses = [r for r in responses if not (r['vote_id'] == vote_id and r['user'] == user.name)]
        
        # 새 투표 추가
        responses.append({
            'vote_id': vote_id,
            'user': user.name,
            'date': date,
            'timestamp': datetime.now().strftime('%Y-%m-%d %H:%M')
        })
    
    save_responses(responses)
    
    return {"success": True}


@router.delete("/{vote_id}")
async def delete_vote(request: Request, vote_id: str):
    """투표 삭제 (작성자/관리자만)"""
    user = request.state.user
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다")
    
    votes = get_votes()
    vote = next((v for v in votes if v['id'] == vote_id), None)
    
    if not vote:
        raise HTTPException(status_code=404, detail="투표를 찾을 수 없습니다")
    
    if not user.is_admin and vote.get('author') != user.name:
        raise HTTPException(status_code=403, detail="권한이 없습니다")
    
    # 투표 삭제
    votes = [v for v in votes if v['id'] != vote_id]
    save_votes(votes)
    
    # 응답도 삭제
    responses = get_responses()
    responses = [r for r in responses if r['vote_id'] != vote_id]
    save_responses(responses)
    
    return {"success": True}
