"""
KUBA 46기 캘린더 - FastAPI 메인 앱
"""
import os
import re
import time
import asyncio
import threading
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
from fastapi import FastAPI, Request, Depends, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.middleware.gzip import GZipMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

# 라우터 임포트
from app.auth.routes import router as auth_router, init_admin
from app.auth.dependencies import get_current_user, User
from app.api.calendar import router as calendar_router
from app.api.notices import router as notices_router
from app.api.activities import router as activities_router
from app.api.schedules import router as schedules_router
from app.api.score import router as score_router
from app.api.admin import router as admin_router
from app.api.draft import router as draft_router
from app.api.votes import router as votes_router
from app.api.langex import router as langex_router
from app.api.profile import router as profile_router
from app.api.group_schedule import router as group_schedule_router
from app.api.staff import router as staff_router
from app.api.admin_tasks import router as admin_tasks_router
from app.api.community import router as community_router
from app.api.kubammunity import router as kubammunity_router
from app.api.exchange import router as exchange_router
from app.api.interview import router as interview_router
from app.api.activity_recommend import router as activity_recommend_router
from app.api.kuba_schedule import router as kuba_schedule_router
from app.api.buddy_matching import router as buddy_matching_router
from app.api.official_events import router as official_events_router
from app.api.games import router as games_router
from app.api.push import router as push_router
from app.api.korean_quiz import router as korean_quiz_router
from app.api.analytics import router as analytics_router
from app.api.bingo import router as bingo_router
from app.api.fortune import router as fortune_router
from app.api.survey import router as survey_router
from app.api.ghost_game import router as ghost_game_router
from app.api.hoi import router as hoi_router
from app.api.kupid import router as kupid_router
from app.api.isfl_ticket import router as isfl_ticket_router
from app.api.ws_manager import draft_manager

# 앱 생성
app = FastAPI(
    title="KUBA 46기 캘린더",
    description="KUBA 46기 동아리 캘린더 및 활동 관리 시스템",
    version="2.0.0"
)

# ===== 트래픽 최적화 미들웨어 =====
# GZip 압축: 응답 크기 줄여 대역폭 절약 (500바이트 이상 압축)
app.add_middleware(GZipMiddleware, minimum_size=500)


