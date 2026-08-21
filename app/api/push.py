"""
웹 푸시 알림 API
PWA 설치 시 알림 기능 지원
"""
import json
import os
from pathlib import Path
from datetime import datetime
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import JSONResponse
from pywebpush import webpush, WebPushException
from py_vapid import Vapid

from app.auth.dependencies import get_current_user
from app.config import DATA_DIR

router = APIRouter(prefix="/api/push", tags=["push"])

# VAPID 키 파일 경로
VAPID_DIR = Path(__file__).resolve().parent.parent.parent
VAPID_PRIVATE_KEY = VAPID_DIR / "vapid_private.pem"
VAPID_PUBLIC_KEY = VAPID_DIR / "vapid_public.pem"
VAPID_CLAIMS = {"sub": "mailto:kuba47calendar@gmail.com"}

# 구독 정보 저장 파일
SUBSCRIPTIONS_FILE = DATA_DIR / "push_subscriptions.json"


def _load_subscriptions() -> dict:
    """구독 정보 로드"""
    if SUBSCRIPTIONS_FILE.exists():
        try:
            with open(SUBSCRIPTIONS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            return {}
    return {}


def _save_subscriptions(data: dict):
    """구독 정보 저장"""
    SUBSCRIPTIONS_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(SUBSCRIPTIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_vapid_public_key() -> str:
    """VAPID 퍼블릭 키 반환 (urlsafe base64)"""
    import base64
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    
    vapid = Vapid.from_file(str(VAPID_PRIVATE_KEY))
    raw = vapid.public_key.public_bytes(
        encoding=Encoding.X962,
        format=PublicFormat.UncompressedPoint
    )
    return base64.urlsafe_b64encode(raw).decode("utf-8").rstrip("=")


@router.get("/vapid-key")
async def vapid_key():
    """VAPID 퍼블릭 키 반환"""
    try:
        key = get_vapid_public_key()
        return {"publicKey": key}
    except Exception as e:
        print(f"[PUSH] VAPID key error: {e}")
        raise HTTPException(status_code=500, detail="VAPID key unavailable")


@router.post("/subscribe")
async def subscribe(request: Request):
    """푸시 알림 구독 등록"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    
    body = await request.json()
    subscription = body.get("subscription")
    if not subscription or not subscription.get("endpoint"):
        raise HTTPException(status_code=400, detail="잘못된 구독 정보입니다.")
    
    subs = _load_subscriptions()
    user_key = user.name
    
    # 사용자의 구독 목록 (여러 기기 지원)
    if user_key not in subs:
        subs[user_key] = []
    
    # 중복 확인 (같은 endpoint면 업데이트)
    existing = False
    for i, s in enumerate(subs[user_key]):
        if s.get("endpoint") == subscription["endpoint"]:
            subs[user_key][i] = {
                "endpoint": subscription["endpoint"],
                "keys": subscription.get("keys", {}),
                "subscribed_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
            existing = True
            break
    
    if not existing:
        subs[user_key].append({
            "endpoint": subscription["endpoint"],
            "keys": subscription.get("keys", {}),
            "subscribed_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        })
    
    _save_subscriptions(subs)
    return {"success": True, "message": "알림이 등록되었습니다."}


@router.post("/unsubscribe")
async def unsubscribe(request: Request):
    """푸시 알림 구독 해제"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    
    body = await request.json()
    endpoint = body.get("endpoint", "")
    
    subs = _load_subscriptions()
    user_key = user.name
    
    if user_key in subs:
        subs[user_key] = [s for s in subs[user_key] if s.get("endpoint") != endpoint]
        if not subs[user_key]:
            del subs[user_key]
        _save_subscriptions(subs)
    
    return {"success": True, "message": "알림이 해제되었습니다."}


@router.get("/status")
async def push_status(request: Request):
    """현재 사용자의 알림 구독 상태 확인"""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="로그인이 필요합니다.")
    
    subs = _load_subscriptions()
    user_subs = subs.get(user.name, [])
    
    return {
        "subscribed": len(user_subs) > 0,
        "device_count": len(user_subs)
    }


def send_push_to_all(title: str, body: str, url: str = "/", exclude_user: str = None, target_users: list = None):
    """
    모든 구독자 또는 특정 사용자에게 푸시 알림 전송
    
    Args:
        title: 알림 제목
        body: 알림 내용
        url: 클릭 시 이동 URL
        exclude_user: 제외할 사용자 (보통 작성자)
        target_users: 특정 사용자만 대상 (None이면 전체)
    """
    subs = _load_subscriptions()
    
    payload = json.dumps({
        "title": title,
        "body": body,
        "url": url,
        "icon": "/static/icons/icon-192x192-v3.png",
        "badge": "/static/icons/icon-72x72-v3.png",
        "timestamp": datetime.now().isoformat()
    }, ensure_ascii=False)
    
    expired_endpoints = []
    sent_count = 0
    
    for user_name, user_subs in subs.items():
        # 작성자 제외
        if exclude_user and user_name == exclude_user:
            continue
        # 특정 대상만
        if target_users and user_name not in target_users:
            continue
        
        for sub_info in user_subs:
            subscription_info = {
                "endpoint": sub_info["endpoint"],
                "keys": sub_info.get("keys", {})
            }
            
            try:
                webpush(
                    subscription_info=subscription_info,
                    data=payload,
                    vapid_private_key=str(VAPID_PRIVATE_KEY),
                    vapid_claims=VAPID_CLAIMS
                )
                sent_count += 1
            except WebPushException as e:
                # 410 Gone = 구독 만료
                if "410" in str(e) or "404" in str(e):
                    expired_endpoints.append((user_name, sub_info["endpoint"]))
                else:
                    print(f"[PUSH] Error sending to {user_name}: {e}")
            except Exception as e:
                print(f"[PUSH] Unexpected error for {user_name}: {e}")
    
    # 만료된 구독 정리
    if expired_endpoints:
        subs = _load_subscriptions()
        for user_name, endpoint in expired_endpoints:
            if user_name in subs:
                subs[user_name] = [s for s in subs[user_name] if s.get("endpoint") != endpoint]
                if not subs[user_name]:
                    del subs[user_name]
        _save_subscriptions(subs)
    
    print(f"[PUSH] Sent {sent_count} notifications, {len(expired_endpoints)} expired removed")
    return sent_count
