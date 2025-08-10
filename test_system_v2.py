"""
TODO RAG Agent v2.0 테스트 스크립트
새로운 아키텍처의 모든 컴포넌트를 테스트
"""

import requests
import time
import json
from datetime import datetime
from typing import Dict, Any, List

# 서버 URL 설정
RAG_SERVER_URL = "http://localhost:8000"
WEBHOOK_PROXY_URL = "http://localhost:5000"
SPRING_BOOT_URL = "http://localhost:8080/api"
STREAMLIT_URL = "http://localhost:8501"

class TestRunner:
    """테스트 실행 클래스"""
    
    def __init__(self):
        self.test_results = []
        self.start_time = datetime.now()
    
    def log_test(self, test_name: str, success: bool, message: str = "", response_time: float = 0):
        """테스트 결과 로깅"""
        result = {
            "test_name": test_name,
            "success": success,
            "message": message,
            "response_time": response_time,
            "timestamp": datetime.now().isoformat()
        }
        self.test_results.append(result)
        
        status = "✅ PASS" if success else "❌ FAIL"
        time_str = f"({response_time:.2f}s)" if response_time > 0 else ""
        print(f"{status} {test_name} {time_str}")
        if message:
            print(f"    💬 {message}")
    
    def test_server_health(self, name: str, url: str) -> bool:
        """서버 헬스 체크 테스트"""
        try:
            start_time = time.time()
            response = requests.get(f"{url}/health", timeout=10)
            response_time = time.time() - start_time
            
            success = response.status_code == 200
            message = f"Status: {response.status_code}"
            
            if success:
                data = response.json()
                message += f" | Service: {data.get('service', 'Unknown')}"
            
            self.log_test(f"{name} Health Check", success, message, response_time)
            return success
            
        except Exception as e:
            self.log_test(f"{name} Health Check", False, f"Connection failed: {str(e)}")

def main():
    """메인 테스트 함수"""
    tester = TestRunner()
    
    try:
        tester.run_all_tests()
    except KeyboardInterrupt:
        print("\n\n🛑 테스트가 사용자에 의해 중단되었습니다.")
    except Exception as e:
        print(f"\n❌ 테스트 실행 중 오류 발생: {e}")
    
    # 결과를 파일로 저장
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"test_results_{timestamp}.json"
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(tester.test_results, f, indent=2, ensure_ascii=False)
        
        print(f"📄 테스트 결과가 {filename}에 저장되었습니다.")
    except Exception as e:
        print(f"⚠️ 테스트 결과 저장 실패: {e}")

