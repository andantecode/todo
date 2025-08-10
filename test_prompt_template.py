"""
새로운 프롬프트 템플릿 테스트 스크립트
"""

import requests
import json
from datetime import datetime

# 설정
RAG_SERVER_URL = "http://localhost:8000"

def test_prompt_template():
    """프롬프트 템플릿 테스트"""
    print("🧪 새로운 프롬프트 템플릿 테스트 시작")
    print("=" * 50)
    
    # 테스트 질문들
    test_queries = [
        "현재 진행중인 TODO가 뭐야?",
        "우선순위가 높은 작업부터 알려줘",
        "오늘 생성된 TODO 있어?",
        "완료된 TODO와 미완료 TODO 개수 알려줘",
        "가장 오래된 TODO는 뭐야?",
        "최근에 수정된 TODO는?"
    ]
    
    for i, query in enumerate(test_queries, 1):
        print(f"\n📝 테스트 {i}: {query}")
        print("-" * 30)
        
        try:
            response = requests.post(
                f"{RAG_SERVER_URL}/query",
                json={"query": query},
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                answer = result.get('response', '응답을 받을 수 없습니다.')
                
                print(f"✅ 응답: {answer}")
                
                # 메타데이터 정보 확인
                if 'metadata' in result:
                    print(f"📊 관련 문서 수: {len(result.get('relevant_documents', []))}")
                    print(f"📊 총 문서 수: {result.get('total_docs', 0)}")
                    print(f"⏱️ 처리 시간: {result.get('processing_time', 0):.2f}초")
                
            else:
                print(f"❌ API 오류: {response.status_code}")
                print(f"   응답: {response.text}")
                
        except requests.exceptions.RequestException as e:
            print(f"❌ 연결 오류: {e}")
        
        print()
    
    print("=" * 50)
    print("🎉 테스트 완료!")

def check_server_status():
    """서버 상태 확인"""
    print("🔍 서버 상태 확인")
    print("-" * 20)
    
    try:
        response = requests.get(f"{RAG_SERVER_URL}/health", timeout=5)
        if response.status_code == 200:
            print("✅ RAG 서버: 온라인")
        else:
            print(f"❌ RAG 서버: 오프라인 ({response.status_code})")
            return False
    except:
        print("❌ RAG 서버: 연결 불가")
        return False
    
    try:
        response = requests.get(f"{RAG_SERVER_URL}/stats", timeout=5)
        if response.status_code == 200:
            stats = response.json()
            print(f"📊 벡터 스토어 초기화 상태: {stats.get('is_initialized', False)}")
            if stats.get('stats'):
                print(f"📊 벡터 스토어 통계: {stats['stats']}")
        else:
            print("⚠️ 통계 정보 조회 실패")
    except:
        print("⚠️ 통계 정보 연결 불가")
    
    return True

def initialize_vector_store():
    """벡터 스토어 초기화"""
    print("\n🔧 벡터 스토어 초기화 중...")
    
    try:
        response = requests.post(
            f"{RAG_SERVER_URL}/initialize",
            json={"force_refresh": True},
            timeout=60
        )
        
        if response.status_code == 200:
            result = response.json()
            if result.get('success'):
                print("✅ 벡터 스토어 초기화 성공")
                return True
            else:
                print(f"❌ 벡터 스토어 초기화 실패: {result.get('message')}")
                return False
        else:
            print(f"❌ 초기화 API 오류: {response.status_code}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"❌ 초기화 연결 오류: {e}")
        return False

if __name__ == "__main__":
    print("🤖 TODO RAG Agent - 프롬프트 템플릿 테스트")
    print(f"⏰ 시작 시간: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()
    
    # 1. 서버 상태 확인
    if not check_server_status():
        print("❌ RAG 서버가 실행되지 않았습니다.")
        print("📝 먼저 'python rag_server.py'를 실행하세요.")
        exit(1)
    
    # 2. 벡터 스토어 초기화
    if not initialize_vector_store():
        print("❌ 벡터 스토어 초기화에 실패했습니다.")
        exit(1)
    
    # 3. 프롬프트 템플릿 테스트
    test_prompt_template()