# ===== IP별 속도 제한 미들웨어 (Rate Limiting) =====
class RateLimitMiddleware(BaseHTTPMiddleware):
    """
    IP별 요청 횟수 제한 - 과도한 트래픽 방지
    슬라이딩 윈도우 카운터 방식 (메모리 효율적)
    """
    
    def __init__(self, app, max_requests: int = 60, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window = window_seconds
        # {ip: [count, window_start]}  — 윈도우 카운터 방식
        self.counters: dict = {}
        self._cleanup_counter = 0
        self._lock = threading.Lock()
    
    async def dispatch(self, request: Request, call_next):
        # 정적 파일, 헬스체크, analytics track은 제한 완화
        path = request.url.path
        if path.startswith('/static/') or path.startswith('/uploads/') or path == '/health':
            return await call_next(request)
        
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        
        with self._lock:
            # 100번에 한번 오래된 IP 정리
            self._cleanup_counter += 1
            if self._cleanup_counter >= 100:
                self._cleanup_counter = 0
                cutoff = now - self.window * 2
                for ip in list(self.counters.keys()):
                    if self.counters[ip][1] < cutoff:
                        del self.counters[ip]
            
            entry = self.counters.get(client_ip)
            if entry is None or (now - entry[1]) >= self.window:
                # 새 윈도우 시작
                self.counters[client_ip] = [1, now]
            else:
                entry[0] += 1
                if entry[0] > self.max_requests:
                    return JSONResponse(
                        status_code=429,
                        content={"error": "요청이 너무 많습니다. 잠시 후 다시 시도해주세요."},
                        headers={"Retry-After": str(self.window)}
                    )
        
        return await call_next(request)


# ===== 요청 타임아웃 미들웨어 =====
class TimeoutMiddleware(BaseHTTPMiddleware):
    """요청이 30초 넘으면 자동 타임아웃 (무한 대기 방지)"""
    
    async def dispatch(self, request: Request, call_next):
        try:
            return await asyncio.wait_for(call_next(request), timeout=30.0)
        except asyncio.TimeoutError:
            return JSONResponse(
                status_code=504,
                content={"error": "요청 처리 시간이 초과되었습니다."}
            )

app.add_middleware(TimeoutMiddleware)

# IP당 60초에 500회 요청 제한 (1000명 동시 접속 + 탭 트래킹 고려)
app.add_middleware(RateLimitMiddleware, max_requests=500, window_seconds=60)


# ===== 글로벌 에러 핸들러 =====
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    """예상치 못한 서버 에러 처리 - 500 에러 시 사용자에게 안내"""
    import traceback
    traceback.print_exc()
    return JSONResponse(
        status_code=500,
        content={"error": "서버 오류가 발생했습니다. 잠시 후 다시 시도해주세요."}
    )


# 정적 파일 캐시 미들웨어: JS/CSS/이미지 캐싱으로 반복 요청 감소
class StaticCacheMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        path = request.url.path
        # 정적 파일에 캐시 헤더 추가
        if path.startswith('/static/'):
            if '/icons/' in path:
                response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
                response.headers['Pragma'] = 'no-cache'
                response.headers['Expires'] = '0'
            elif any(path.endswith(ext) for ext in ('.js', '.css')):
                response.headers['Cache-Control'] = 'public, max-age=3600, stale-while-revalidate=86400'
            elif any(path.endswith(ext) for ext in ('.png', '.jpg', '.jpeg', '.gif', '.svg', '.ico', '.webp', '.woff2', '.woff', '.ttf')):
                response.headers['Cache-Control'] = 'public, max-age=604800, immutable'
        elif path.startswith('/uploads/'):
            response.headers['Cache-Control'] = 'public, max-age=86400'
        return response

app.add_middleware(StaticCacheMiddleware)

# 정적 파일
BASE_DIR = Path(__file__).resolve().parent
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

# 업로드 파일 (기존 kubaweb에서)
app.mount("/uploads", StaticFiles(directory="/home/gksdm/kubaweb/uploads"), name="uploads")

# 템플릿
templates = Jinja2Templates(directory=BASE_DIR / "templates")

# 라우터 등록
app.include_router(auth_router)
app.include_router(calendar_router)
app.include_router(notices_router)
app.include_router(activities_router)
app.include_router(schedules_router)
app.include_router(score_router)
app.include_router(admin_router)
app.include_router(draft_router)
app.include_router(votes_router)
app.include_router(langex_router)
app.include_router(profile_router)
app.include_router(group_schedule_router)
app.include_router(staff_router)
app.include_router(admin_tasks_router)
app.include_router(community_router)
app.include_router(kubammunity_router)
app.include_router(exchange_router)
app.include_router(interview_router)
app.include_router(activity_recommend_router)
app.include_router(kuba_schedule_router)
app.include_router(buddy_matching_router)
app.include_router(official_events_router)
app.include_router(games_router)
app.include_router(push_router)
app.include_router(fortune_router)
app.include_router(korean_quiz_router)
app.include_router(analytics_router)
app.include_router(bingo_router)
app.include_router(survey_router)
app.include_router(hoi_router)
app.include_router(ghost_game_router)
app.include_router(kupid_router)
app.include_router(isfl_ticket_router)


@app.on_event("startup")
async def startup():
    """앱 시작 시 초기화"""
    init_admin()
    # CSV 캐시 워밍: 자주 쓰는 파일 미리 로드
    from app.database import load_csv
    for key in ("users", "attendance", "activity"):
        try:
            load_csv(key)
        except Exception:
            pass
    # 오래된 커뮤니티 이미지 정리 (1주일 이상)
    try:
        from app.api.kubammunity import cleanup_old_community_images
        cleaned = cleanup_old_community_images(days=7)
        if cleaned > 0:
            print(f"[startup] Cleaned {cleaned} old community images")
    except Exception as e:
        print(f"[startup] Community image cleanup error: {e}")


@app.on_event("shutdown")
async def shutdown():
    """앱 종료 시 미저장 analytics 플러시"""
    try:
        from app.api.analytics import _flush_to_disk
        _flush_to_disk()
    except Exception:
        pass


# PWA: Service Worker는 루트 경로에서 제공해야 scope가 '/'가 됨
@app.get("/sw.js")
async def service_worker():
    """PWA Service Worker - 루트 스코프 필수"""
    return FileResponse(
        BASE_DIR / "static" / "sw.js",
        media_type="application/javascript",
        headers={
            "Cache-Control": "no-cache, no-store, must-revalidate",
            "Service-Worker-Allowed": "/"
        }
    )


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """메인 페이지"""
    user = get_current_user(request)
    
    # Deep link: ?goto=notices/group/42
    goto = request.query_params.get("goto", "")
    goto = re.sub(r'[^a-zA-Z0-9/\-_]', '', goto)  # sanitize
    
    if not user:
        redirect_url = "/login"
        if goto:
            redirect_url += f"?goto={quote(goto)}"
        return RedirectResponse(url=redirect_url, status_code=303)
    
    now = datetime.now()
    
    # Load Kakao Maps API key from .env.secrets
    kakao_key = ""
    secrets_path = Path(__file__).resolve().parent.parent / ".env.secrets"
    if secrets_path.exists():
        for line in secrets_path.read_text().splitlines():
            if line.startswith("KAKAO_JS_KEY="):
                kakao_key = line.split("=", 1)[1].strip()

    return templates.TemplateResponse("main.html", {
        "request": request,
        "user": user,
        "year": now.year,
        "month": now.month,
        "kakao_js_key": kakao_key,
        "goto": goto
    })


@app.get("/afterparty", response_class=HTMLResponse)
async def afterparty_page(request: Request):
    """입실렌티 뒷풀이 QR 티켓 공개 페이지 (로그인 불필요)"""
    return templates.TemplateResponse("isfl_afterparty.html", {"request": request})


@app.get("/ticket/{token}", response_class=HTMLResponse)
async def ticket_page(token: str, request: Request):
    """입실렌티 뒷풀이 QR 티켓 페이지 (로그인 불필요)"""
    # token 형식 검증 (UUID4 – 36자리)
    import re as _re
    if not _re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", token, _re.I):
        return HTMLResponse("<h2>유효하지 않은 티켓 링크입니다</h2>", status_code=400)
    user = get_current_user(request)
    return templates.TemplateResponse("isfl_ticket.html", {
        "request": request,
        "token": token,
        "user": user,
    })


@app.get("/ticket-my", response_class=HTMLResponse)
async def my_ticket_page(request: Request):
    """로그인 사용자의 내 티켓 리다이렉트"""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login?goto=ticket-my", status_code=303)
    # API를 통해 토큰 조회 후 리다이렉트
    from app.api.isfl_ticket import load_tickets, _index_key
    tickets = load_tickets()
    for ptype in ("member", "buddy", "extra"):
        key = _index_key(user.name, user.group, ptype)
        if key in tickets["name_index"]:
            token = tickets["name_index"][key]
            return RedirectResponse(url=f"/ticket/{token}", status_code=303)
    return templates.TemplateResponse("isfl_ticket.html", {
        "request": request,
        "token": "",
        "user": user,
    })


@app.get("/ticket-scanner", response_class=HTMLResponse)
async def scanner_page(request: Request):
    """뒷풀이 입장 스캐너 (누구나 접근 가능)"""
    user = get_current_user(request)
    return templates.TemplateResponse("isfl_scanner.html", {
        "request": request,
        "user": user,
        "staff_name": user.name if user else "스태프",
    })


@app.get("/ticket-admin", response_class=HTMLResponse)
async def ticket_admin_page(request: Request):
    """뒷풀이 참가자 관리 대시보드 (스태프 전용)"""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login?goto=ticket-admin", status_code=303)
    from app.api.isfl_ticket import is_staff
    if not is_staff(user):
        return HTMLResponse("<h2>스태프 권한이 필요합니다</h2>", status_code=403)
    return templates.TemplateResponse("isfl_admin.html", {
        "request": request,
        "user": user,
    })


@app.get("/kubati", response_class=HTMLResponse)
async def kubati_page(request: Request):
    """KUBATI 성격 테스트 페이지"""
    user = get_current_user(request)

    if not user:
        return RedirectResponse(url="/login", status_code=303)

    return templates.TemplateResponse("kubati.html", {
        "request": request,
        "user": user,
    })


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """로그인 페이지"""
    user = get_current_user(request)
    
    if user:
        return RedirectResponse(url="/", status_code=303)
    
    # QR 설정 로드
    qr_visible = True
    try:
        import json
        settings_path = Path(__file__).parent.parent / "data" / "site_settings.json"
        if settings_path.exists():
            with open(settings_path) as f:
                qr_visible = json.load(f).get("qr_visible", True)
    except:
        pass
    
    return templates.TemplateResponse("login.html", {
        "request": request,
        "error": None,
        "qr_visible": qr_visible
    })


# 헬스 체크
@app.get("/health")
async def health():
    return {"status": "ok", "version": "2.0.0"}


# WebSocket 엔드포인트 - 드래프트 실시간 브로드캐스트
DRAFT_STATE_FILE = "/home/gksdm/kubaweb_fastapi/data/draft_state.json"

@app.websocket("/ws/draft")
async def websocket_draft(websocket: WebSocket):
    import json as _json
    import os as _os
    await draft_manager.connect(websocket)
    try:
        # 연결 즉시 서버에 저장된 상태를 full_state로 전송
        if _os.path.exists(DRAFT_STATE_FILE):
            with open(DRAFT_STATE_FILE, 'r', encoding='utf-8') as f:
                saved = _json.load(f)
            await draft_manager.send_personal(websocket, {"type": "full_state", "state": saved})
        
        while True:
            data = await websocket.receive_text()
            msg = _json.loads(data)
            # pick/skip 시 서버 상태도 동기화 (turnIndex 업데이트)
            if msg.get("type") in ("pick", "skip", "draft_start", "draft_pause", "draft_resume", "reset"):
                try:
                    if _os.path.exists(DRAFT_STATE_FILE):
                        with open(DRAFT_STATE_FILE, 'r', encoding='utf-8') as f:
                            state = _json.load(f)
                    else:
                        state = {}
                    if msg["type"] == "pick":
                        state["turnIndex"] = msg.get("turnIndex", state.get("turnIndex", 0)) + 1
                    elif msg["type"] == "skip":
                        state["turnIndex"] = msg.get("turnIndex", state.get("turnIndex", 0)) + 1
                    elif msg["type"] == "draft_start":
                        state["started"] = True
                        state["paused"] = False
                        state["groupOrder"] = msg.get("groupOrder", [7,2,4,5,1,6,3])
                    elif msg["type"] == "draft_pause":
                        state["paused"] = True
                    elif msg["type"] == "draft_resume":
                        state["paused"] = False
                    elif msg["type"] == "reset":
                        state["turnIndex"] = 0
                        state["started"] = False
                        state["paused"] = False
                    with open(DRAFT_STATE_FILE, 'w', encoding='utf-8') as f:
                        _json.dump(state, f, ensure_ascii=False, indent=2)
                except Exception:
                    pass
            await draft_manager.broadcast(msg, exclude=websocket)
    except WebSocketDisconnect:
        draft_manager.disconnect(websocket)
    except Exception:
        draft_manager.disconnect(websocket)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8502)
