"""
WebSocket 연결 관리자 - 드래프트 실시간 브로드캐스트
"""
import json
import asyncio
from typing import Dict, Set
from fastapi import WebSocket


class DraftConnectionManager:
    """드래프트 WebSocket 연결 관리"""
    
    def __init__(self):
        self.active_connections: Set[WebSocket] = set()
    
    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.add(websocket)
        print(f"[WS] 클라이언트 연결 (총 {len(self.active_connections)}명)")
    
    def disconnect(self, websocket: WebSocket):
        self.active_connections.discard(websocket)
        print(f"[WS] 클라이언트 해제 (총 {len(self.active_connections)}명)")
    
    async def broadcast(self, message: dict, exclude: WebSocket = None):
        """모든 연결된 클라이언트에 메시지 브로드캐스트 (발신자 제외 가능)"""
        dead = set()
        data = json.dumps(message, ensure_ascii=False)
        for ws in self.active_connections:
            if ws is exclude:
                continue
            try:
                await ws.send_text(data)
            except Exception:
                dead.add(ws)
        # 죽은 연결 정리
        for ws in dead:
            self.active_connections.discard(ws)
    
    async def send_personal(self, websocket: WebSocket, message: dict):
        """특정 클라이언트에 메시지 전송"""
        try:
            await websocket.send_text(json.dumps(message, ensure_ascii=False))
        except Exception:
            self.active_connections.discard(websocket)


# 싱글턴 인스턴스
draft_manager = DraftConnectionManager()