if __name__ == "__main__":
    main()
    
    def test_rag_server_initialize(self) -> bool:
        """RAG 서버 초기화 테스트"""
        try:
            start_time = time.time()
            response = requests.post(
                f"{RAG_SERVER_URL}/api/initialize",
                json={"force_refresh": False},
                timeout=120
            )
            response_time = time.time() - start_time
            
            success = response.status_code == 200
            message = ""
            
            if success:
                data = response.json()
                message = f"Success: {data.get('success', False)} | Message: {data.get('message', '')}"
            else:
                message = f"HTTP {response.status_code}: {response.text[:100]}"
            
            self.log_test("RAG Server Initialize", success, message, response_time)
            return success
            
        except Exception as e:
            self.log_test("RAG Server Initialize", False, f"Error: {str(e)}")
            return False
    
    def test_rag_server_stats(self) -> bool:
        """RAG 서버 통계 조회 테스트"""
        try:
            start_time = time.time()
            response = requests.get(f"{RAG_SERVER_URL}/api/stats", timeout=30)
            response_time = time.time() - start_time
            
            success = response.status_code == 200
            message = ""
            
            if success:
                data = response.json()
                stats = data.get('stats', {})
                is_initialized = data.get('is_initialized', False)
                total_docs = stats.get('total_documents', 0)
                message = f"Initialized: {is_initialized} | Documents: {total_docs}"
            else:
                message = f"HTTP {response.status_code}"
            
            self.log_test("RAG Server Stats", success, message, response_time)
            return success
            
        except Exception as e:
            self.log_test("RAG Server Stats", False, f"Error: {str(e)}")
            return False
    
    def test_rag_server_query(self) -> bool:
        """RAG 서버 쿼리 테스트"""
        try:
            test_query = "오늘 해야 할 중요한 일들을 알려주세요"
            
            start_time = time.time()
            response = requests.post(
                f"{RAG_SERVER_URL}/api/query",
                json={
                    "query": test_query,
                    "k": 3
                },
                timeout=60
            )
            response_time = time.time() - start_time
            
            success = response.status_code == 200
            message = ""
            
            if success:
                data = response.json()
                response_text = data.get('response', '')
                relevant_docs = len(data.get('relevant_documents', []))
                total_docs = data.get('total_docs', 0)
                message = f"Docs found: {relevant_docs}/{total_docs} | Response length: {len(response_text)}"
            else:
                message = f"HTTP {response.status_code}"
            
            self.log_test("RAG Server Query", success, message, response_time)
            return success
            
        except Exception as e:
            self.log_test("RAG Server Query", False, f"Error: {str(e)}")
            return False
    
    def test_webhook_proxy_health(self) -> bool:
        """웹훅 프록시 헬스 체크"""
        return self.test_server_health("Webhook Proxy", WEBHOOK_PROXY_URL)
    
    def test_webhook_proxy_status(self) -> bool:
        """웹훅 프록시 상태 확인"""
        try:
            start_time = time.time()
            response = requests.get(f"{WEBHOOK_PROXY_URL}/status", timeout=10)
            response_time = time.time() - start_time
            
            success = response.status_code == 200
            message = ""
            
            if success:
                data = response.json()
                proxy_status = data.get('proxy_status', 'unknown')
                rag_server_status = data.get('rag_server', {}).get('status', 'unknown')
                message = f"Proxy: {proxy_status} | RAG Server: {rag_server_status}"
            
            self.log_test("Webhook Proxy Status", success, message, response_time)
            return success
            
        except Exception as e:
            self.log_test("Webhook Proxy Status", False, f"Error: {str(e)}")
            return False
    
    def test_webhook_proxy_mock_webhook(self) -> bool:
        """웹훅 프록시 모의 웹훅 테스트"""
        try:
            mock_payload = {
                "action": "CREATE",
                "todoId": 999,
                "timestamp": datetime.now().isoformat()
            }
            
            start_time = time.time()
            response = requests.post(
                f"{WEBHOOK_PROXY_URL}/webhook/todo",
                json=mock_payload,
                timeout=30
            )
            response_time = time.time() - start_time
            
            success = response.status_code == 200
            message = ""
            
            if success:
                data = response.json()
                webhook_success = data.get('success', False)
                webhook_message = data.get('message', '')
                message = f"Webhook success: {webhook_success} | {webhook_message}"
            
            self.log_test("Webhook Proxy Mock Test", success, message, response_time)
            return success
            
        except Exception as e:
            self.log_test("Webhook Proxy Mock Test", False, f"Error: {str(e)}")
            return False
    
    def test_spring_boot_connection(self) -> bool:
        """Spring Boot 서버 연결 테스트"""
        try:
            start_time = time.time()
            response = requests.get(f"{SPRING_BOOT_URL}/todos", timeout=10)
            response_time = time.time() - start_time
            
            success = response.status_code == 200
            message = ""
            
            if success:
                todos = response.json()
                message = f"TODO count: {len(todos) if isinstance(todos, list) else 'N/A'}"
            else:
                message = f"HTTP {response.status_code}"
            
            self.log_test("Spring Boot Connection", success, message, response_time)
            return success
            
        except Exception as e:
            self.log_test("Spring Boot Connection", False, f"Connection failed: {str(e)}")
            return False
    
    def test_streamlit_connection(self) -> bool:
        """Streamlit 앱 연결 테스트"""
        try:
            start_time = time.time()
            response = requests.get(STREAMLIT_URL, timeout=10)
            response_time = time.time() - start_time
            
            success = response.status_code == 200
            message = f"HTTP {response.status_code}"
            
            if success:
                # Streamlit 특정 문자열 확인
                if "streamlit" in response.text.lower():
                    message += " | Streamlit detected"
                else:
                    message += " | Streamlit not detected"
            
            self.log_test("Streamlit Connection", success, message, response_time)
            return success
            
        except Exception as e:
            self.log_test("Streamlit Connection", False, f"Connection failed: {str(e)}")
            return False
    
    def run_all_tests(self):
        """모든 테스트 실행"""
        print("="*60)
        print("🧪 TODO RAG Agent v2.0 테스트 시작")
        print("="*60)
        print(f"시작 시간: {self.start_time.strftime('%Y-%m-%d %H:%M:%S')}")
        print()
        
        # 1. 기본 연결 테스트
        print("📡 서버 연결 테스트")
        print("-" * 30)
        rag_health = self.test_server_health("RAG Server", RAG_SERVER_URL)
        webhook_health = self.test_webhook_proxy_health()
        spring_health = self.test_spring_boot_connection()
        streamlit_health = self.test_streamlit_connection()
        
        print()
        
        # 2. RAG Server 기능 테스트
        if rag_health:
            print("🤖 RAG Server 기능 테스트")
            print("-" * 30)
            self.test_rag_server_stats()
            self.test_rag_server_initialize()
            time.sleep(2)  # 초기화 대기
            self.test_rag_server_stats()
            self.test_rag_server_query()
            print()
        
        # 3. 통합 테스트 (실시간 동기화 및 동시성)
        if rag_health and spring_health:
            print("🔄 통합 기능 테스트")
            print("-" * 30)
            self.test_realtime_sync()
            self.test_concurrent_operations()
            print()
        
        # 4. 통합 테스트 결과
        self.print_test_summary()
    
    def print_test_summary(self):
        """테스트 결과 요약 출력"""
        end_time = datetime.now()
        total_time = (end_time - self.start_time).total_seconds()
        
        passed = sum(1 for test in self.test_results if test['success'])
        failed = len(self.test_results) - passed
        success_rate = (passed / len(self.test_results)) * 100 if self.test_results else 0
        
        print("="*60)
        print("📊 테스트 결과 요약")
        print("="*60)
        print(f"총 테스트: {len(self.test_results)}")
        print(f"✅ 성공: {passed}")
        print(f"❌ 실패: {failed}")
        print(f"📈 성공률: {success_rate:.1f}%")
        print(f"⏱️ 총 시간: {total_time:.2f}초")
        print()
        
        if failed > 0:
            print("❌ 실패한 테스트:")
            for test in self.test_results:
                if not test['success']:
                    print(f"  - {test['test_name']}: {test['message']}")
            print()
        
        # 전체 시스템 상태
        critical_services = ['RAG Server Health Check', 'Webhook Proxy Health Check']
        critical_passed = sum(1 for test in self.test_results 
                            if test['test_name'] in critical_services and test['success'])
        
        if critical_passed == len(critical_services):
            print("🎉 시스템이 정상적으로 작동하고 있습니다!")
        elif critical_passed > 0:
            print("⚠️ 일부 서비스에 문제가 있습니다.")
        else:
            print("🚨 주요 서비스가 작동하지 않습니다!")
        
        print()
        print("💡 문제 해결:")
        print("  1. 모든 서버가 실행 중인지 확인: python run_system_v2.py")
        print("  2. 환경변수 확인: .env 파일의 OPENAI_API_KEY")
        print("  3. 포트 충돌 확인: netstat -an | grep 8000")
        print("  4. 로그 확인: 각 서버의 콘솔 출력")

