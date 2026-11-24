"""KUBA 47기 운영 웹앱."""
import os
import time
import asyncio
import hashlib
import io
from collections import defaultdict, deque
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, Request, Depends
from fastapi.responses import HTMLResponse, RedirectResponse, FileResponse, JSONResponse, StreamingResponse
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
from app.api.votes import router as votes_router
from app.api.langex import router as langex_router
from app.api.profile import router as profile_router
from app.api.group_schedule import router as group_schedule_router
from app.api.staff import router as staff_router
from app.api.admin_tasks import router as admin_tasks_router
from app.api.community import router as community_router
from app.api.kubammunity import router as kubammunity_router
from app.api.exchange import router as exchange_router
from app.api.activity_recommend import router as activity_recommend_router
from app.api.kuba_schedule import router as kuba_schedule_router
from app.api.buddy_matching import router as buddy_matching_router
from app.api.official_events import router as official_events_router
from app.api.games import router as games_router
from app.api.push import router as push_router
from app.api.korean_quiz import router as korean_quiz_router
from app.api.fortune import router as fortune_router
from app.api.hoi import router as hoi_router
from app.api.survey import router as survey_router
from app.api.halloween import (
    is_admin as is_halloween_admin,
    router as halloween_router,
)
from app.api.group7_purchases import (
    is_group7_admin,
    is_group7_member,
    router as group7_purchases_router,
    sync_seed_orders,
)
from app.api.hangang import router as hangang_router
from app.config import COHORT, DATA_DIR, DATA_ROOT, FILES, UPLOADS_DIR

# 앱 생성
app = FastAPI(
    title=f"KUBA {COHORT}기 캘린더",
    description=f"KUBA {COHORT}기 동아리 캘린더 및 활동 관리 시스템",
    version="2.0.0"
)

# ===== 트래픽 최적화 미들웨어 =====
# GZip 압축: 응답 크기 줄여 대역폭 절약 (500바이트 이상 압축)
app.add_middleware(GZipMiddleware, minimum_size=500)


# ===== IP별 속도 제한 미들웨어 (Rate Limiting) =====
class RateLimitMiddleware(BaseHTTPMiddleware):
    """IP별 요청 횟수 제한 - 과도한 트래픽 방지"""
    
    def __init__(self, app, max_requests: int = 60, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window = window_seconds
        self.requests: dict[str, deque] = defaultdict(deque)
        self._cleanup_counter = 0
    
    async def dispatch(self, request: Request, call_next):
        # 정적 파일, 헬스체크는 제한 안 함
        path = request.url.path
        if path.startswith('/static/') or path.startswith('/uploads/') or path == '/health':
            return await call_next(request)
        
        client_ip = request.client.host if request.client else "unknown"
        now = time.time()
        
        # 오래된 기록 정리 (100번에 한번 전체 정리)
        self._cleanup_counter += 1
        if self._cleanup_counter >= 100:
            self._cleanup_counter = 0
            cutoff = now - self.window
            for ip in list(self.requests.keys()):
                while self.requests[ip] and self.requests[ip][0] <= cutoff:
                    self.requests[ip].popleft()
                if not self.requests[ip]:
                    del self.requests[ip]
        
        # 현재 윈도우 내 요청 수 확인
        cutoff = now - self.window
        while self.requests[client_ip] and self.requests[client_ip][0] <= cutoff:
            self.requests[client_ip].popleft()
        
        if len(self.requests[client_ip]) >= self.max_requests:
            return JSONResponse(
                status_code=429,
                content={"error": "요청이 너무 많습니다. 잠시 후 다시 시도해주세요."}
            )
        
        self.requests[client_ip].append(now)
        return await call_next(request)


# 대규모 행사장 NAT/리버스 프록시에서 1,000명이 같은 IP로 보일 수 있어 여유 있게 제한합니다.
app.add_middleware(RateLimitMiddleware, max_requests=10000, window_seconds=60)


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
            if any(path.endswith(ext) for ext in ('.js', '.css')):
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

# 업로드 파일
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOADS_DIR), name="uploads")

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
app.include_router(votes_router)
app.include_router(langex_router)
app.include_router(profile_router)
app.include_router(group_schedule_router)
app.include_router(staff_router)
app.include_router(admin_tasks_router)
app.include_router(community_router)
app.include_router(kubammunity_router)
app.include_router(exchange_router)
app.include_router(activity_recommend_router)
app.include_router(kuba_schedule_router)
app.include_router(buddy_matching_router)
app.include_router(official_events_router)
app.include_router(games_router)
app.include_router(push_router)
app.include_router(korean_quiz_router)
app.include_router(fortune_router)
app.include_router(hoi_router)
app.include_router(survey_router)
app.include_router(halloween_router)
app.include_router(group7_purchases_router)
app.include_router(hangang_router)


@app.on_event("startup")
async def startup():
    """앱 시작 시 초기화"""
    init_admin()
    await asyncio.to_thread(sync_seed_orders)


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


_site_qr_png: bytes | None = None


