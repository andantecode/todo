# UTF-8 인코딩으로 RAG 서버 실행하는 배치 파일

@echo off
echo UTF-8 인코딩으로 RAG 서버를 시작합니다...

:: UTF-8 인코딩 환경변수 설정
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
chcp 65001

:: RAG 서버 실행
python rag_server.py

pause
