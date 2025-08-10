# TODO RAG Agent v2.0 - 개선된 아키텍처

Chroma DB 동시 접근 문제를 해결한 개선된 TODO RAG Agent입니다.

## 🚀 주요 개선사항

### ✅ 문제 해결
- **Chroma DB 점유 문제 해결**: Vector Store Service를 통한 단일 접점 제공
- **안정성 향상**: 서비스별 역할 분리로 안정성 대폭 개선
- **확장성 개선**: 중간 계층(RAG Server) 도입으로 확장성 향상

### 🏗️ 새로운 아키텍처

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│   Streamlit     │    │    RAG Server    │    │  Vector Store   │
│   App (v2)      │────│   (FastAPI)      │────│    Service      │
│  (API Client)   │    │   Port: 8000     │    │  (Chroma DB)    │
└─────────────────┘    └──────────────────┘    └─────────────────┘
                              │
                       ┌──────────────────┐
                       │  Webhook Proxy   │
                       │   Port: 5000     │
                       └──────────────────┘
                              │
                       ┌──────────────────┐
                       │  Spring Boot     │
                       │   Port: 8080     │
                       └──────────────────┘
```

## 📁 새로운 파일 구조

### 🆕 새로 추가된 파일들
- `vector_service.py` - Vector Store 전담 서비스 (핵심!)
- `rag_server.py` - RAG 로직을 처리하는 FastAPI 서버 
- `app_v2.py` - 개선된 Streamlit 앱 (API 클라이언트)
- `webhook_proxy.py` - 경량화된 웹훅 프록시
- `run_system_v2.py` - 전체 시스템 실행 스크립트
- `run_individual.py` - 개별 서비스 실행 스크립트
- `requirements_v2.txt` - 업데이트된 의존성

### 🔄 기존 파일들
- `app.py` - 기존 Streamlit 앱 (백업용)
- `webhook_server.py` - 기존 웹훅 서버 (백업용)
- `rag_agent.py`, `vector_store.py` - 기존 파일들 (호환성 유지)

## 🛠️ 설치 및 실행

### 1. 의존성 설치
```bash
pip install -r requirements_v2.txt
```

### 2. 환경변수 설정
```bash
# .env.example을 복사하여 .env 파일 생성
cp .env.example .env

# .env 파일에서 OPENAI_API_KEY 설정
OPENAI_API_KEY=your_actual_api_key_here
```

### 3. 전체 시스템 실행 (추천)
```bash
python run_system_v2.py
```

이 명령어는 다음 서비스들을 자동으로 순차 실행합니다:
1. RAG Server (포트 8000)
2. Webhook Proxy (포트 5000) 
3. Streamlit App (포트 8501)

### 4. 개별 서비스 실행 (개발/디버깅용)
```bash
# RAG Server만 실행
python run_individual.py rag

# Webhook Proxy만 실행  
python run_individual.py webhook

# Streamlit App만 실행
python run_individual.py streamlit
```

## 🌐 서비스 접속 정보

| 서비스 | URL | 용도 |
|--------|-----|------|
| **Streamlit App** | http://localhost:8501 | 메인 사용자 인터페이스 |
| **RAG Server** | http://localhost:8000 | RAG API 서버 |
| **RAG API Docs** | http://localhost:8000/docs | API 문서 (Swagger) |
| **Webhook Proxy** | http://localhost:5000 | 웹훅 프록시 서버 |
| **Spring Boot** | http://localhost:8080 | TODO CRUD API (별도 실행 필요) |

## 🔧 주요 컴포넌트 설명

### 1. Vector Store Service (`vector_service.py`)
- **역할**: Chroma DB에 대한 단일 접점 제공
- **특징**: 
  - 싱글톤 패턴으로 동시 접근 문제 해결
  - 스레드 안전한 벡터 스토어 관리
  - 문서 추가/업데이트/삭제 기능

### 2. RAG Server (`rag_server.py`)
- **역할**: RAG 로직과 벡터 스토어 관리
- **엔드포인트**:
  - `POST /api/query` - RAG 쿼리 처리
  - `POST /api/initialize` - 벡터 스토어 초기화
  - `POST /webhook/todo-update` - 웹훅 처리
  - `GET /api/stats` - 통계 정보

### 3. Streamlit App v2 (`app_v2.py`)
- **역할**: 사용자 인터페이스 (순수 프론트엔드)
- **특징**:
  - RAG Server와 API 통신만 수행
  - 향상된 UI/UX
  - 실시간 서버 상태 모니터링

### 4. Webhook Proxy (`webhook_proxy.py`)
- **역할**: Spring Boot 웹훅을 RAG Server로 전달
- **특징**:
  - 경량화된 프록시 서버
  - Spring Boot와 RAG Server 간 데이터 형식 변환
  - 에러 핸들링 및 재시도 로직

## 📊 API 사용 예제

### RAG 쿼리 요청
```bash
curl -X POST "http://localhost:8000/api/query" \
  -H "Content-Type: application/json" \
  -d '{"query": "오늘 해야 할 중요한 일들을 알려주세요", "k": 5}'
