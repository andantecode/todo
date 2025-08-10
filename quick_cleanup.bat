@echo off
REM TODO RAG Agent 빠른 정리 배치 파일 (Windows)

echo ============================================================
echo 💥 TODO RAG Agent - 빠른 프로세스 정리
echo ============================================================
echo.

echo 🔍 관련 프로세스 종료 중...

REM Python 프로세스 중 RAG 관련 프로세스 강제 종료
taskkill /F /IM python.exe /FI "WINDOWTITLE eq *rag*" 2>nul
taskkill /F /IM python.exe /FI "WINDOWTITLE eq *streamlit*" 2>nul
taskkill /F /IM python.exe /FI "WINDOWTITLE eq *uvicorn*" 2>nul

REM 포트 기반으로 프로세스 찾아서 종료
for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8000') do (
    echo   💥 포트 8000 프로세스 종료: PID %%a
    taskkill /F /PID %%a 2>nul
)

for /f "tokens=5" %%a in ('netstat -ano ^| findstr :8501') do (
    echo   💥 포트 8501 프로세스 종료: PID %%a
    taskkill /F /PID %%a 2>nul
)

for /f "tokens=5" %%a in ('netstat -ano ^| findstr :5000') do (
    echo   💥 포트 5000 프로세스 종료: PID %%a
    taskkill /F /PID %%a 2>nul
)

echo.
echo 🧹 파일 핸들 정리 중...
timeout /t 3 /nobreak >nul

echo.
echo ✅ 빠른 정리 완료!
echo.
echo 📝 참고:
echo   - 더 완전한 정리를 원하면: python force_cleanup.py
echo   - 시스템 재시작: python run_system_v2.py
echo.
echo ============================================================

pause
