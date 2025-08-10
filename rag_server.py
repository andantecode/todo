# -*- coding: utf-8 -*-
"""
FastAPI RAG Server - RAG 로직과 웹훅 처리를 담당하는 중간 계층
Vector Store Service를 통해 안전하게 벡터 DB에 접근
"""

import os
import sys
import asyncio
from datetime import datetime
from typing import List, Dict, Any, Optional
from contextlib import asynccontextmanager
import re

# UTF-8 인코딩 설정 (한국어 Windows 환경 대응)
if sys.platform == 'win32':
    import io
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding='utf-8')

from fastapi import FastAPI, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
from dotenv import load_dotenv

from langchain_openai import ChatOpenAI
from langchain.chains import RetrievalQA
from langchain.prompts import PromptTemplate

from vector_service import get_vector_service, VectorStoreService, QueryResult
from h2_data_extractor import H2DatabaseExtractor

# 환경변수 로드
load_dotenv()

# TODO 프롬프트 템플릿 클래스
class TodoPromptTemplate:
    """TODO 관리 전용 프롬프트 템플릿"""
    
    @staticmethod
    def format_datetime(datetime_str):
        """날짜시간을 한국어 형태로 파싱"""
        try:
            # ISO 형식 파싱 (2025-01-15T14:30:00 형태)
            dt = datetime.fromisoformat(datetime_str.replace('Z', '+00:00'))
            
            # 년-월-일, 시간 형태로 변환
            date_part = dt.strftime("%Y-%m-%d")
            hour = dt.hour
            minute = dt.minute
            
            # 시간을 한국어로 변환
            if hour == 0:
                time_part = f"자정 {minute}분" if minute > 0 else "자정"
            elif hour < 12:
                if hour == 1:
                    time_part = f"새벽 1시 {minute}분" if minute > 0 else "새벽 1시"
                elif hour <= 6:
                    time_part = f"새벽 {hour}시 {minute}분" if minute > 0 else f"새벽 {hour}시"
                else:
                    time_part = f"오전 {hour}시 {minute}분" if minute > 0 else f"오전 {hour}시"
            elif hour == 12:
                time_part = f"낮 12시 {minute}분" if minute > 0 else "낮 12시"
            else:
                display_hour = hour - 12
                if hour >= 18:
                    time_part = f"저녁 {display_hour}시 {minute}분" if minute > 0 else f"저녁 {display_hour}시"
                else:
                    time_part = f"오후 {display_hour}시 {minute}분" if minute > 0 else f"오후 {display_hour}시"
            
            return f"{date_part}, {time_part}"
        except:
            return datetime_str

    @staticmethod
    def format_priority(priority):
        """우선순위를 이모지와 함께 포맷팅"""
        priority_map = {
            'HIGH': '높음',
            'MEDIUM': '보통', 
            'LOW': '낮음'
        }
        return priority_map.get(priority, priority)

    @staticmethod
    def format_status(completed):
        """완료 상태를 이모지와 함께 포맷팅"""
        return "완료됨" if completed else "진행중"

    @classmethod
    def format_todo_metadata(cls, todo_data):
        """TODO 메타데이터를 일관된 순서로 포맷팅 (이모지 제거)"""
        if isinstance(todo_data, dict):
            # 순서 보장: ID → 제목 → 설명 → 상태 → 우선순위 → 생성일 → 수정일
            formatted = []
            
            # 1. ID
            if 'id' in todo_data:
                formatted.append(f"ID: {todo_data['id']}")
            
            # 2. 제목 (필수)
            if 'title' in todo_data:
                formatted.append(f"제목: {todo_data['title']}")
            
            # 3. 설명
            if 'description' in todo_data and todo_data['description']:
                formatted.append(f"설명: {todo_data['description']}")
            
            # 4. 완료 상태 (필수)
            if 'completed' in todo_data:
                status = "완료됨" if todo_data['completed'] else "진행중"
                formatted.append(f"상태: {status}")
            
            # 5. 우선순위 (필수)
            if 'priority' in todo_data:
                priority_text = {
                    'HIGH': '높음',
                    'MEDIUM': '보통', 
                    'LOW': '낮음'
                }.get(todo_data['priority'], todo_data['priority'])
                formatted.append(f"우선순위: {priority_text}")
            
            # 6. 생성일
            if 'createdAt' in todo_data:
                created_time = cls.format_datetime(todo_data['createdAt'])
                formatted.append(f"생성일: {created_time}")
            elif 'created_at' in todo_data:
                created_time = cls.format_datetime(todo_data['created_at'])
                formatted.append(f"생성일: {created_time}")
            
            # 7. 수정일
            if 'updatedAt' in todo_data:
                updated_time = cls.format_datetime(todo_data['updatedAt'])
                formatted.append(f"수정일: {updated_time}")
            elif 'updated_at' in todo_data:
                updated_time = cls.format_datetime(todo_data['updated_at'])
                formatted.append(f"수정일: {updated_time}")
            
            return "\n".join(formatted)
        
        return str(todo_data)

    @classmethod
    def create_context(cls, todos_data, retrieved_docs=None):
        """TODO 리스트를 컨텍스트로 변환"""
        if not todos_data:
            return "현재 등록된 TODO가 없습니다."
        
        context_parts = []
        context_parts.append(f"=== 전체 TODO 현황 (총 {len(todos_data)}개) ===\n")
        
        for i, todo in enumerate(todos_data, 1):
            context_parts.append(f"【 TODO #{i} 】")
            context_parts.append(cls.format_todo_metadata(todo))
            context_parts.append("")  # 빈 줄로 구분
        
        return "\n".join(context_parts)

    @classmethod
    def create_rag_prompt(cls, current_time=None):
        """RAG용 프롬프트 템플릿 생성 - 강제 템플릿 적용"""
        
        if current_time is None:
            current_time = datetime.now()
        
        current_time_str = cls.format_datetime(current_time.isoformat())
        
        template = f"""당신은 TODO 관리 전문 AI 어시스턴트입니다.

사용자의 TODO 데이터를 분석하여 정확하고 도움이 되는 답변을 제공합니다.

**현재 시간**: {current_time_str}

**컨텍스트 정보**:
{{context}}

**사용자 질문**: 
{{question}}

**!!!매우 중요!!!: 아래 형식을 정확히 따라 답변해야 합니다. 다른 형식은 절대 사용하지 마세요.**

**강제 답변 템플릿**:
반드시 다음 형식으로만 답변하세요:

---
1. [할 일에 대한 요약 설명] \n
제목: [TODO의 제목] \n
상태: [완료됨/진행중] \n
우선순위: [높음/보통/낮음] \n
생성일: [생성된 날짜] \n
내용: [TODO의 설명 또는 "설명 없음"] \n
---
2. [할 일에 대한 요약 설명] \n
제목: [TODO의 제목] \n
상태: [완료됨/진행중] \n
우선순위: [높음/보통/낮음] \n
생성일: [생성된 날짜] \n
내용: [TODO의 설명 또는 "설명 없음"] \n
---
전반적인 요약: [관련된 할 일들에 대한 전체적인 요약을 한 두 문장으로]


**답변 예시**:

---
1. Spring Boot 프로젝트를 만들어야 합니다. \n
제목: Spring Boot 프로젝트 생성 \n
상태: 진행중 \n
우선순위: 높음 \n
생성일: 2025-05-10, 오후 3시 15분 \n
내용: TODO 서버 구현을 위한 Spring Boot 프로젝트 생성 및 환경 설정 \n
---

TODO 서버를 만들기 위해 프로젝트 생성 및 환경 설정은 완료해야 합니다. 우선순위가 매우 높으니 먼저 처리해야 할 거에요!



지금 위의 정확한 형식으로 답변하세요:"""

        return PromptTemplate(
            template=template,
            input_variables=["context", "question"]
        )

