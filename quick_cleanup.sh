#!/bin/bash
# TODO RAG Agent 빠른 정리 스크립트 (Linux/Mac)

echo "============================================================"
echo "💥 TODO RAG Agent - 빠른 프로세스 정리"
echo "============================================================"
echo

echo "🔍 관련 프로세스 종료 중..."

# RAG 관련 프로세스 종료
pkill -f "rag_server.py" 2>/dev/null && echo "  💥 rag_server.py 종료됨"
pkill -f "webhook_proxy.py" 2>/dev/null && echo "  💥 webhook_proxy.py 종료됨"  
pkill -f "app_v2.py" 2>/dev/null && echo "  💥 app_v2.py 종료됨"
pkill -f "streamlit.*app_v2.py" 2>/dev/null && echo "  💥 streamlit 종료됨"
pkill -f "uvicorn" 2>/dev/null && echo "  💥 uvicorn 종료됨"

# 포트 기반으로 프로세스 종료
for PORT in 8000 8501 5000; do
    PID=$(lsof -ti:$PORT 2>/dev/null)
    if [ ! -z "$PID" ]; then
        echo "  💥 포트 $PORT 프로세스 종료: PID $PID"
        kill -9 $PID 2>/dev/null
    fi
done

echo
echo "🧹 파일 핸들 정리 중..."
sleep 3

# ChromaDB 관련 프로세스 정리
pkill -f "chroma" 2>/dev/null
pkill -f "sqlite" 2>/dev/null

echo
echo "✅ 빠른 정리 완료!"
echo
echo "📝 참고:"
echo "  - 더 완전한 정리를 원하면: python force_cleanup.py"
echo "  - 시스템 재시작: python run_system_v2.py"
echo
echo "============================================================"
