#!/usr/bin/env python3
"""
좀비 프로세스 및 Chroma DB 락 정리 스크립트
TODO RAG Agent 시스템 종료 후 남은 좀비 프로세스들을 정리합니다.
"""

import os
import sys
import time
import psutil
import shutil
from pathlib import Path

def find_rag_processes():
    """모든 RAG 및 Chroma 관련 프로세스 찾기"""
    rag_processes = []
    
    try:
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                cmdline = ' '.join(proc.info['cmdline']) if proc.info['cmdline'] else ''
                
                # RAG 및 Chroma 관련 프로세스 패턴
                rag_patterns = [
                    'rag_server.py',
                    'webhook_proxy.py', 
                    'app_v2.py',
                    'streamlit run app_v2.py',
                    'uvicorn',
                    'fastapi',
                    'chroma',
                    'chromadb',
                    'sqlite',
                    'python.*todo-rag-agent'  # Python 프로세스 중 todo-rag-agent 폴더에서 실행된 것
                ]
                
                for pattern in rag_patterns:
                    if pattern.lower() in cmdline.lower():
                        # 중복 제거
                        existing_pids = [p['pid'] for p in rag_processes]
                        if proc.info['pid'] not in existing_pids:
                            rag_processes.append({
                                'pid': proc.info['pid'],
                                'name': proc.info['name'],
                                'cmdline': cmdline
                            })
                        break
                        
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
                
    except Exception as e:
        print(f"프로세스 검색 중 오류: {e}")
    
    return rag_processes

def kill_process(pid, name):
    """프로세스 강제 종료"""
    try:
        proc = psutil.Process(pid)
        
        # 정상 종료 시도
        proc.terminate()
        
        # 5초 대기
        try:
            proc.wait(timeout=5)
            print(f"  ✅ {name} (PID: {pid}) 정상 종료됨")
            return True
        except psutil.TimeoutExpired:
            # 강제 종료
            proc.kill()
            print(f"  🔥 {name} (PID: {pid}) 강제 종료됨")
            return True
            
    except psutil.NoSuchProcess:
        print(f"  ℹ️ {name} (PID: {pid}) 이미 종료됨")
        return True
    except psutil.AccessDenied:
        print(f"  ❌ {name} (PID: {pid}) 권한 없음")
        return False
    except Exception as e:
        print(f"  ❌ {name} (PID: {pid}) 종료 실패: {e}")
        return False

def cleanup_chroma_locks():
    """Chroma DB 락 파일 정리"""
    try:
        chroma_dirs = ["./chroma_db", "chroma_db"]
        
        for chroma_dir in chroma_dirs:
            if os.path.exists(chroma_dir):
                print(f"🧹 Chroma DB 디렉토리 정리 중: {chroma_dir}")
                
                try:
                    # Windows에서 파일 락 해제 대기
                    if os.name == 'nt':
                        time.sleep(2)
                    
                    # 락 파일 찾기 및 삭제
                    for root, dirs, files in os.walk(chroma_dir):
                        for file in files:
                            if file.endswith('.lock') or file.endswith('.tmp'):
                                lock_file = os.path.join(root, file)
                                try:
                                    os.remove(lock_file)
                                    print(f"  ✅ 락 파일 삭제: {lock_file}")
                                except Exception as e:
                                    print(f"  ⚠️ 락 파일 삭제 실패: {lock_file} - {e}")
                    
                    print(f"  ✅ {chroma_dir} 정리 완료")
                    
                except Exception as e:
                    print(f"  ⚠️ {chroma_dir} 정리 중 오류: {e}")
        
        print("✅ Chroma DB 락 정리 완료")
        
    except Exception as e:
        print(f"❌ Chroma DB 정리 중 오류: {e}")

