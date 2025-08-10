import os
from typing import List, Dict, Any, Optional
from contextlib import contextmanager
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_openai import OpenAIEmbeddings
from langchain_chroma import Chroma
from langchain.schema import Document

class TodoVectorStore:
    """TODO 데이터를 위한 향상된 Vector Store 관리 클래스 - Connection-per-Request 패턴"""
    
    def __init__(self, openai_api_key: str, persist_directory: str = "./chroma_db"):
        self.openai_api_key = openai_api_key
        self.persist_directory = persist_directory
        self.embeddings = OpenAIEmbeddings(openai_api_key=openai_api_key)
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=200,
            length_function=len,
        )
        # ✅ 클라이언트는 생성하지 않고 설정만 저장
        
    @contextmanager
    def _get_vectorstore(self):
        """필요할 때만 ChromaDB 연결을 생성하는 Context Manager"""
        vectorstore = None
        try:
            vectorstore = Chroma(
                persist_directory=self.persist_directory,
                embedding_function=self.embeddings
            )
            yield vectorstore
        finally:
            # 필요시 정리 작업
            if vectorstore:
                vectorstore = None
                
    def _create_vectorstore_instance(self, documents: List[Document]):
        """문서로부터 새로운 Vector Store 인스턴스 생성"""
        return Chroma.from_documents(
            documents=documents,
            embedding=self.embeddings,
            persist_directory=self.persist_directory
        )
        
    def create_vectorstore(self, documents: List[str], todos_data: List[Dict[str, Any]]) -> None:
        """문서들을 임베딩하여 Vector Store 생성 - 일회성 연결"""
        
        # 문서를 LangChain Document 객체로 변환
        doc_objects = []
        for i, doc_text in enumerate(documents):
            # 메타데이터에 원본 TODO 정보 포함
            todo_data = todos_data[i] if i < len(todos_data) else {}
            metadata = {
                'todo_id': str(todo_data.get('id', i)),
                'title': todo_data.get('title', ''),
                'completed': todo_data.get('completed', False),
                'priority': todo_data.get('priority', 'MEDIUM'),
                'created_at': todo_data.get('created_at', ''),
                'updated_at': todo_data.get('updated_at', ''),
                'source': 'todo_database',
                'description': todo_data.get('description', '')
            }
            
            doc_objects.append(Document(
                page_content=doc_text,
                metadata=metadata
            ))
        
        # 문서 분할 (필요한 경우)
        splits = self.text_splitter.split_documents(doc_objects)
        
        # 기존 데이터 삭제
        if os.path.exists(self.persist_directory):
            import shutil
            shutil.rmtree(self.persist_directory)
        
        # ✅ ChromaDB Vector Store 생성 (일회성)
        vectorstore = None
        try:
            vectorstore = self._create_vectorstore_instance(splits)
            print(f"Vector Store 생성 완료: {len(splits)}개 문서 청크")
        finally:
            # 즉시 연결 해제
            vectorstore = None
        
    def load_vectorstore(self) -> bool:
        """기존 Vector Store 존재 여부 확인 - 연결 없이 확인"""
        try:
            if not os.path.exists(self.persist_directory):
                print("Vector Store 폴더가 없습니다.")
                return False
                
            # ✅ 임시 연결로 데이터 존재 여부만 확인
            with self._get_vectorstore() as vectorstore:
                collection = vectorstore._collection
                count = collection.count()
                
                if count == 0:
                    print("Vector Store가 비어있습니다.")
                    return False
                    
                print(f"기존 Vector Store 확인 완료 ({count}개 문서)")
                return True
                
        except Exception as e:
            print(f"Vector Store 확인 실패: {e}")
            return False
    
    def search_similar_todos(self, query: str, k: int = 5, filters: Dict[str, Any] = None) -> List[Document]:
        """쿼리와 유사한 TODO들 검색 (필터링 지원) - 일회성 연결"""
        
        # ✅ 검색할 때만 연결 생성
        with self._get_vectorstore() as vectorstore:
            # 메타데이터 필터링 지원
            if filters:
                return vectorstore.similarity_search(
                    query, 
                    k=k, 
                    filter=filters
                )
            else:
                return vectorstore.similarity_search(query, k=k)
    
    def search_by_status(self, query: str, completed: bool, k: int = 5) -> List[Document]:
        """완료 상태별 검색"""
        filters = {"completed": completed}
        return self.search_similar_todos(query, k, filters)
    
    def search_by_priority(self, query: str, priority: str, k: int = 5) -> List[Document]:
        """우선순위별 검색"""
        filters = {"priority": priority}
        return self.search_similar_todos(query, k, filters)
    
    def get_all_todos_by_status(self, completed: bool = None) -> List[Document]:
        """상태별 모든 TODO 조회 - 일회성 연결"""
        
        # ✅ 조회할 때만 연결 생성
        with self._get_vectorstore() as vectorstore:
            try:
                if completed is not None:
                    # 특정 상태의 TODO들만 조회
                    results = vectorstore.get(
                        where={"completed": completed}
                    )
                    
                    # Document 객체로 변환
                    documents = []
                    for i in range(len(results['ids'])):
                        doc = Document(
                            page_content=results['documents'][i],
                            metadata=results['metadatas'][i]
                        )
                        documents.append(doc)
                    return documents
                else:
                    # 모든 TODO 조회
                    results = vectorstore.get()
                    documents = []
                    for i in range(len(results['ids'])):
                        doc = Document(
                            page_content=results['documents'][i],
                            metadata=results['metadatas'][i]
                        )
                        documents.append(doc)
                    return documents
                    
            except Exception as e:
                print(f"TODO 조회 실패: {e}")
                return []
    
    def get_todo_statistics(self) -> Dict[str, Any]:
        """TODO 통계 정보 조회 - 일회성 연결"""
        
        # ✅ 통계 조회할 때만 연결 생성
        try:
            all_docs = self.get_all_todos_by_status()
            
            total_count = len(all_docs)
            completed_count = sum(1 for doc in all_docs if doc.metadata.get('completed', False))
            pending_count = total_count - completed_count
            
            # 우선순위별 통계
            priority_stats = {'HIGH': 0, 'MEDIUM': 0, 'LOW': 0}
            for doc in all_docs:
                priority = doc.metadata.get('priority', 'MEDIUM')
                priority_stats[priority] = priority_stats.get(priority, 0) + 1
            
            return {
                'total': total_count,
                'completed': completed_count,
                'pending': pending_count,
                'completion_rate': round((completed_count / total_count * 100) if total_count > 0 else 0, 1),
                'priority_stats': priority_stats
            }
            
        except Exception as e:
            return {"error": f"통계 조회 실패: {e}"}
    
    def get_retriever(self, search_type: str = "similarity", search_kwargs: dict = None):
        """직접 Chroma Retriever 반환 - 필요할 때만 연결"""
        if search_kwargs is None:
            search_kwargs = {"k": 5}
        
        # ✅ 직접 Chroma Retriever 생성
        with self._get_vectorstore() as vectorstore:
            return vectorstore.as_retriever(
                search_type=search_type,
                search_kwargs=search_kwargs
            )
    
    def update_todo_status(self, todo_id: str, completed: bool) -> bool:
        """TODO 완료 상태 업데이트 (Vector Store 재생성으로 처리)"""
        try:
            print(f"TODO {todo_id} 상태 업데이트는 Vector Store 재생성이 필요합니다.")
            print("실제 업데이트는 데이터베이스에서 직접 수행한 후 --rebuild 옵션을 사용하세요.")
            return False
            
        except Exception as e:
            print(f"TODO 상태 업데이트 실패: {e}")
            return False
    
    def delete_vectorstore(self) -> bool:
        """Vector Store 삭제"""
        try:
            if os.path.exists(self.persist_directory):
                import shutil
                shutil.rmtree(self.persist_directory)
                print("Vector Store가 삭제되었습니다.")
                return True
            else:
                print("삭제할 Vector Store가 없습니다.")
                return False
        except Exception as e:
            print(f"Vector Store 삭제 실패: {e}")
            return False



# 테스트 코드
if __name__ == "__main__":
    import os
    from dotenv import load_dotenv
    from h2_data_extractor import H2DatabaseExtractor
    
    load_dotenv()
    openai_api_key = os.getenv("OPENAI_API_KEY")
    
    if not openai_api_key:
        print("OPENAI_API_KEY가 설정되지 않았습니다.")
        exit(1)
    
    # Vector Store 테스트
    vector_store = TodoVectorStore(openai_api_key)
    
    # 데이터 추출
    extractor = H2DatabaseExtractor("../todo-server/data/todo")
    todos_data = extractor.extract_todos()
    documents = extractor.get_todos_as_documents()
    
    # Vector Store 생성
    vector_store.create_vectorstore(documents, todos_data)
    
    # 테스트 검색
    results = vector_store.search_similar_todos("프로젝트 관련 작업")
    print(f"검색 결과: {len(results)}개")
    
    # 통계 조회
    stats = vector_store.get_todo_statistics()
    print(f"통계: {stats}")
