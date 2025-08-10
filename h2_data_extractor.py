import jaydebeapi
import os
import json
import requests
from typing import List, Dict, Any, Optional

class H2DatabaseExtractor:
    """실제 H2 데이터베이스에서 TODO 데이터를 추출하는 클래스"""
    
    def __init__(self, db_path: str, spring_boot_url: str = None):
        self.db_path = db_path
        self.spring_boot_url = spring_boot_url or "http://localhost:8080"
        
        # H2 JDBC 설정
        self.jdbc_driver_path = "h2-2.1.214.jar"  # H2 JDBC 드라이버 경로
        self.jdbc_class = "org.h2.Driver"
        self.jdbc_url = f"jdbc:h2:{db_path};AUTO_SERVER=TRUE"
    
    def download_h2_driver(self):
        """H2 JDBC 드라이버 다운로드 (필요한 경우)"""
        if not os.path.exists(self.jdbc_driver_path):
            print("H2 JDBC 드라이버를 다운로드합니다...")
            driver_url = "https://repo1.maven.org/maven2/com/h2database/h2/2.1.214/h2-2.1.214.jar"
            
            try:
                import urllib.request
                urllib.request.urlretrieve(driver_url, self.jdbc_driver_path)
                print("✅ H2 JDBC 드라이버 다운로드 완료")
            except Exception as e:
                print(f"❌ H2 JDBC 드라이버 다운로드 실패: {e}")
                print("   수동으로 드라이버를 다운로드해주세요.")
                return False
        else:
            print("✅ H2 JDBC 드라이버가 이미 존재합니다.")
        
        return True
    
    def extract_from_h2_direct(self) -> List[Dict[str, Any]]:
        """H2 데이터베이스에 직접 연결하여 데이터 추출"""
        
        if not self.download_h2_driver():
            print("JDBC 드라이버를 사용할 수 없습니다. Spring Boot API 방식을 사용하세요.")
            return []
        
        try:
            # H2 데이터베이스에 연결
            conn = jaydebeapi.connect(
                self.jdbc_class,
                self.jdbc_url,
                ['sa', ''],  # H2 기본 사용자명/비밀번호
                self.jdbc_driver_path
            )
            
            cursor = conn.cursor()
            
            # TODO 테이블에서 모든 데이터 조회
            query = """
            SELECT 
                id, title, description, completed, priority, 
                created_at, updated_at 
            FROM todos 
            ORDER BY created_at DESC
            """
            
            cursor.execute(query)
            rows = cursor.fetchall()
            
            # 결과를 딕셔너리 리스트로 변환
            todos = []
            for row in rows:
                todo = {
                    'id': row[0],
                    'title': row[1],
                    'description': row[2] or '',
                    'completed': bool(row[3]),
                    'priority': row[4],
                    'created_at': str(row[5]) if row[5] else '',
                    'updated_at': str(row[6]) if row[6] else ''
                }
                todos.append(todo)
            
            cursor.close()
            conn.close()
            
            print(f"✅ H2 데이터베이스에서 {len(todos)}개 TODO 추출 완료")
            return todos
            
        except Exception as e:
            print(f"❌ H2 데이터베이스 연결 실패: {e}")
            print("Spring Boot 애플리케이션이 실행 중인지 확인하거나 API 방식을 사용하세요.")
            return []
    
    def extract_from_spring_boot_api(self) -> List[Dict[str, Any]]:
        """Spring Boot REST API를 통해 데이터 추출"""
        
        api_url = f"{self.spring_boot_url}/api/todos"
        
        try:
            print(f"[RAGServer] Spring Boot API에서 데이터를 가져옵니다: {api_url}")
            response = requests.get(api_url, timeout=10)
            response.raise_for_status()
            
            # Spring Boot 응답 구조 확인 및 정확한 파싱
            json_data = response.json()
            
            if isinstance(json_data, list):
                # 직접 리스트인 경우
                todos = json_data
            elif isinstance(json_data, dict):
                # 래퍼 객체인 경우 - data, content 등 확인
                todos = json_data.get('data', json_data.get('content', json_data.get('todos', [])))
            else:
                todos = []
            print(f"[RAGServer] API에서 {len(todos)}개 TODO 추출 완료")
            return todos
            
        except requests.exceptions.ConnectionError:
            print(f"[RAGServer] Spring Boot 애플리케이션에 연결할 수 없습니다 ({api_url})")
            print("   애플리케이션이 실행 중인지 확인하세요.")
            return []
            
        except requests.exceptions.Timeout:
            print("[RAGServer] API 요청 시간이 초과되었습니다.")
            return []
            
        except Exception as e:
            print(f"[RAGServer] API 호출 실패: {e}")
            return []
    
    def extract_todos(self, method: str = "api") -> List[Dict[str, Any]]:
        """
        TODO 데이터 추출 (메소드 선택 가능)
        
        Args:
            method: "api" (Spring Boot API 사용) 또는 "direct" (직접 H2 연결)
        """
        
        if method == "api":
            todos = self.extract_from_spring_boot_api()
            
            # API 실패 시 더미 데이터 사용
            if not todos:
                print("⚠️  실제 데이터를 가져올 수 없어 더미 데이터를 사용합니다.")
                return self._create_dummy_data()
            
            return todos
            
        elif method == "direct":
            todos = self.extract_from_h2_direct()
            
            # 직접 연결 실패 시 API 시도
            if not todos:
                print("직접 연결에 실패하여 API 방식을 시도합니다...")
                return self.extract_todos(method="api")
            
            return todos
        
        else:
            raise ValueError("method는 'api' 또는 'direct'여야 합니다.")
    
    def _create_dummy_data(self) -> List[Dict[str, Any]]:
        """테스트용 더미 데이터 생성"""
        return [
            {
                'id': 1,
                'title': '프로젝트 기획서 작성',
                'description': 'RAG 기반 TODO Agent 개발을 위한 상세 기획서를 작성해야 합니다.',
                'completed': False,
                'priority': 'HIGH',
                'created_at': '2024-08-01T09:00:00',
                'updated_at': '2024-08-01T09:00:00'
            },
            {
                'id': 2,
                'title': 'OpenAI API 키 발급',
                'description': 'LangChain과 OpenAI API 연동을 위한 API 키를 발급받아야 합니다.',
                'completed': True,
                'priority': 'HIGH',
                'created_at': '2024-08-01T10:00:00',
                'updated_at': '2024-08-01T11:00:00'
            },
            {
                'id': 3,
                'title': 'Vector Database 설정',
                'description': 'ChromaDB를 사용하여 임베딩 저장소를 구축합니다.',
                'completed': False,
                'priority': 'MEDIUM',
                'created_at': '2024-08-01T14:00:00',
                'updated_at': '2024-08-01T14:00:00'
            },
            {
                'id': 4,
                'title': '회의실 예약',
                'description': '팀 미팅을 위한 회의실을 예약해야 합니다. 참석자는 5명 예정.',
                'completed': False,
                'priority': 'LOW',
                'created_at': '2024-08-02T08:00:00',
                'updated_at': '2024-08-02T08:00:00'
            },
            {
                'id': 5,
                'title': '코드 리뷰 완료',
                'description': 'TODO 서버 코드에 대한 리뷰를 완료하고 피드백을 제공해야 합니다.',
                'completed': True,
                'priority': 'MEDIUM',
                'created_at': '2024-08-02T13:00:00',
                'updated_at': '2024-08-02T16:00:00'
            },
            {
                'id': 6,
                'title': '데이터베이스 백업',
                'description': '운영 데이터베이스의 정기 백업을 수행해야 합니다.',
                'completed': False,
                'priority': 'HIGH',
                'created_at': '2024-08-03T09:00:00',
                'updated_at': '2024-08-03T09:00:00'
            },
            {
                'id': 7,
                'title': '문서 업데이트',
                'description': 'API 문서를 최신 버전에 맞게 업데이트해야 합니다.',
                'completed': False,
                'priority': 'MEDIUM',
                'created_at': '2024-08-03T11:00:00',
                'updated_at': '2024-08-03T11:00:00'
            }
        ]
    
    def get_todos_as_documents(self, method: str = "api") -> List[str]:
        """TODO 데이터를 RAG 검색용 문서 형태로 변환"""
        todos = self.extract_todos(method)
        documents = []
        
        for todo in todos:
            # 각 TODO를 검색 가능한 텍스트 문서로 변환
            status = "완료됨" if todo['completed'] else "진행중"
            priority_map = {'HIGH': '높음', 'MEDIUM': '보통', 'LOW': '낮음'}
            priority = priority_map.get(todo['priority'], '보통')
            
            doc_text = f"""
제목: {todo['title']}
설명: {todo.get('description', '')}
상태: {status}
우선순위: {priority}
생성일: {todo.get('createdAt', todo.get('created_at', ''))}
수정일: {todo.get('updatedAt', todo.get('updated_at', ''))}
ID: {todo['id']}
            """.strip()
            
            documents.append(doc_text)
        
        return documents
    
    def export_to_json(self, filename: str = "todos_export.json", method: str = "api"):
        """TODO 데이터를 JSON 파일로 내보내기"""
        todos = self.extract_todos(method)
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(todos, f, ensure_ascii=False, indent=2)
        
        print(f"✅ {len(todos)}개 TODO를 {filename}에 저장했습니다.")

