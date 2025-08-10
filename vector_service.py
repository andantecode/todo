import os
import threading
import time
from contextlib import contextmanager
from typing import List, Dict, Any, Optional
from dataclasses import dataclass
from datetime import datetime

from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from langchain_chroma import Chroma
from langchain.schema import Document


@dataclass
class QueryResult:
    documents: List[str]
    metadatas: List[Dict[str, Any]]
    scores: List[float]
    total_docs: int


class VectorStoreService:
    _instance = None
    _lock = threading.Lock()

    def __new__(cls, *args, **kwargs):
        if not cls._instance:
            with cls._lock:
                if not cls._instance:
                    cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self, openai_api_key: str = None, persist_directory: str = "./chroma_db"):
        if hasattr(self, '_initialized'):
            return

        self.openai_api_key = openai_api_key
        self.persist_directory = persist_directory
        self.embeddings = OpenAIEmbeddings(openai_api_key=openai_api_key) if openai_api_key else None
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            length_function=len,
        )

        self._vectorstore = None
        self._vectorstore_lock = threading.RLock()
        self._lock_timeout = 30  # 30초 타임아웃
        self._last_update_time = None
        self._initialized = True

        print(f"[VectorStoreService] 초기화 완료 - {persist_directory}")

    @contextmanager
    def vector_store_lock(self, timeout: int = None):
        """타임아웃이 있는 벡터 스토어 락"""
        timeout = timeout or self._lock_timeout
        acquired = self._vectorstore_lock.acquire(timeout=timeout)
        
        if not acquired:
            raise TimeoutError(f"VectorStore 락 획득 실패 (timeout: {timeout}s)")
            
        try:
            yield
        finally:
            self._vectorstore_lock.release()
    
    def _safe_vectorstore_operation(self, operation_func, *args, max_retries: int = 3, **kwargs):
        """안전한 벡터 스토어 작업 실행"""
        retry_delay = 1
        
        for attempt in range(max_retries):
            try:
                with self.vector_store_lock():
                    return operation_func(*args, **kwargs)
                    
            except TimeoutError:
                if attempt < max_retries - 1:
                    print(f"[VectorStoreService] 재시도 {attempt + 1}/{max_retries} - {retry_delay}초 후 재시도")
                    time.sleep(retry_delay)
                    retry_delay *= 2  # 지수적 백오프
                else:
                    print(f"[VectorStoreService] 최대 재시도 횟수 초과")
                    return False
            except Exception as e:
                print(f"[VectorStoreService] 작업 중 오류: {e}")
                return False
        
        return False
    
    def _ensure_vectorstore(self) -> Chroma:
        """Thread-safe vectorstore 획득"""
        if self._vectorstore is None:
            if not self.embeddings:
                raise ValueError("OpenAI API 키가 설정되지 않았습니다")

            print(f"[VectorStoreService] Chroma DB 연결 중... ({self.persist_directory})")
            self._vectorstore = Chroma(
                persist_directory=self.persist_directory,
                embedding_function=self.embeddings
            )
            print(f"[VectorStoreService] Chroma DB 연결 완료")
        return self._vectorstore

    def is_initialized(self) -> bool:
        try:
            vectorstore = self._ensure_vectorstore()
            collection_count = len(vectorstore.get()['ids'])
            return collection_count > 0
        except Exception as e:
            print(f"[VectorStoreService] 초기화 확인 중 오류: {e}")
            return False

    def create_vectorstore(self, documents: List[str], todos_data: List[Dict[str, Any]]) -> bool:
        try:
            with self._vectorstore_lock:
                print(f"[VectorStoreService] 벡터 스토어 생성 중... ({len(documents)}개 문서)")

                doc_objects = []
                for i, (doc, todo_data) in enumerate(zip(documents, todos_data)):
                    chunks = self.text_splitter.split_text(doc)

                    for j, chunk in enumerate(chunks):
                        metadata = {
                            "source": f"todo_{todo_data.get('id', i)}",
                            "chunk_id": f"{i}_{j}",
                            "todo_id": todo_data.get('id'),
                            "title": todo_data.get('title', ''),
                            "description": todo_data.get('description', ''),
                            "completed": todo_data.get('completed', False),
                            "priority": todo_data.get('priority', 'MEDIUM'),
                            "created_at": todo_data.get('createdAt', todo_data.get('created_at', '')),
                            "updated_at": todo_data.get('updatedAt', todo_data.get('updated_at', '')),
                            "content_type": "todo_item"
                        }

                        doc_objects.append(Document(
                            page_content=chunk,
                            metadata=metadata
                        ))

                if os.path.exists(self.persist_directory):
                    import shutil
                    shutil.rmtree(self.persist_directory)

                self._vectorstore = Chroma.from_documents(
                    documents=doc_objects,
                    embedding=self.embeddings,
                    persist_directory=self.persist_directory
                )

                self._last_update_time = datetime.now()
                print(f"[VectorStoreService] 벡터 스토어 생성 완료 ({len(doc_objects)}개 청크)")
                return True

        except Exception as e:
            print(f"[VectorStoreService] 벡터 스토어 생성 실패: {e}")
            return False

    def _add_documents_internal(self, documents: List[str], todos_data: List[Dict[str, Any]]) -> bool:
        """내부 문서 추가 메서드"""
        try:
            vectorstore = self._ensure_vectorstore()
            print(f"[VectorStoreService] 문서 추가 중... ({len(documents)}개)")

            doc_objects = []
            for doc, todo_data in zip(documents, todos_data):
                chunks = self.text_splitter.split_text(doc)

                for j, chunk in enumerate(chunks):
                    metadata = {
                        "source": f"todo_{todo_data.get('id')}",
                        "chunk_id": f"{todo_data.get('id')}_{j}",
                        "todo_id": todo_data.get('id'),
                        "title": todo_data.get('title', ''),
                        "description": todo_data.get('description', ''),
                        "completed": todo_data.get('completed', False),
                        "priority": todo_data.get('priority', 'MEDIUM'),
                        "created_at": todo_data.get('createdAt', todo_data.get('created_at', '')),
                        "updated_at": todo_data.get('updatedAt', todo_data.get('updated_at', '')),
                        "content_type": "todo_item"
                    }

                    doc_objects.append(Document(
                        page_content=chunk,
                        metadata=metadata
                    ))

            vectorstore.add_documents(doc_objects)
            vectorstore.persist()
            self._last_update_time = datetime.now()
            print(f"[VectorStoreService] 문서 추가 완료 ({len(doc_objects)}개 청크)")
            return True

        except Exception as e:
            print(f"[VectorStoreService] 문서 추가 실패: {e}")
            return False

    def add_documents(self, documents: List[str], todos_data: List[Dict[str, Any]]) -> bool:
        """안전한 문서 추가"""
        return self._safe_vectorstore_operation(self._add_documents_internal, documents, todos_data)

    def update_documents(self, todo_ids: List[int], documents: List[str], todos_data: List[Dict[str, Any]]) -> bool:
        """안전한 문서 업데이트"""
        def _update_operation():
            vectorstore = self._ensure_vectorstore()
            print(f"[VectorStoreService] 문서 업데이트 중... (TODO IDs: {todo_ids})")

            for todo_id in todo_ids:
                try:
                    existing_docs = vectorstore.get(where={"todo_id": todo_id})
                    if existing_docs['ids']:
                        vectorstore.delete(ids=existing_docs['ids'])
                        print(f"[VectorStoreService] TODO {todo_id} 기존 문서 삭제됨")
                except Exception as e:
                    print(f"[VectorStoreService] TODO {todo_id} 삭제 중 오류: {e}")

            return self._add_documents_internal(documents, todos_data)
        
        return self._safe_vectorstore_operation(_update_operation)

    def delete_documents(self, todo_ids: List[int]) -> bool:
        try:
            with self._vectorstore_lock:
                vectorstore = self._ensure_vectorstore()
                print(f"[VectorStoreService] 문서 삭제 중... (TODO IDs: {todo_ids})")

                for todo_id in todo_ids:
                    try:
                        existing_docs = vectorstore.get(where={"todo_id": todo_id})
                        if existing_docs['ids']:
                            vectorstore.delete(ids=existing_docs['ids'])
                            print(f"[VectorStoreService] TODO {todo_id} 삭제됨")
                    except Exception as e:
                        print(f"[VectorStoreService] TODO {todo_id} 삭제 중 오류: {e}")

                self._last_update_time = datetime.now()
                return True

        except Exception as e:
            print(f"[VectorStoreService] 문서 삭제 실패: {e}")
            return False

    def similarity_search(self, query: str, k: int = 5, filter_dict: Optional[Dict] = None) -> QueryResult:
        try:
            vectorstore = self._ensure_vectorstore()
            print(f"[VectorStoreService] 유사도 검색 수행: '{query}' (k={k})")

            if filter_dict:
                results = vectorstore.similarity_search_with_score(
                    query, k=k, filter=filter_dict
                )
            else:
                results = vectorstore.similarity_search_with_score(query, k=k)

            documents = []
            metadatas = []
            scores = []

            for doc, score in results:
                documents.append(doc.page_content)
                metadatas.append(doc.metadata)
                scores.append(score)

            total_docs = len(vectorstore.get()['ids'])
            print(f"[VectorStoreService] 검색 완료: {len(documents)}개 결과 반환")

            return QueryResult(
                documents=documents,
                metadatas=metadatas,
                scores=scores,
                total_docs=total_docs
            )

        except Exception as e:
            print(f"[VectorStoreService] 검색 실패: {e}")
            return QueryResult(documents=[], metadatas=[], scores=[], total_docs=0)

    def get_retriever(self, search_kwargs: Optional[Dict] = None):
        try:
            vectorstore = self._ensure_vectorstore()
            if search_kwargs is None:
                search_kwargs = {"k": 5}
            return vectorstore.as_retriever(search_kwargs=search_kwargs)
        except Exception as e:
            print(f"[VectorStoreService] Retriever 생성 실패: {e}")
            return None

    def cleanup(self):
        """VectorStore 리소스 정리"""
        try:
            print("[VectorStoreService] 리소스 정리 중...")
            
            with self._vectorstore_lock:
                if self._vectorstore is not None:
                    # Chroma DB 연결 해제
                    try:
                        # 명시적으로 persist 호출
                        self._vectorstore.persist()
                        print("[VectorStoreService] 벡터 스토어 데이터 저장 완료")
                    except Exception as e:
                        print(f"[VectorStoreService] 데이터 저장 중 오류: {e}")
                    
                    # 연결 해제
                    self._vectorstore = None
                    print("[VectorStoreService] 벡터 스토어 연결 해제 완료")
                
        except Exception as e:
            print(f"[VectorStoreService] 리소스 정리 중 오류: {e}")
    
    def __del__(self):
        """소멸자에서 리소스 정리"""
        try:
            self.cleanup()
        except:
            pass

    def get_stats(self) -> Dict[str, Any]:
        try:
            vectorstore = self._ensure_vectorstore()
            all_docs = vectorstore.get()
            total_docs = len(all_docs['ids'])

            completed_counts = {True: 0, False: 0}
            priority_counts = {}

            for metadata in all_docs['metadatas']:
                completed = metadata.get('completed', False)
                priority = metadata.get('priority', 'unknown')

                completed_counts[completed] = completed_counts.get(completed, 0) + 1
                priority_counts[priority] = priority_counts.get(priority, 0) + 1

            return {
                "total_documents": total_docs,
                "last_update_time": self._last_update_time.isoformat() if self._last_update_time else None,
                "completed_distribution": completed_counts,
                "priority_distribution": priority_counts,
                "persist_directory": self.persist_directory
            }

        except Exception as e:
            print(f"[VectorStoreService] 통계 조회 실패: {e}")
            return {
                "total_documents": 0,
                "last_update_time": None,
                "completed_distribution": {},
                "priority_distribution": {},
                "persist_directory": self.persist_directory,
                "error": str(e)
            }


_vector_service_instance = None
_service_lock = threading.Lock()


def cleanup_global_vector_service():
    """전역 벡터 서비스 정리"""
    global _vector_service_instance
    
    try:
        if _vector_service_instance is not None:
            print("[VectorService] 전역 서비스 정리 중...")
            _vector_service_instance.cleanup()
            _vector_service_instance = None
            print("[VectorService] 전역 서비스 정리 완료")
    except Exception as e:
        print(f"[VectorService] 전역 서비스 정리 중 오류: {e}")

def get_vector_service(openai_api_key: str = None, persist_directory: str = "./chroma_db") -> VectorStoreService:
    global _vector_service_instance
    if _vector_service_instance is None:
        with _service_lock:
            if _vector_service_instance is None:
                _vector_service_instance = VectorStoreService(
                    openai_api_key=openai_api_key,
                    persist_directory=persist_directory
                )
    return _vector_service_instance
