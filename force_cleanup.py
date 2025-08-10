#!/usr/bin/env python3
"""
강력한 프로세스 정리 스크립트
TODO RAG Agent 관련 모든 프로세스와 리소스를 완전히 정리합니다.
"""

import os
import sys
import time
import psutil
import signal
import shutil
import subprocess
from pathlib import Path

def print_banner():
    print("=" * 60)
    print("💥 TODO RAG Agent - 강력한 정리 도구")
    print("=" * 60)

def find_all_related_processes():
    """모든 관련 프로세스 찾기"""
    related_processes = []
    
    # 검색 패턴들
    patterns = [
        'rag_server.py',
        'webhook_proxy.py', 
        'app_v2.py',
        'streamlit run app_v2.py',
        'uvicorn',
        'fastapi',
        'chroma',
        'chromadb'
    ]
    
    try:
        for proc in psutil.process_iter(['pid', 'name', 'cmdline', 'exe']):
            try:
                cmdline = ' '.join(proc.info['cmdline']) if proc.info['cmdline'] else ''
                name = proc.info['name'].lower()
                
                # todo-rag-agent 폴더와 관련된 프로세스 찾기
                if 'todo-rag-agent' in cmdline:
                    related_processes.append({
                        'pid': proc.info['pid'],
                        'name': proc.info['name'],
                        'cmdline': cmdline[:100] + '...' if len(cmdline) > 100 else cmdline,
                        'category': 'todo-rag-agent'
                    })
                    continue
                
                # 패턴 매칭
                for pattern in patterns:
                    if pattern.lower() in cmdline.lower() or pattern.lower() in name:
                        # 중복 제거
                        existing_pids = [p['pid'] for p in related_processes]
                        if proc.info['pid'] not in existing_pids:
                            related_processes.append({
                                'pid': proc.info['pid'],
                                'name': proc.info['name'],
                                'cmdline': cmdline[:100] + '...' if len(cmdline) > 100 else cmdline,
                                'category': pattern
                            })
                        break
                        
            except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
                continue
                
    except Exception as e:
        print(f"⚠️ 프로세스 검색 중 오류: {e}")
    
    return related_processes

def kill_process_forcefully(pid, name):
    """프로세스 강제 종료 (Windows/Linux 호환)"""
    try:
        proc = psutil.Process(pid)
        
        # 1단계: 정상 종료 시도
        try:
            proc.terminate()
            proc.wait(timeout=3)
            print(f"  ✅ {name} (PID: {pid}) 정상 종료됨")
            return True
        except psutil.TimeoutExpired:
            pass
        
        # 2단계: 강제 종료
        try:
            if os.name == 'nt':  # Windows
                # Windows에서 프로세스 트리 전체 종료
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(pid)], 
                             capture_output=True, check=False)
            else:  # Linux/Mac
                proc.kill()
            
            proc.wait(timeout=5)
            print(f"  💥 {name} (PID: {pid}) 강제 종료됨")
            return True
            
        except psutil.TimeoutExpired:
            print(f"  ❌ {name} (PID: {pid}) 종료 실패 - 시스템 프로세스일 수 있음")
            return False
            
    except psutil.NoSuchProcess:
        print(f"  ℹ️ {name} (PID: {pid}) 이미 종료됨")
        return True
    except psutil.AccessDenied:
        print(f"  ⚠️ {name} (PID: {pid}) 권한 부족 - 관리자 권한이 필요할 수 있음")
        return False
    except Exception as e:
        print(f"  ❌ {name} (PID: {pid}) 종료 실패: {e}")
        return False

def force_close_file_handles():
    """파일 핸들 강제 종료 (ChromaDB 관련)"""
    print("🔒 ChromaDB 파일 핸들 정리 중...")
    
    try:
        chroma_files = [
            './chroma_db/chroma.sqlite3',
            './chroma_db/chroma.sqlite3-wal',
            './chroma_db/chroma.sqlite3-shm'
        ]
        
        processes_to_kill = []
        
        for proc in psutil.process_iter(['pid', 'name', 'open_files']):
            try:
                if proc.info['open_files']:
                    for file_info in proc.info['open_files']:
                        file_path = file_info.path.replace('\\', '/')
                        
                        for chroma_file in chroma_files:
                            if chroma_file.replace('./', '') in file_path:
                                processes_to_kill.append({
                                    'pid': proc.info['pid'],
                                    'name': proc.info['name'],
                                    'file': file_path
                                })
                                break
            except (psutil.AccessDenied, psutil.NoSuchProcess):
                continue
        
        # 파일을 열고 있는 프로세스들 종료
        killed_count = 0
        for proc_info in processes_to_kill:
            try:
                psutil.Process(proc_info['pid']).kill()
                print(f"  💥 파일 핸들 프로세스 종료: PID {proc_info['pid']} ({proc_info['file']})")
                killed_count += 1
            except:
                pass
        
        if killed_count > 0:
            print(f"  ✅ {killed_count}개 파일 핸들 프로세스 정리됨")
            time.sleep(3)  # 파일 락 해제 대기
        else:
            print("  ℹ️ ChromaDB 파일을 열고 있는 프로세스가 없습니다")
            
    except Exception as e:
        print(f"  ⚠️ 파일 핸들 정리 중 오류: {e}")

