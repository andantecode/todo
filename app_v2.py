"""
TODO RAG Agent - Clean Streamlit Frontend (API 클라이언트)
RAG Server와 통신하여 Vector DB 점유 문제를 해결한 버전
"""

import os
import streamlit as st
import requests
import json
from datetime import datetime
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from typing import Dict, Any, List, Optional

# 페이지 설정
st.set_page_config(
    page_title="AI TODO Assistant",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded"
)

# API 설정
RAG_SERVER_URL = "http://localhost:8000"
SPRING_BOOT_URL = "http://localhost:8080/api"

# 세션 상태 초기화
if 'chat_history' not in st.session_state:
    st.session_state.chat_history = []
if 'messages' not in st.session_state:
    st.session_state.messages = [
        {"role": "assistant", "content": "안녕하세요! TODO 관리를 도와드릴 AI 어시스턴트입니다. 어떤 도움이 필요하신가요?"}
    ]

# 스타일 적용
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 2rem;
    }
    
    .todo-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        color: white;
        padding: 1.5rem;
        border-radius: 15px;
        margin: 1rem 0;
        box-shadow: 0 4px 15px rgba(0,0,0,0.2);
    }
    
    .todo-title {
        font-size: 1.3rem;
        font-weight: bold;
        margin-bottom: 0.5rem;
    }
    
    .todo-description {
        font-size: 1rem;
        margin-bottom: 1rem;
        opacity: 0.9;
    }
    
    .todo-meta {
        display: flex;
        justify-content: space-between;
        align-items: center;
        font-size: 0.9rem;
        opacity: 0.8;
    }
    
    .priority-high { color: #ff6b6b; }
    .priority-medium { color: #feca57; }
    .priority-low { color: #48dbfb; }
    
    .status-completed { color: #00d2d3; }
    .status-pending { color: #ff9ff3; }
    
    .chat-container {
        background: #f8f9fa;
        padding: 1.5rem;
        border-radius: 15px;
        margin: 1rem 0;
    }
    
    .stats-card {
        background: white;
        padding: 1.5rem;
        border-radius: 15px;
        text-align: center;
        box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        margin: 0.5rem;
    }
    
    .server-status {
        padding: 0.5rem 1rem;
        border-radius: 10px;
        margin: 0.2rem;
        font-weight: bold;
    }
    
    .status-online {
        background-color: #d4edda;
        color: #155724;
    }
    
    .status-offline {
        background-color: #f8d7da;
        color: #721c24;
    }
</style>
""", unsafe_allow_html=True)

# API 헬퍼 함수들
def check_rag_server_health() -> bool:
    """RAG 서버 상태 확인"""
    try:
        response = requests.get(f"{RAG_SERVER_URL}/health", timeout=5)
        return response.status_code == 200
    except:
        return False

def check_spring_boot_server() -> bool:
    """Spring Boot 서버 상태 확인"""
    try:
        response = requests.get(f"{SPRING_BOOT_URL}/todos", timeout=5)
        return response.status_code == 200
    except:
        return False

def get_all_todos():
    """모든 TODO 조회"""
    try:
        response = requests.get(f"{SPRING_BOOT_URL}/todos")
        if response.status_code == 200:
            result = response.json()
            # Spring Boot API 응답 구조에 맞게 변환
            if result.get('success') and result.get('data'):
                return result['data']
            return []
        else:
            st.error(f"API 호출 실패: {response.status_code}")
            return []
    except requests.exceptions.RequestException as e:
        st.error(f"서버 연결 실패: {e}")
        return []

def get_todo_statistics():
    """TODO 통계 조회"""
    try:
        response = requests.get(f"{SPRING_BOOT_URL}/todos/statistics")
        if response.status_code == 200:
            result = response.json()
            # Spring Boot API 응답 구조에 맞게 변환
            if result.get('success') and result.get('data'):
                data = result['data']
                return {
                    'totalTodos': data.get('totalCount', 0),
                    'completedTodos': data.get('completedCount', 0),
                    'pendingTodos': data.get('pendingCount', 0),
                    'completionRate': data.get('completionRate', 0.0)
                }
        return None
    except Exception as e:
        print(f"통계 조회 오류: {e}")
        return None

def send_rag_query(query: str) -> str:
    """RAG 서버에 쿼리 전송"""
    try:
        # 새로운 API 엔드포인트 사용
        response = requests.post(
            f"{RAG_SERVER_URL}/query",
            json={"query": query},
            timeout=30
        )
        if response.status_code == 200:
            result = response.json()
            return result.get('response', '응답을 받을 수 없습니다.')
        else:
            return f"오류가 발생했습니다: {response.status_code}"
    except requests.exceptions.Timeout:
        return "응답 시간이 초과되었습니다. 다시 시도해주세요."
    except requests.exceptions.RequestException as e:
        return f"서버 연결 실패: {e}"

def format_datetime(datetime_str):
    """날짜시간 포맷팅"""
    try:
        dt = datetime.fromisoformat(datetime_str.replace('Z', '+00:00'))
        return dt.strftime("%Y-%m-%d %H:%M")
    except:
        return datetime_str

def get_priority_color(priority):
    """우선순위별 색상 반환"""
    colors = {
        'HIGH': '#ff6b6b',
        'MEDIUM': '#feca57', 
        'LOW': '#48dbfb'
    }
    return colors.get(priority, '#gray')

def display_todo_card(todo):
    """TODO 카드 표시"""
    status_text = "✅ 완료됨" if todo['completed'] else "⏳ 진행중"
    priority_text = f"🔥 {todo['priority']}" if todo['priority'] == 'HIGH' else f"⚡ {todo['priority']}" if todo['priority'] == 'MEDIUM' else f"💧 {todo['priority']}"
    
    st.markdown(f"""
    <div class="todo-card">
        <div class="todo-title">{todo['title']}</div>
        <div class="todo-description">{todo.get('description', '설명 없음')}</div>
        <div class="todo-meta">
            <span>{status_text}</span>
            <span>{priority_text}</span>
            <span>📅 {format_datetime(todo['created_at'])}</span>
        </div>
    </div>
    """, unsafe_allow_html=True)

def display_server_status():
    """서버 상태 표시"""
    rag_status = check_rag_server_health()
    spring_status = check_spring_boot_server()
    
    col1, col2 = st.columns(2)
    
    with col1:
        status_class = "status-online" if rag_status else "status-offline"
        status_text = "🟢 온라인" if rag_status else "🔴 오프라인"
        st.markdown(f'<div class="server-status {status_class}">RAG Server: {status_text}</div>', unsafe_allow_html=True)
    
    with col2:
        status_class = "status-online" if spring_status else "status-offline"
        status_text = "🟢 온라인" if spring_status else "🔴 오프라인"
        st.markdown(f'<div class="server-status {status_class}">Spring Boot: {status_text}</div>', unsafe_allow_html=True)

def main():
    # 메인 헤더
    st.markdown('<h1 class="main-header">🤖 AI TODO Assistant</h1>', unsafe_allow_html=True)
    
    # 사이드바
    with st.sidebar:
        st.header("📊 대시보드")
        
        # 서버 상태
        st.subheader("🔧 서버 상태")
        display_server_status()
        
        st.divider()
        
        # 통계 정보
        stats = get_todo_statistics()
        if stats:
            col1, col2 = st.columns(2)
            with col1:
                st.metric("총 TODO", stats['totalTodos'], delta=None)
                st.metric("완료된 TODO", stats['completedTodos'], delta=None)
            with col2:
                st.metric("진행중 TODO", stats['pendingTodos'], delta=None)
                completion_rate = round((stats['completedTodos'] / stats['totalTodos'] * 100) if stats['totalTodos'] > 0 else 0, 1)
                st.metric("완료율", f"{completion_rate}%", delta=None)
        else:
            st.info("통계 정보를 가져올 수 없습니다.")
        
        st.divider()
        
        # 필터 옵션
        st.subheader("🔍 필터")
        status_filter = st.selectbox("상태", ["전체", "완료됨", "진행중"], key="status_filter")
        priority_filter = st.selectbox("우선순위", ["전체", "HIGH", "MEDIUM", "LOW"], key="priority_filter")
    
    # 메인 영역을 두 개의 탭으로 구성
    tab1, tab2 = st.tabs(["💬 채팅", "📋 TODO 목록"])
    
    with tab1:
        st.markdown('<div class="chat-container">', unsafe_allow_html=True)
        st.markdown("### 💬 AI Assistant와 채팅하기")
        st.markdown("TODO 관련 질문이나 요청을 자유롭게 해보세요!")
        
        # 채팅 컨테이너 생성
        chat_container = st.container()
        
        # 채팅 기록을 위한 별도 컨테이너
        with chat_container:
            # 채팅 기록 표시
            for i, message in enumerate(st.session_state.messages):
                with st.chat_message(message["role"]):
                    st.markdown(message["content"])
        
        # 입력창을 맨 아래에 고정
        st.markdown("---")
        
        # AI 응답 생성중 상태 표시용 placeholder
        status_container = st.empty()
        
        # 사용자 입력을 위한 폼
        with st.form(key="chat_form", clear_on_submit=True):
            col1, col2 = st.columns([6, 1])
            with col1:
                user_input = st.text_input(
                    label="메시지 입력",
                    placeholder="메시지를 입력하세요...",
                    label_visibility="collapsed",
                    key="user_message_input"
                )
            with col2:
                submit_button = st.form_submit_button("📤 전송", use_container_width=True)
        
        # 메시지 처리
        if submit_button and user_input.strip():
            # 사용자 메시지 추가
            st.session_state.messages.append({"role": "user", "content": user_input})
            
            # AI 응답 생성중 메시지 표시 (입력창 위에 표시)
            with status_container:
                st.markdown("""
                <div style="
                    background: linear-gradient(90deg, #667eea 0%, #764ba2 100%);
                    color: white;
                    padding: 10px 20px;
                    border-radius: 25px;
                    text-align: center;
                    margin: 10px 0;
                    font-weight: bold;
                    box-shadow: 0 2px 10px rgba(0,0,0,0.2);
                    animation: pulse 1.5s ease-in-out infinite;
                ">
                    🤖 AI가 답변을 생성중입니다...
                </div>
                <style>
                @keyframes pulse {
                    0% { opacity: 0.6; }
                    50% { opacity: 1; }
                    100% { opacity: 0.6; }
                }
                </style>
                """, unsafe_allow_html=True)
                
                if check_rag_server_health():
                    response = send_rag_query(user_input)
                else:
                    response = "죄송합니다. RAG 서버가 현재 오프라인 상태입니다. 서버를 확인해주세요."
                
                # 상태 메시지 제거
                status_container.empty()
                
            st.session_state.messages.append({"role": "assistant", "content": response})
            
            # 페이지 새로고침으로 최신 채팅 표시
            st.rerun()
        
        st.markdown('</div>', unsafe_allow_html=True)
    
    with tab2:
        st.markdown("### 📋 현재 TODO 목록")
        
        # TODO 목록 가져오기
        todos = get_all_todos()
        
        if not todos:
            st.info("아직 등록된 TODO가 없습니다.")
            return
        
        # 필터링
        filtered_todos = todos
        
        if status_filter != "전체":
            if status_filter == "완료됨":
                filtered_todos = [todo for todo in filtered_todos if todo['completed']]
            else:  # 진행중
                filtered_todos = [todo for todo in filtered_todos if not todo['completed']]
        
        if priority_filter != "전체":
            filtered_todos = [todo for todo in filtered_todos if todo['priority'] == priority_filter]
        
        # TODO 카드들 표시
        if filtered_todos:
            for todo in filtered_todos:
                display_todo_card(todo)
        else:
            st.info("필터 조건에 맞는 TODO가 없습니다.")
        
        # 분석 차트
        if todos:
            st.divider()
            st.markdown("### 📊 TODO 분석")
            
            col1, col2 = st.columns(2)
            
            with col1:
                # 상태별 분포 파이 차트
                status_counts = {'완료됨': 0, '진행중': 0}
                for todo in todos:
                    if todo['completed']:
                        status_counts['완료됨'] += 1
                    else:
                        status_counts['진행중'] += 1
                
                fig_status = px.pie(
                    values=list(status_counts.values()),
                    names=list(status_counts.keys()),
                    title="상태별 분포",
                    color_discrete_map={'완료됨': '#00d2d3', '진행중': '#ff9ff3'}
                )
                fig_status.update_layout(height=400)
                st.plotly_chart(fig_status, use_container_width=True)
            
            with col2:
                # 우선순위별 분포 바 차트
                priority_counts = {'HIGH': 0, 'MEDIUM': 0, 'LOW': 0}
                for todo in todos:
                    priority_counts[todo['priority']] += 1
                
                fig_priority = px.bar(
                    x=list(priority_counts.keys()),
                    y=list(priority_counts.values()),
                    title="우선순위별 분포",
                    color=list(priority_counts.keys()),
                    color_discrete_map={'HIGH': '#ff6b6b', 'MEDIUM': '#feca57', 'LOW': '#48dbfb'}
                )
                fig_priority.update_layout(height=400, showlegend=False)
                st.plotly_chart(fig_priority, use_container_width=True)

if __name__ == "__main__":
    main()