# Pydantic 모델들
class QueryRequest(BaseModel):
    query: str
    k: Optional[int] = 5
    filter_dict: Optional[Dict[str, Any]] = None

class QueryResponse(BaseModel):
    response: str
    relevant_documents: List[str]
    metadata: List[Dict[str, Any]]
    total_docs: int
    processing_time: float

class WebhookData(BaseModel):
    event: str  # "todo.created", "todo.updated", "todo.deleted", "todo.bulk_sync"
    id: Optional[int] = None  # todo id
    todoId: Optional[int] = None  # 대체 필드 (Spring Boot에서 사용)
    title: Optional[str] = None
    description: Optional[str] = None
    completed: Optional[bool] = None
    priority: Optional[str] = None
    createdAt: Optional[str] = None
    updatedAt: Optional[str] = None
    timestamp: Optional[int] = None  # 밀리초 timestamp
    
    @property
    def todo_id(self) -> Optional[int]:
        """유니파이드 TODO ID 반환"""
        return self.id or self.todoId

class InitializeRequest(BaseModel):
    force_refresh: Optional[bool] = False

class StatsResponse(BaseModel):
    stats: Dict[str, Any]
    is_initialized: bool

# RAG Server 클래스
class RAGServer:
    """RAG 기능을 제공하는 서버 클래스"""
    
    def __init__(self):
        self.openai_api_key = os.getenv("OPENAI_API_KEY")
        self.h2_db_path = os.getenv("H2_DB_PATH", "../todo-server/data/todo")
        
        if not self.openai_api_key:
            raise ValueError("OPENAI_API_KEY 환경변수가 설정되지 않았습니다")
        
        # Vector Store Service 초기화
        self.vector_service = get_vector_service(
            openai_api_key=self.openai_api_key,
            persist_directory="./chroma_db"
        )
        
        # LLM 초기화
        self.llm = ChatOpenAI(
            openai_api_key=self.openai_api_key,
            model_name="gpt-3.5-turbo",
            temperature=0.1
        )
        
        # H2 데이터 추출기
        self.data_extractor = H2DatabaseExtractor(self.h2_db_path)
        
        # 새로운 프롬프트 템플릿 사용
        self.prompt_template = TodoPromptTemplate()
        self.rag_prompt = self.prompt_template.create_rag_prompt()
        
        print("[RAGServer] 초기화 완료")
    
    async def initialize_vectorstore(self, force_refresh: bool = False) -> bool:
        """벡터 스토어 초기화"""
        try:
            if self.vector_service.is_initialized() and not force_refresh:
                print("[RAGServer] 벡터 스토어가 이미 초기화되어 있습니다")
                return True
            
            print("[RAGServer] 벡터 스토어 초기화 중...")
            
            todos_data = self.data_extractor.extract_todos()
            
            if not todos_data:
                print("[RAGServer] TODO 데이터가 없습니다")
                return False
            
            documents = []
            for todo in todos_data:
                # 새로운 포맷을 사용하여 문서 생성
                formatted_content = self.prompt_template.format_todo_metadata(todo)
                documents.append(formatted_content)
            
            success = self.vector_service.create_vectorstore(documents, todos_data)
            
            if success:
                print(f"[RAGServer] 벡터 스토어 초기화 완료 ({len(documents)}개 TODO)")
            else:
                print("[RAGServer] 벡터 스토어 초기화 실패")
            
            return success
            
        except Exception as e:
            print(f"[RAGServer] 벡터 스토어 초기화 중 오류: {e}")
            return False
    
    async def process_query(self, query: str, k: int = 5, filter_dict: Optional[Dict] = None) -> QueryResponse:
        """RAG 쿼리 처리"""
        start_time = datetime.now()
        
        try:
            print(f"[RAGServer] 쿼리 처리 중: '{query}'")
            
            if not self.vector_service.is_initialized():
                await self.initialize_vectorstore()
            
            search_result = self.vector_service.similarity_search(
                query=query,
                k=k,
                filter_dict=filter_dict
            )
            
            if not search_result.documents:
                return QueryResponse(
                    response="관련된 TODO 데이터를 찾을 수 없습니다. 먼저 TODO 데이터를 추가해주세요.",
                    relevant_documents=[],
                    metadata=[],
                    total_docs=search_result.total_docs,
                    processing_time=(datetime.now() - start_time).total_seconds()
                )
            
            # 검색된 문서들의 메타데이터를 가져와서 컨텍스트 생성
            todos_metadata = []
            for metadata in search_result.metadatas:
                if metadata:  # 메타데이터가 있는 경우
                    todos_metadata.append(metadata)
            
            # 새로운 컨텍스트 생성 방식 사용
            if todos_metadata:
                context = self.prompt_template.create_context(todos_metadata)
            else:
                # 메타데이터가 없으면 검색된 문서 내용을 사용
                context = "\n\n".join(search_result.documents)
            
            print(f"[RAGServer] 생성된 컨텍스트 길이: {len(context)} 문자")
            print(f"[RAGServer] 컨텍스트 미리보기: {context[:200]}...")
            
            # 현재 시간을 고려한 프롬프트 생성
            prompt_template = self.prompt_template.create_rag_prompt(datetime.now())
            
            # 프롬프트 디버깅 출력
            final_prompt = prompt_template.format(context=context, question=query)
            print(f"[RAGServer] 최종 프롬프트 길이: {len(final_prompt)} 문자")
            print(f"[RAGServer] 프롬프트 미리보기:\n{final_prompt[:500]}...")
            
            # LLM에 직접 전달
            response = self.llm.invoke(final_prompt).content
            
            processing_time = (datetime.now() - start_time).total_seconds()
            
            print(f"[RAGServer] 쿼리 처리 완료 (소요시간: {processing_time:.2f}초)")
            print(f"[RAGServer] AI 응답 미리보기: {response[:200]}...")
            
            return QueryResponse(
                response=response,
                relevant_documents=search_result.documents,
                metadata=search_result.metadatas,
                total_docs=search_result.total_docs,
                processing_time=processing_time
            )
            
        except Exception as e:
            print(f"[RAGServer] 쿼리 처리 중 오류: {e}")
            import traceback
            print(f"[RAGServer] 에러 상세: {traceback.format_exc()}")
            processing_time = (datetime.now() - start_time).total_seconds()
            
            return QueryResponse(
                response=f"쿼리 처리 중 오류가 발생했습니다: {str(e)}",
                relevant_documents=[],
                metadata=[],
                total_docs=0,
                processing_time=processing_time
            )
    
    async def handle_webhook(self, data: WebhookData) -> bool:
        """웹훅 데이터 처리"""
        try:
            print(f"[RAGServer] 웹훅 처리 중: {data.action}")
            
            if data.action == "FULL_REFRESH":
                return await self.initialize_vectorstore(force_refresh=True)
            
            todos_data = self.data_extractor.extract_todos()
            
            if data.action == "CREATE":
                if data.todo_id:
                    new_todos = [todo for todo in todos_data if todo.get('id') == data.todo_id]
                    if new_todos:
                        documents = []
                        for todo in new_todos:
                            formatted_content = self.prompt_template.format_todo_metadata(todo)
                            documents.append(formatted_content)
                        
                        return self.vector_service.add_documents(documents, new_todos)
            
            elif data.action == "UPDATE":
                if data.todo_id:
                    updated_todos = [todo for todo in todos_data if todo.get('id') == data.todo_id]
                    if updated_todos:
                        documents = []
                        for todo in updated_todos:
                            doc_text = f"""
제목: {todo.get('title', '')}
설명: {todo.get('description', '')}
완료여부: {'완료' if todo.get('completed', False) else '미완료'}
우선순위: {todo.get('priority', 'MEDIUM')}
생성일: {todo.get('createdAt', todo.get('created_at', ''))}
수정일: {todo.get('updatedAt', todo.get('updated_at', ''))}
ID: {todo.get('id')}
"""
                            documents.append(doc_text.strip())
                        
                        return self.vector_service.update_documents([data.todo_id], documents, updated_todos)
            
            elif data.action == "DELETE":
                if data.todo_id:
                    return self.vector_service.delete_documents([data.todo_id])
                elif data.todo_ids:
                    return self.vector_service.delete_documents(data.todo_ids)
            
            return False
            
        except Exception as e:
            print(f"[RAGServer] 웹훅 처리 중 오류: {e}")
            return False