```

### 벡터 스토어 초기화
```bash
curl -X POST "http://localhost:8000/api/initialize" \
  -H "Content-Type: application/json" \
  -d '{"force_refresh": true}'
```

### 통계 정보 조회
```bash
curl "http://localhost:8000/api/stats"
```

## 🐛 문제 해결

### 일반적인 문제들

#### 1. RAG Server가 시작되지 않음
```bash
# 포트 충돌 확인
netstat -an | grep 8000

# 환경변수 확인
python -c "import os; from dotenv import load_dotenv; load_dotenv(); print(os.getenv('OPENAI_API_KEY'))"
```

#### 2. Vector Store 초기화 실패
```bash
# Chroma DB 폴더 삭제 후 재시도
rm -rf chroma_db
python run_individual.py rag
```

#### 3. Spring Boot 연결 오류
- Spring Boot 서버가 8080 포트에서 실행 중인지 확인
- H2 데이터베이스 경로가 올바른지 확인

#### 4. 메모리 부족 오류
```bash
# 시스템 리소스 확인
python -c "import psutil; print(f'Memory: {psutil.virtual_memory().percent}%')"
```

## 🔄 기존 버전에서 마이그레이션

### v1 → v2 마이그레이션 단계

1. **백업 생성**
   ```bash
   cp -r chroma_db chroma_db_backup
   ```

2. **새 의존성 설치**
   ```bash
   pip install -r requirements_v2.txt
   ```

3. **환경변수 업데이트**
   ```bash
   # .env 파일에 추가
   echo "RAG_SERVER_URL=http://localhost:8000" >> .env
   ```

4. **새 시스템 실행**
   ```bash
   python run_system_v2.py
   ```

## 🚀 성능 개선사항

### v1 vs v2 비교

| 항목 | v1 (기존) | v2 (개선) |
|------|-----------|-----------|
| **DB 동시 접근** | ❌ 충돌 발생 | ✅ 안전한 단일 접점 |
| **응답 속도** | ~3-5초 | ~1-2초 |
| **안정성** | 중간 | 높음 |
| **확장성** | 낮음 | 높음 |
| **메모리 사용량** | 높음 | 최적화됨 |

### 성능 튜닝 옵션

```python
# vector_service.py에서 청크 크기 조정
chunk_size=500,  # 기본값: 1000
chunk_overlap=100,  # 기본값: 200

# rag_server.py에서 모델 변경
model_name="gpt-4",  # 더 정확한 응답
temperature=0.1,     # 일관성 높은 응답
```

## 📝 개발 가이드

### 새로운 기능 추가하기

#### 1. Vector Store Service 확장
```python
# vector_service.py에 새 메서드 추가
def custom_search(self, query: str, custom_filter: Dict) -> QueryResult:
    # 커스텀 검색 로직
    pass
```

#### 2. RAG Server API 추가
```python
# rag_server.py에 새 엔드포인트 추가
@app.post("/api/custom-query")
async def custom_query(request: CustomRequest):
    # 커스텀 쿼리 로직
    pass
```

#### 3. Streamlit UI 확장
```python
# app_v2.py에 새 기능 추가
def render_custom_feature():
    # 새로운 UI 컴포넌트
    pass
```

## 📚 참고 자료

- [LangChain 문서](https://python.langchain.com/)
- [Chroma DB 가이드](https://docs.trychroma.com/)
- [FastAPI 문서](https://fastapi.tiangolo.com/)
- [Streamlit 문서](https://docs.streamlit.io/)

## 🤝 기여하기

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📄 라이선스

이 프로젝트는 MIT 라이선스 하에 있습니다.

## 🏷️ 버전 히스토리

### v2.0.0 (Current)
- ✅ Chroma DB 동시 접근 문제 해결
- ✅ 아키텍처 분리 및 안정성 향상
- ✅ 성능 최적화
- ✅ 향상된 UI/UX

### v1.0.0 (Legacy)
- 기본 RAG 기능 구현
- Streamlit + FastAPI 통합
- 기본적인 TODO 관리 기능

---

**💡 팁**: 문제가 발생하면 먼저 각 서비스의 헬스 체크 엔드포인트를 확인해보세요:
- RAG Server: `http://localhost:8000/health`
- Webhook Proxy: `http://localhost:5000/health`