def force_kill_chroma_processes():
    """
Chroma 및 SQLite 관련 프로세스 강제 종료
    """
    try:
        print("🔥 Chroma/SQLite 관련 프로세스 강제 종료 중...")
        
        killed_count = 0
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                cmdline = ' '.join(proc.info['cmdline']) if proc.info['cmdline'] else ''
                name = proc.info['name'].lower()
                
                # Chroma/SQLite 관련 프로세스 패턴
                if any(pattern in cmdline.lower() or pattern in name for pattern in [
                    'chroma', 'chromadb', 'sqlite', '.db', 'python.exe'
                ]) and 'todo-rag-agent' in cmdline:
                    
                    print(f"  찾은 프로세스: PID {proc.info['pid']} - {name}")
                    
                    try:
                        psutil.Process(proc.info['pid']).kill()
                        killed_count += 1
                        print(f"  ✅ 강제 종료: PID {proc.info['pid']}")
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        pass
                        
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        
        if killed_count > 0:
            print(f"  ✅ {killed_count}개 Chroma 관련 프로세스 종료")
            # 프로세스 종료 후 대기
            time.sleep(3)
        else:
            print("  ℹ️ Chroma 관련 프로세스가 없습니다")
            
    except Exception as e:
        print(f"  ❌ Chroma 프로세스 정리 중 오류: {e}")
    """Chroma DB 전체 디렉토리 삭제 (강제 정리)"""
    try:
        response = input("\n⚠️  Chroma DB 디렉토리를 완전히 삭제하시겠습니까? (모든 벡터 데이터가 삭제됩니다) [y/N]: ")
        
        if response.lower() in ['y', 'yes']:
            chroma_dirs = ["./chroma_db", "chroma_db"]
            
            for chroma_dir in chroma_dirs:
                if os.path.exists(chroma_dir):
                    print(f"🗑️ {chroma_dir} 삭제 중...")
                    
                    try:
                        # Windows에서 파일 락 해제 대기
                        if os.name == 'nt':
                            time.sleep(3)
                        
                        shutil.rmtree(chroma_dir)
                        print(f"  ✅ {chroma_dir} 삭제 완료")
                        
                    except Exception as e:
                        print(f"  ❌ {chroma_dir} 삭제 실패: {e}")
                        print(f"  📝 수동으로 삭제해주세요: {os.path.abspath(chroma_dir)}")
            
            print("✅ Chroma DB 강제 정리 완료")
        else:
            print("❌ 사용자가 취소했습니다.")
            
    except Exception as e:
        print(f"❌ 강제 정리 중 오류: {e}")

def main():
    """메인 정리 함수"""
    print("="*60)
    print("🧹 TODO RAG Agent - 좀비 프로세스 정리 도구")
    print("="*60)
    print()
    
    # 1. RAG 관련 프로세스 찾기
    print("🔍 RAG 관련 프로세스 검색 중...")
    rag_processes = find_rag_processes()
    
    if rag_processes:
        print(f"⚠️  {len(rag_processes)}개의 RAG 관련 프로세스가 발견되었습니다:")
        for proc in rag_processes:
            print(f"  - PID {proc['pid']}: {proc['name']} ({proc['cmdline'][:80]}...)")
        
        print()
        response = input("💥 이 프로세스들을 종료하시겠습니까? [Y/n]: ")
        
        if response.lower() not in ['n', 'no']:
            print("\n💥 프로세스 종료 중...")
            
            killed_count = 0
            for proc in rag_processes:
                if kill_process(proc['pid'], proc['name']):
                    killed_count += 1
            
            print(f"\n✅ {killed_count}/{len(rag_processes)}개 프로세스 정리 완료")
        else:
            print("❌ 사용자가 프로세스 종료를 취소했습니다.")
    else:
        print("✅ 실행 중인 RAG 관련 프로세스가 없습니다.")
    
    print()
    
    # 2. Chroma DB 락 정리
    print("🧹 Chroma DB 락 정리 중...")
    cleanup_chroma_locks()
    
    print()
    
    # 3. 강제 정리 옵션
    print("💣 추가 옵션:")
    print("1. 범용 정리 (완료)")
    print("2. Chroma DB 전체 삭제 (강제 정리)")
    print("3. 종료")
    
    choice = input("\n선택하세요 [1-3]: ")
    
    if choice == "2":
        force_cleanup_chroma()
    elif choice == "3":
        pass
    else:
        print("✅ 범용 정리가 완료되었습니다.")
    
    print()
    print("🚀 정리 완료! 이제 run_system_v2.py를 다시 실행할 수 있습니다.")
    print("="*60)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n\n🛑 사용자가 중단했습니다.")
    except Exception as e:
        print(f"\n❌ 오류 발생: {e}")