# FastAPI 애플리케이션 생성
@asynccontextmanager
async def lifespan(app: FastAPI):
    """애플리케이션 생명주기 관리"""
    print("[RAGServer] 애플리케이션 시작")
    
    # 서버 초기화
    app.state.rag_server = RAGServer()
    
    yield
    
    # 정리 작업
    print("[RAGServer] 애플리케이션 종료 중...")
    try:
        if hasattr(app.state, 'rag_server') and app.state.rag_server:
            # VectorService 정리
            if hasattr(app.state.rag_server, 'vector_service'):
                app.state.rag_server.vector_service.cleanup()
            print("[RAGServer] 리소스 정리 완료")
    except Exception as e:
        print(f"[RAGServer] 정리 중 오류: {e}")
    
    print("[RAGServer] 애플리케이션 종료")

# FastAPI 앱 생성
app = FastAPI(
    title="TODO RAG Server",
    description="RAG 기반 TODO 관리를 위한 중간 서버",
    version="1.0.0",
    lifespan=lifespan
)

# CORS 미들웨어 추가
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 웹훅 처리 헬퍼 함수들
def map_spring_event_to_action(spring_event: str) -> str:
    """Spring Boot 이벤트를 RAG 액션으로 매핑"""
    mapping = {
        "todo.created": "CREATE",
        "todo.updated": "UPDATE", 
        "todo.deleted": "DELETE",
        "todo.bulk_sync": "FULL_REFRESH"
    }
    return mapping.get(spring_event, "UNKNOWN")