def cleanup_chroma_db(force=False):
    """ChromaDB 디렉토리 정리"""
    chroma_dirs = ['./chroma_db', 'chroma_db']
    
    for chroma_dir in chroma_dirs:
        if os.path.exists(chroma_dir):
            print(f"🗑️ {chroma_dir} 정리 중...")
            
            try:
                # Windows에서 파일 락 해제를 위한 추가 대기
                if os.name == 'nt':
                    time.sleep(2)
                
                if force:
                    # 강제 삭제
                    shutil.rmtree(chroma_dir, ignore_errors=True)
                    print(f"  ✅ {chroma_dir} 강제 삭제됨")
                else:
                    # 락 파일만 정리
                    for root, dirs, files in os.walk(chroma_dir):
                        for file in files:
                            if file.endswith(('.lock', '.tmp', '-wal', '-shm')):
                                file_path = os.path.join(root, file)
                                try:
                                    os.remove(file_path)
                                    print(f"  ✅ 정리: {file}")
                                except Exception as e:
                                    print(f"  ⚠️ 정리 실패: {file} - {e}")
                    
                    print(f"  ✅ {chroma_dir} 락 파일 정리 완료")
                    
            except Exception as e:
                print(f"  ❌ {chroma_dir} 정리 실패: {e}")

def check_ports():
    """관련 포트 사용 상황 확인"""
    print("🔌 포트 사용 상황 확인 중...")
    
    target_ports = [8000, 8501, 5000, 8080]  # RAG Server, Streamlit, Webhook, Spring Boot
    
    for port in target_ports:
        try:
            for conn in psutil.net_connections():
                if conn.laddr.port == port and conn.status == 'LISTEN':
                    try:
                        proc = psutil.Process(conn.pid)
                        print(f"  ⚠️ 포트 {port}: PID {conn.pid} ({proc.name()})")
                    except:
                        print(f"  ⚠️ 포트 {port}: PID {conn.pid} (프로세스 정보 없음)")
                    break
            else:
                print(f"  ✅ 포트 {port}: 사용 가능")
        except:
            print(f"  ❓ 포트 {port}: 확인 불가")

def comprehensive_cleanup():
    """종합적인 정리 실행"""
    print_banner()
    
    print("🔍 1단계: 관련 프로세스 검색 중...")
    processes = find_all_related_processes()
    
    if processes:
        print(f"\n⚠️ {len(processes)}개의 관련 프로세스가 발견되었습니다:")
        
        # 카테고리별로 그룹화
        categories = {}
        for proc in processes:
            category = proc['category']
            if category not in categories:
                categories[category] = []
            categories[category].append(proc)
        
        for category, proc_list in categories.items():
            print(f"\n📂 {category}:")
            for proc in proc_list:
                print(f"  - PID {proc['pid']}: {proc['name']} ({proc['cmdline']})")
        
        print("\n💥 2단계: 프로세스 강제 종료 중...")
        
        killed_count = 0
        for proc in processes:
            if kill_process_forcefully(proc['pid'], proc['name']):
                killed_count += 1
        
        print(f"\n✅ {killed_count}/{len(processes)}개 프로세스 정리 완료")
        
        # 프로세스 종료 후 대기
        time.sleep(2)
        
    else:
        print("✅ 실행 중인 관련 프로세스가 없습니다.")
    
    # 파일 핸들 정리
    print(f"\n🔒 3단계: 파일 핸들 정리...")
    force_close_file_handles()
    
    # ChromaDB 정리
    print(f"\n🧹 4단계: ChromaDB 리소스 정리...")
    cleanup_chroma_db(force=False)
    
    # 포트 상황 확인
    print(f"\n🔌 5단계: 포트 상황 확인...")
    check_ports()
    
    print(f"\n🎉 정리 완료!")
    print("="*60)

def nuclear_cleanup():
    """핵폭탄급 정리 (모든 것 삭제)"""
    print("🚨 핵폭탄급 정리 모드")
    print("⚠️ 경고: ChromaDB의 모든 데이터가 삭제됩니다!")
    
    response = input("정말로 계속하시겠습니까? (YES를 입력하세요): ")
    if response != "YES":
        print("❌ 취소되었습니다.")
        return
    
    print("\n💥 핵폭탄급 정리 시작...")
    
    # 1. 모든 관련 프로세스 강제 종료
    processes = find_all_related_processes()
    for proc in processes:
        kill_process_forcefully(proc['pid'], proc['name'])
    
    # 2. 파일 핸들 강제 정리
    force_close_file_handles()
    
    # 3. ChromaDB 완전 삭제
    time.sleep(3)
    cleanup_chroma_db(force=True)
    
    # 4. Python 프로세스 중 관련된 것들 정리
    if os.name == 'nt':  # Windows
        subprocess.run(['taskkill', '/F', '/IM', 'python.exe', '/FI', 'WINDOWTITLE eq *rag*'], 
                      capture_output=True, check=False)
    
    print("☢️ 핵폭탄급 정리 완료!")

def main():
    if len(sys.argv) > 1 and sys.argv[1] == "--nuclear":
        nuclear_cleanup()
    else:
        comprehensive_cleanup()
        
        print("\n🔧 추가 옵션:")
        print("1. 일반 정리 완료 ✅")
        print("2. 핵폭탄급 정리 (모든 데이터 삭제)")
        print("3. 종료")
        
        choice = input("\n선택하세요 [1-3]: ")
        
        if choice == "2":
            nuclear_cleanup()

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n🛑 사용자가 중단했습니다.")
    except Exception as e:
        print(f"\n❌ 오류 발생: {e}")
        print("\n💡 관리자 권한으로 실행해보세요:")
        if os.name == 'nt':
            print("  우클릭 → '관리자 권한으로 실행'")
        else:
            print("  sudo python force_cleanup.py")