# 사용 예제
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description='H2 데이터베이스에서 TODO 데이터 추출')
    parser.add_argument('--method', choices=['api', 'direct'], default='api',
                       help='데이터 추출 방법 (기본값: api)')
    parser.add_argument('--export', action='store_true',
                       help='JSON 파일로 내보내기')
    parser.add_argument('--db-path', default='../todo-server/data/todo',
                       help='H2 데이터베이스 파일 경로')
    parser.add_argument('--spring-url', default='http://localhost:8080',
                       help='Spring Boot 애플리케이션 URL')
    
    args = parser.parse_args()
    
    # 추출기 생성
    extractor = H2DatabaseExtractor(args.db_path, args.spring_url)
    
    # 데이터 추출
    print(f"📥 {args.method} 방식으로 데이터를 추출합니다...")
    todos = extractor.extract_todos(method=args.method)
    
    if todos:
        print(f"✅ {len(todos)}개 TODO 추출 완료")
        
        # JSON 내보내기
        if args.export:
            extractor.export_to_json(method=args.method)
        
        # 샘플 출력
        print("\n📋 추출된 TODO 샘플:")
        for i, todo in enumerate(todos[:3], 1):
            print(f"\n{i}. {todo['title']}")
            print(f"   상태: {'완료' if todo['completed'] else '진행중'}")
            print(f"   우선순위: {todo['priority']}")
            print(f"   설명: {todo['description'][:50]}...")
        
        if len(todos) > 3:
            print(f"\n... 외 {len(todos) - 3}개 더")
            
    else:
        print("❌ 데이터를 추출할 수 없습니다.")