async def process_webhook_immediately(action: str, data: WebhookData) -> bool:
    """웹훅을 즉시 동기식으로 처리"""
    try:
        print(f"[RAGServer] 웹훅 액션 시작: {action} - TODO ID: {data.todo_id}")
        
        if action == "FULL_REFRESH":
            result = await app.state.rag_server.initialize_vectorstore(force_refresh=True)
            print(f"[RAGServer] 전체 새로고침 결과: {result}")
            return result
        
        # CREATE 액션: 웹훅 데이터를 직접 사용 (타이밍 이슈 해결)
        if action == "CREATE" and data.todo_id and data.title:
            print(f"[RAGServer] 웹훅 데이터를 직접 사용: {data.title}")
            
            # 웹훅 데이터로 TODO 객체 생성
            new_todo = {
                'id': data.todo_id,
                'title': data.title or '',
                'description': data.description or '',
                'completed': data.completed or False,
                'priority': data.priority or 'MEDIUM',
                'createdAt': data.createdAt or '',
                'updatedAt': data.updatedAt or ''
            }
            
            documents = []
            formatted_content = app.state.rag_server.prompt_template.format_todo_metadata(new_todo)
            documents.append(formatted_content)
            print(f"[RAGServer] 직접 문서 생성: {new_todo.get('title', '')[:30]}...")
            
            result = app.state.rag_server.vector_service.add_documents(documents, [new_todo])
            print(f"[RAGServer] 벡터 DB 추가 결과 (직접): {result}")
            return result
        
        # UPDATE/DELETE 액션: Spring Boot API에서 데이터 가져오기
        print(f"[RAGServer] Spring Boot에서 데이터 가져오는 중... ({action})")
        todos_data = app.state.rag_server.data_extractor.extract_todos()
        print(f"[RAGServer] 추출된 TODO 데이터: {len(todos_data)}개")
        
        if not todos_data:
            print(f"[RAGServer] TODO 데이터가 비어있음 - 액션 건너뛰")
            return False
        
        if action == "UPDATE":
            if data.todo_id:
                updated_todos = [todo for todo in todos_data if todo.get('id') == data.todo_id]
                print(f"[RAGServer] UPDATE - 찾은 TODO: {len(updated_todos)}개 (ID: {data.todo_id})")
                
                if updated_todos:
                    documents = []
                    for todo in updated_todos:
                        formatted_content = self.prompt_template.format_todo_metadata(todo)
                        documents.append(formatted_content)
                    
                    result = app.state.rag_server.vector_service.update_documents([data.todo_id], documents, updated_todos)
                    print(f"[RAGServer] 벡터 DB 업데이트 결과: {result}")
                    return result
                else:
                    print(f"[RAGServer] ID {data.todo_id}에 해당하는 TODO를 찾을 수 없음")
                    return False
            else:
                print(f"[RAGServer] UPDATE 액션에 TODO ID가 없음")
                return False
        
        elif action == "DELETE":
            if data.todo_id:
                result = app.state.rag_server.vector_service.delete_documents([data.todo_id])
                print(f"[RAGServer] 벡터 DB 삭제 결과: {result}")
                return result
            else:
                print(f"[RAGServer] DELETE 액션에 TODO ID가 없음")
                return False
        
        print(f"[RAGServer] 알 수 없는 액션: {action}")
        return False
        
    except Exception as e:
        print(f"[RAGServer] 웹훅 즉시 처리 중 오류: {e}")
        import traceback
        print(f"[RAGServer] 에러 상세: {traceback.format_exc()}")
        return False