def main():
    """메인 테스트 함수"""
    tester = TestRunner()
    
    try:
        tester.run_all_tests()
    except KeyboardInterrupt:
        print("\n\n🛑 테스트가 사용자에 의해 중단되었습니다.")
    except Exception as e:
        print(f"\n❌ 테스트 실행 중 오류 발생: {e}")
    
    # 결과를 파일로 저장
    try:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"test_results_{timestamp}.json"
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(tester.test_results, f, indent=2, ensure_ascii=False)
        
        print(f"📄 테스트 결과가 {filename}에 저장되었습니다.")
    except Exception as e:
        print(f"⚠️ 테스트 결과 저장 실패: {e}")

    def test_realtime_sync(self) -> bool:
        """실시간 동기화 테스트"""
        try:
            start_time = time.time()
            
            test_todo = {
                "title": "Test TODO for Sync",
                "description": "Real-time sync test",
                "priority": "HIGH"
            }
            
            # Spring Boot에 TODO 생성
            response = requests.post(
                f"{SPRING_BOOT_URL}/todos",
                json=test_todo,
                timeout=10
            )
            
            if response.status_code in [200, 201]:
                todo_data = response.json()
                todo_id = todo_data.get('id')
                
                # 짧은 대기 (웹훅 처리 시간)
                time.sleep(3)
                
                # RAG Server에서 검색 가능한지 확인
                search_response = requests.post(
                    f"{RAG_SERVER_URL}/api/query",
                    json={"query": "Test TODO for Sync", "k": 3},
                    timeout=30
                )
                
                response_time = time.time() - start_time
                
                if search_response.status_code == 200:
                    search_data = search_response.json()
                    found = any(str(todo_id) in str(meta) for meta in search_data.get('metadata', []))
                    
                    message = f"TODO ID {todo_id} found: {found} | Response time: {response_time:.2f}s"
                    self.log_test("Real-time Sync Test", found, message, response_time)
                    return found
                else:
                    self.log_test("Real-time Sync Test", False, "RAG query failed")
                    return False
            else:
                self.log_test("Real-time Sync Test", False, "TODO creation failed")
                return False
                
        except Exception as e:
            self.log_test("Real-time Sync Test", False, f"Error: {str(e)}")
            return False
    
    def test_concurrent_operations(self) -> bool:
        """동시성 작업 테스트"""
        try:
            import concurrent.futures
            
            start_time = time.time()
            
            def create_test_todo(i):
                test_todo = {
                    "title": f"Concurrent Test TODO {i}",
                    "description": f"Concurrency test item {i}",
                    "priority": "MEDIUM"
                }
                
                response = requests.post(
                    f"{SPRING_BOOT_URL}/todos",
                    json=test_todo,
                    timeout=10
                )
                return response.status_code in [200, 201]
            
            # 동시에 5개 TODO 생성
            with concurrent.futures.ThreadPoolExecutor(max_workers=5) as executor:
                futures = [executor.submit(create_test_todo, i) for i in range(5)]
                results = [future.result() for future in concurrent.futures.as_completed(futures)]
            
            success_count = sum(results)
            
            # VectorDB 일관성 확인
            time.sleep(5)
            stats_response = requests.get(f"{RAG_SERVER_URL}/api/stats")
            
            response_time = time.time() - start_time
            
            if stats_response.status_code == 200:
                stats = stats_response.json().get('stats', {})
                total_docs = stats.get('total_documents', 0)
                
                message = f"Created: {success_count}/5 | Total docs in VectorDB: {total_docs}"
                success = success_count >= 3  # 60% 이상 성공
                self.log_test("Concurrent Operations Test", success, message, response_time)
                return success
            else:
                self.log_test("Concurrent Operations Test", False, "Stats query failed")
                return False
                
        except Exception as e:
            self.log_test("Concurrent Operations Test", False, f"Error: {str(e)}")
            return False
