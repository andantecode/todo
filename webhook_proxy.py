"""
새로운 웹훅 클라이언트 - RAG Server와 통신하는 경량화된 웹훅 처리기
기존 webhook_server.py의 역할을 RAG Server로 위임하고 단순한 프록시 역할만 수행
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import requests
from datetime import datetime
import time
import uvicorn
import os
from dotenv import load_dotenv

load_dotenv()

RAG_SERVER_URL = os.getenv("RAG_SERVER_URL", "http://localhost:8000")

class SpringWebhookPayload(BaseModel):
    event: str
    id: Optional[int] = None
    title: Optional[str] = None
    description: Optional[str] = None
    completed: Optional[bool] = None
    priority: Optional[str] = None
    createdAt: Optional[str] = None
    updatedAt: Optional[str] = None
    timestamp: Optional[int] = None  # 밀리초 타임스탬프

class WebhookResponse(BaseModel):
    success: bool
    message: str
    timestamp: str
    processing_time: Optional[float] = None

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

def check_rag_server_health() -> bool:
    try:
        res = requests.get(f"{RAG_SERVER_URL}/health", timeout=5)
        return res.status_code == 200
    except:
        return False

def forward_to_rag_server(payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        # 그대로 RAG 서버로 전달
        res = requests.post(
            f"{RAG_SERVER_URL}/webhook/todo-update",
            json=payload,
            timeout=30
        )
        if res.status_code == 200:
            return res.json()
        else:
            return {"success": False, "message": f"RAG Server error: {res.status_code}"}
    except Exception as e:
        return {"success": False, "message": f"RAG Server communication failed: {str(e)}"}

@app.post("/webhook/todo-update", response_model=WebhookResponse)
async def handle_todo_update_webhook(payload: SpringWebhookPayload):
    """Spring Boot에서 오는 TODO 업데이트 웹훅 처리"""
    start = time.time()
    try:
        print(f"[WebhookProxy] Received TODO update event: {payload.event}, todo id: {payload.id}")

        if not check_rag_server_health():
            return WebhookResponse(
                success=False,
                message="RAG Server not responding",
                timestamp=datetime.now().isoformat(),
                processing_time=time.time() - start,
            )

        # payload dict 그대로 RAG 서버에 전달
        result = forward_to_rag_server(payload.dict())

        return WebhookResponse(
            success=result.get("success", False),
            message=result.get("message", "TODO update processed successfully"),
            timestamp=result.get("timestamp", datetime.now().isoformat()),
            processing_time=time.time() - start,
        )
    except Exception as e:
        return WebhookResponse(
            success=False,
            message=f"TODO update webhook processing failed: {str(e)}",
            timestamp=datetime.now().isoformat(),
            processing_time=time.time() - start,
        )

@app.post("/webhook/todo", response_model=WebhookResponse)
async def handle_webhook(payload: SpringWebhookPayload):
    start = time.time()
    try:
        print(f"[WebhookProxy] Received event: {payload.event}, todo id: {payload.id}")

        if not check_rag_server_health():
            return WebhookResponse(
                success=False,
                message="RAG Server not responding",
                timestamp=datetime.now().isoformat(),
                processing_time=time.time() - start,
            )

        # payload dict 그대로 RAG 서버에 전달
        result = forward_to_rag_server(payload.dict())

        return WebhookResponse(
            success=result.get("success", False),
            message=result.get("message", "Processed successfully"),
            timestamp=result.get("timestamp", datetime.now().isoformat()),
            processing_time=time.time() - start,
        )
    except Exception as e:
        return WebhookResponse(
            success=False,
            message=f"Webhook processing failed: {str(e)}",
            timestamp=datetime.now().isoformat(),
            processing_time=time.time() - start,
        )

@app.post("/webhook/bulk-update")
async def handle_bulk_update():
    """전체 데이터 새로고침 요청"""
    start_time = time.time()
    
    try:
        print("[WebhookProxy] 전체 새로고침 요청 수신")
        
        # RAG 서버 상태 확인
        if not check_rag_server_health():
            return WebhookResponse(
                success=False,
                message="RAG Server가 응답하지 않습니다",
                timestamp=datetime.now().isoformat(),
                processing_time=time.time() - start_time
            )
        
        # 전체 새로고침 요청
        bulk_payload = {
            "action": "FULL_REFRESH",
            "timestamp": datetime.now().isoformat()
        }
        
        result = forward_to_rag_server(bulk_payload)
        
        processing_time = time.time() - start_time
        
        return WebhookResponse(
            success=result.get("success", False),
            message=result.get("message", "전체 새로고침 완료"),
            timestamp=result.get("timestamp", datetime.now().isoformat()),
            processing_time=processing_time
        )
    
    except Exception as e:
        print(f"[WebhookProxy] 전체 새로고침 중 오류: {e}")
        
        return WebhookResponse(
            success=False,
            message=f"전체 새로고침 실패: {str(e)}",
            timestamp=datetime.now().isoformat(),
            processing_time=time.time() - start_time
        )

@app.get("/health")
async def health_check():
    """헬스 체크"""
    rag_server_healthy = check_rag_server_health()
    
    return {
        "status": "healthy" if rag_server_healthy else "degraded",
        "rag_server": "healthy" if rag_server_healthy else "unhealthy",
        "timestamp": datetime.now().isoformat(),
        "service": "TODO Webhook Proxy"
    }

@app.get("/")
async def root():
    """루트 엔드포인트"""
    return {
        "message": "TODO Webhook Proxy Server",
        "version": "2.0.0",
        "rag_server_url": RAG_SERVER_URL,
        "docs": "/docs",
        "health": "/health"
    }

@app.get("/status")
async def get_status():
    """상세 상태 정보"""
    rag_healthy = check_rag_server_health()
    
    return {
        "proxy_status": "running",
        "rag_server": {
            "url": RAG_SERVER_URL,
            "status": "healthy" if rag_healthy else "unhealthy"
        },
        "endpoints": {
            "webhook": "/webhook/todo",
            "bulk_update": "/webhook/bulk-update",
            "health": "/health",
            "status": "/status"
        },
        "timestamp": datetime.now().isoformat()
    }

# 서버 실행 함수
def run_webhook_proxy(host: str = "0.0.0.0", port: int = 5000, reload: bool = False):
    """웹훅 프록시 서버 실행"""
    print(f"[WebhookProxy] 서버 시작: http://{host}:{port}")
    print(f"[WebhookProxy] RAG Server: {RAG_SERVER_URL}")
    uvicorn.run(
        "webhook_proxy:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info"
    )

if __name__ == "__main__":
    run_webhook_proxy(port=5000, reload=True)