@app.post("/initialize", response_model=dict)
async def initialize_vectorstore_simple(request: InitializeRequest):
    """벡터 스토어 초기화 (간단한 경로)"""
    try:
        success = await app.state.rag_server.initialize_vectorstore(request.force_refresh)
        
        return {
            "success": success,
            "message": "벡터 스토어 초기화 완료" if success else "벡터 스토어 초기화 실패",
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"초기화 중 오류: {str(e)}")

@app.post("/api/initialize", response_model=dict)
async def initialize_vectorstore(request: InitializeRequest):
    """벡터 스토어 초기화"""
    try:
        success = await app.state.rag_server.initialize_vectorstore(request.force_refresh)
        
        return {
            "success": success,
            "message": "벡터 스토어 초기화 완료" if success else "벡터 스토어 초기화 실패",
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"초기화 중 오류: {str(e)}")

@app.post("/query", response_model=QueryResponse)
async def query_rag(request: QueryRequest):
    """RAG 쿼리 처리"""
    try:
        return await app.state.rag_server.process_query(
            query=request.query,
            k=request.k,
            filter_dict=request.filter_dict
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"쿼리 처리 중 오류: {str(e)}")

@app.post("/webhook/todo-update")
async def handle_webhook(data: WebhookData):
    """TODO 변경사항 웹훅 처리 - 즉시 동기 처리"""
    start_time = datetime.now()
    
    try:
        print(f"[RAGServer] 웹훅 이벤트 수신: {data.event} - ID: {data.todo_id}")
        print(f"[RAGServer] 웹훅 데이터 상세: {data.dict()}")
        
        # 이벤트 매핑
        action = map_spring_event_to_action(data.event)
        if action == "UNKNOWN":
            print(f"[RAGServer] 알 수 없는 이벤트: {data.event}")
            return {
                "success": False,
                "message": f"알 수 없는 이벤트: {data.event}",
                "timestamp": datetime.now().isoformat()
            }
        
        # 즉시 동기 처리
        success = await process_webhook_immediately(action, data)
        processing_time = (datetime.now() - start_time).total_seconds()
        
        print(f"[RAGServer] 웹훅 처리 완료: {action} - 성공: {success} ({processing_time:.2f}초)")
        
        return {
            "success": success,
            "message": f"웹훅 처리 완료: {action}",
            "timestamp": datetime.now().isoformat(),
            "processing_time": processing_time
        }
        
    except Exception as e:
        processing_time = (datetime.now() - start_time).total_seconds()
        print(f"[RAGServer] 웹훅 처리 중 오류: {e}")
        
        return {
            "success": False,
            "message": f"웹훅 처리 중 오류: {str(e)}",
            "timestamp": datetime.now().isoformat(),
            "processing_time": processing_time
        }


@app.get("/stats", response_model=StatsResponse)
async def get_stats():
    """벡터 스토어 통계 정보 조회"""
    try:
        stats = app.state.rag_server.vector_service.get_stats()
        is_initialized = app.state.rag_server.vector_service.is_initialized()
        
        return StatsResponse(
            stats=stats,
            is_initialized=is_initialized
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"통계 조회 중 오류: {str(e)}")

@app.get("/health")
async def health_check():
    """헬스 체크"""
    return {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "service": "TODO RAG Server"
    }

@app.get("/")
async def root():
    """루트 엔드포인트"""
    return {
        "message": "TODO RAG Server API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }

# 서버 실행 함수
def run_server(host: str = "0.0.0.0", port: int = 8000, reload: bool = False):
    """RAG 서버 실행"""
    print(f"[RAGServer] 서버 시작: http://{host}:{port}")
    uvicorn.run(
        "rag_server:app",
        host=host,
        port=port,
        reload=reload,
        log_level="info"
    )

if __name__ == "__main__":
    run_server(port=8000, reload=True)