@app.get("/site-qr.png")
async def site_qr():
    """메인/로그인 하단에서 공용으로 쓰는 kuba46.art 접속 QR."""
    global _site_qr_png
    if _site_qr_png is None:
        import qrcode
        qr = qrcode.QRCode(version=None, box_size=8, border=3)
        qr.add_data("https://kuba46.art")
        qr.make(fit=True)
        output = io.BytesIO()
        qr.make_image(fill_color="#111111", back_color="white").save(output, format="PNG")
        _site_qr_png = output.getvalue()
    return StreamingResponse(
        io.BytesIO(_site_qr_png), media_type="image/png",
        headers={"Cache-Control": "public, max-age=604800, immutable"},
    )


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """메인 페이지"""
    actual_user = get_current_user(request)
    
    if not actual_user:
        return RedirectResponse(url="/login", status_code=303)

    # 유한음 관리자 전용 화면 역할 미리보기. 인증 권한은 실제 관리자 토큰을 유지한다.
    can_switch_view = actual_user.is_admin and actual_user.name == "유한음"
    admin_view_mode = "admin"
    user = actual_user
    if can_switch_view:
        requested_view = request.query_params.get("view", "admin").strip().lower()
        if requested_view in {"admin", "member", "buddy"}:
            admin_view_mode = requested_view
        if admin_view_mode == "member":
            user = User(name=actual_user.name, group=actual_user.group, role="member", position="")
        elif admin_view_mode == "buddy":
            user = User(name=actual_user.name, group=actual_user.group, role="buddy", position="")
    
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
        "actual_user": actual_user,
        "can_switch_view": can_switch_view,
        "admin_view_mode": admin_view_mode,
        "year": now.year,
        "month": now.month,
        "kakao_js_key": kakao_key
    })


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    """로그인 페이지"""
    user = get_current_user(request)
    
    if user:
        return RedirectResponse(url="/", status_code=303)
    
    return templates.TemplateResponse("login_unified.html", {
        "request": request,
        "error": None,
        "minimal_assets": True,
    })


@app.get("/halloween", response_class=HTMLResponse)
async def halloween_page(request: Request):
    """Public Halloween registration lookup and QR ticket page."""
    return templates.TemplateResponse("halloween.html", {"request": request, "token": ""})


@app.get("/halloween/ticket/{token}", response_class=HTMLResponse)
async def halloween_ticket_page(token: str, request: Request):
    return templates.TemplateResponse("halloween.html", {"request": request, "token": token})


@app.get("/halloween/scanner", response_class=HTMLResponse)
async def halloween_scanner_page(request: Request):
    """Public no-login scanner used at the event entrance."""
    return templates.TemplateResponse("halloween_scanner.html", {"request": request})


@app.get("/halloween/admin", response_class=HTMLResponse)
async def halloween_admin_page(request: Request):
    user = get_current_user(request)
    can_manage = is_halloween_admin(user)
    return templates.TemplateResponse(
        "halloween_admin.html",
        {"request": request, "user": user, "can_manage": can_manage},
    )


@app.get("/group7-purchase", response_class=HTMLResponse)
async def group7_purchase_page(request: Request):
    """7조 버디 본인 주문 확인·사이즈 수정 페이지."""
    return templates.TemplateResponse("group7_purchase.html", {"request": request})


@app.get("/group7-purchase/manage", response_class=HTMLResponse)
async def group7_purchase_manager_page(request: Request):
    """7조 한국인 조원의 본인 버디 구매 관리 페이지."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login?goto=group7-purchase/manage", status_code=303)
    if not is_group7_member(user):
        return HTMLResponse("<h2>7조 한국인 조원만 이용할 수 있습니다.</h2>", status_code=403)
    return templates.TemplateResponse("group7_purchase_manager.html", {"request": request, "user": user})


@app.get("/group7-purchase/admin", response_class=HTMLResponse)
async def group7_purchase_admin_page(request: Request):
    """유한음 전용 7조 전체 구매 관리 페이지."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login?goto=group7-purchase/admin", status_code=303)
    if not is_group7_admin(user):
        return HTMLResponse("<h2>유한음 관리자만 이용할 수 있습니다.</h2>", status_code=403)
    return templates.TemplateResponse("group7_purchase_admin.html", {"request": request, "user": user})


# 헬스 체크
@app.get("/health")
async def health():
    return {"status": "ok", "version": "2.0.0"}


def _data_revision() -> str:
    """여러 worker와 예전 데이터 경로를 아울러 런타임 데이터 변경 지문을 계산한다."""
    roots = []
    for candidate in (Path(DATA_DIR), BASE_DIR.parent / "data", Path.cwd() / "data"):
        try:
            resolved = candidate.resolve()
        except OSError:
            resolved = candidate
        if resolved not in roots and resolved.exists():
            roots.append(resolved)

    fingerprint = hashlib.blake2b(digest_size=16)
    data_files = set()
    for root in roots:
        try:
            data_files.update(path.resolve() for path in root.rglob("*") if path.is_file())
        except OSError:
            continue
    for configured_file in FILES.values():
        if Path(configured_file).exists():
            data_files.add(Path(configured_file).resolve())
    try:
        data_files.update(path.resolve() for path in Path(DATA_ROOT).glob("*") if path.is_file())
    except OSError:
        pass

    for path in sorted(data_files):
        if path.name.endswith((".lock", ".tmp")):
            continue
        # Questionnaire touches are already synchronized inside the component.
        # Including them here would force a full-page reload after every vote.
        if path.name == "surveys.json" or "survey_backups" in path.parts:
            continue
        try:
            stat = path.stat()
            fingerprint.update(str(path).encode("utf-8", errors="ignore"))
            fingerprint.update(f":{stat.st_size}:{stat.st_mtime_ns}".encode("ascii"))
        except OSError:
            continue
    return fingerprint.hexdigest()


@app.get("/api/data-revision")
async def data_revision(request: Request):
    """열려 있는 화면들이 데이터 변경을 감지하기 위한 가벼운 조회 API."""
    if not get_current_user(request):
        return JSONResponse(status_code=401, content={"error": "로그인 필요"})
    revision = await asyncio.to_thread(_data_revision)
    return JSONResponse(
        content={"revision": revision},
        headers={"Cache-Control": "no-store, max-age=0"},
    )


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8502)
