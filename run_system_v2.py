"""
RAG 시스템 실행 스크립트 - 개선된 아키텍처 버전
RAG Server, Webhook Proxy, Streamlit App을 순차적으로 실행
"""

import os
import sys
import time
import subprocess
import signal
import threading
from datetime import datetime
from typing import List, Optional
from queue import Queue

def print_banner():
    """시작 배너 출력"""
    print("="*60)
    print("🤖 TODO RAG Agent v2.0 - 개선된 아키텍처")
    print("="*60)
    print(f"시작 시간: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()

def check_requirements():
    """필요한 패키지들이 설치되어 있는지 확인"""
    required_packages = [
        'fastapi', 'uvicorn', 'streamlit', 'langchain', 
        'langchain-openai', 'chromadb', 'requests', 'plotly'
    ]
    
    print("📦 패키지 의존성 확인 중...")
    
    missing_packages = []
    for package in required_packages:
        try:
            __import__(package.replace('-', '_'))
            print(f"  ✅ {package}")
        except ImportError:
            print(f"  ❌ {package}")
            missing_packages.append(package)
    
    if missing_packages:
        print(f"\n🚨 누락된 패키지: {', '.join(missing_packages)}")
        print("다음 명령어로 설치하세요:")
        print(f"pip install {' '.join(missing_packages)}")
        return False
    
    print("✅ 모든 패키지가 설치되어 있습니다.\n")
    return True

def check_existing_processes():
    """기존 RAG 프로세스 확인"""
    try:
        import psutil
        
        patterns = ['rag_server.py', 'webhook_proxy.py', 'app_v2.py', 'streamlit run app_v2.py']
        existing_processes = []
        
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                cmdline = ' '.join(proc.info['cmdline']) if proc.info['cmdline'] else ''
                
                for pattern in patterns:
                    if pattern in cmdline:
                        existing_processes.append({
                            'pid': proc.info['pid'],
                            'name': proc.info['name'],
                            'pattern': pattern
                        })
                        break
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        
        if existing_processes:
            print("⚠️ 이미 실행 중인 RAG 프로세스가 발견되었습니다:")
            for proc in existing_processes:
                print(f"  - PID {proc['pid']}: {proc['pattern']}")
            print()
            return True
        
        return False
        
    except Exception as e:
        print(f"⚠️ 프로세스 확인 중 오류: {e}")
        return False

def cleanup_existing_processes():
    """기존 프로세스 정리"""
    try:
        import psutil
        
        print("🧹 기존 프로세스 정리 중...")
        
        patterns = ['rag_server.py', 'webhook_proxy.py', 'app_v2.py', 'streamlit run app_v2.py']
        killed_count = 0
        
        for proc in psutil.process_iter(['pid', 'name', 'cmdline']):
            try:
                cmdline = ' '.join(proc.info['cmdline']) if proc.info['cmdline'] else ''
                
                for pattern in patterns:
                    if pattern in cmdline:
                        try:
                            psutil.Process(proc.info['pid']).terminate()
                            killed_count += 1
                            print(f"  ✅ {pattern} 종료: PID {proc.info['pid']}")
                        except (psutil.NoSuchProcess, psutil.AccessDenied):
                            pass
                        break
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                continue
        
        if killed_count > 0:
            print(f"✅ {killed_count}개 프로세스 정리 완료")
            time.sleep(3)  # 종료 대기
        else:
            print("ℹ️ 정리할 프로세스가 없습니다")
        
        print()
        
    except Exception as e:
        print(f"❌ 기존 프로세스 정리 실패: {e}")
        print("📝 force_cleanup.py를 사용하여 수동으로 정리하세요")
        print()

def check_env_file():
    """환경변수 파일 확인"""
    print("🔐 환경변수 확인 중...")
    
    if not os.path.exists('.env'):
        print("❌ .env 파일이 없습니다.")
        print("📝 .env.example을 참고하여 .env 파일을 생성하세요.")
        return False
    
    # OPENAI_API_KEY 확인
    with open('.env', 'r', encoding='utf-8') as f:
        env_content = f.read()
        if 'OPENAI_API_KEY=' in env_content and 'YOUR_API_KEY' not in env_content:
            print("✅ 환경변수 설정이 확인되었습니다.\n")
            return True
        else:
            print("❌ OPENAI_API_KEY가 올바르게 설정되지 않았습니다.")
            print("📝 .env 파일에서 OPENAI_API_KEY를 설정하세요.")
            return False

class ProcessManager:
    """프로세스 관리 클래스 - 실시간 로그 모니터링 기능 추가"""
    
    def __init__(self):
        self.processes: List[subprocess.Popen] = []
        self.process_names: List[str] = []
        self.log_threads: List[threading.Thread] = []
        self.log_queues: List[Queue] = []
        self.stop_logging = False
    
    def _log_reader(self, pipe, queue, name):
        """프로세스 로그를 읽어서 큐에 저장"""
        try:
            for line in iter(pipe.readline, b''):
                if self.stop_logging:
                    break
                decoded_line = line.decode('utf-8', errors='ignore').strip()
                if decoded_line:
                    timestamp = datetime.now().strftime('%H:%M:%S')
                    queue.put(f"[{timestamp}] [{name}] {decoded_line}")
        except Exception as e:
            pass
        finally:
            pipe.close()
    
    def _display_logs(self):
        """로그를 실시간으로 출력"""
        while not self.stop_logging:
            displayed_any = False
            for i, queue in enumerate(self.log_queues):
                try:
                    while not queue.empty():
                        log_line = queue.get_nowait()
                        print(log_line)
                        displayed_any = True
                except:
                    pass
            
            if not displayed_any:
                time.sleep(0.1)
    
    def start_process(self, name: str, command: List[str], wait_time: int = 3) -> bool:
        """프로세스 시작 및 로그 모니터링 설정"""
        try:
            print(f"\n🚀 {name} 시작 중...")
            
            # Windows에서는 창이 뜨지 않도록 설정
            if os.name == 'nt':  # Windows
                process = subprocess.Popen(
                    command,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    bufsize=1,
                    universal_newlines=False
                )
            else:  # Linux/Mac
                process = subprocess.Popen(
                    command,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    bufsize=1,
                    universal_newlines=False
                )
            
            self.processes.append(process)
            self.process_names.append(name)
            
            # 로그 모니터링 설정
            log_queue = Queue()
            self.log_queues.append(log_queue)
            
            log_thread = threading.Thread(
                target=self._log_reader,
                args=(process.stdout, log_queue, name),
                daemon=True
            )
            log_thread.start()
            self.log_threads.append(log_thread)
            
            print(f"✅ {name} 시작됨 (PID: {process.pid})")
            
            # 프로세스가 안정화될 때까지 대기
            time.sleep(wait_time)
            
            # 프로세스가 살아있는지 확인
            if process.poll() is None:
                print(f"✅ {name} 정상 실행 중")
                return True
            else:
                print(f"❌ {name} 시작 실패")
                return False
                
        except Exception as e:
            print(f"❌ {name} 시작 실패: {e}")
            return False
    
    def start_log_display(self):
        """로그 디스플레이 시작"""
        if not self.stop_logging:
            display_thread = threading.Thread(target=self._display_logs, daemon=True)
            display_thread.start()
            print("\n📊 실시간 로그 모니터링 시작...\n")
    
    def stop_all_processes(self):
        """모든 프로세스 종료 및 리소스 정리 - 강화된 버전"""
        print("\n\n🛑 프로세스 종료 중...")
        
        # 로그 모니터링 중지
        self.stop_logging = True
        
        # Vector Service 정리 먼저 수행
        self._cleanup_vector_service()
        
        # 1단계: 정상 종료 시도
        print("  📤 1단계: 정상 종료 신호 전송...")
        for i, process in enumerate(self.processes):
            if process.poll() is None:
                name = self.process_names[i] if i < len(self.process_names) else f"Process-{i}"
                try:
                    # Windows에서는 Ctrl+C 신호 전송
                    if os.name == 'nt':
                        process.send_signal(signal.CTRL_C_EVENT)
                    else:
                        process.terminate()
                    print(f"    📤 {name} 종료 신호 전송됨")
                except Exception as e:
                    print(f"    ⚠️ {name} 신호 전송 실패: {e}")
        
        # 2단계: 종료 대기 (충분한 시간)
        print("  ⏳ 2단계: 프로세스 종료 대기 (12초)...")
        time.sleep(12)
        
        # 3단계: 강제 종료
        print("  💥 3단계: 강제 종료...")
        for i, process in enumerate(self.processes):
            if process.poll() is None:
                name = self.process_names[i] if i < len(self.process_names) else f"Process-{i}"
                try:
                    if os.name == 'nt':  # Windows
                        # 프로세스 트리 전체 강제 종료
                        subprocess.run(['taskkill', '/F', '/T', '/PID', str(process.pid)], 
                                     capture_output=True, check=False)
                        print(f"    💥 {name} 강제 종료됨 (Windows taskkill)")
                    else:  # Linux/Mac
                        process.kill()
                        process.wait(timeout=5)
                        print(f"    💥 {name} 강제 종료됨")
                except Exception as e:
                    print(f"    ❌ {name} 강제 종료 실패: {e}")
        
        # 4단계: 좀비 프로세스 정리
        self._cleanup_zombie_processes()
        
        # 5단계: 추가 리소스 정리
        self._cleanup_resources()
        
        print("✅ 모든 프로세스가 종료되었습니다.")
    
    def _cleanup_vector_service(self):
        """Vector Service 리소스 정리"""
        try:
            print("  🧹 Vector Service 정리 중...")
            
            # 전역 Vector Service 정리
            try:
                from vector_service import cleanup_global_vector_service
                cleanup_global_vector_service()
                print("    ✅ Vector Service 정리 완료")
            except Exception as e:
                print(f"    ⚠️ Vector Service 정리 중 오류: {e}")
            
            # 강제 가비지 컬렉션
            import gc
            gc.collect()
            
        except Exception as e:
            print(f"    ❌ Vector Service 정리 실패: {e}")
    
    def _cleanup_zombie_processes(self):
        """좀비 프로세스 정리"""
        try:
            print("  🧟 4단계: 좀비 프로세스 정리...")
            
            current_pid = os.getpid()
            zombie_count = 0
            
            import psutil
            for proc in psutil.process_iter(['pid', 'ppid', 'cmdline']):
                try:
                    # 현재 스크립트의 자식 프로세스들 찾기
                    if proc.info['ppid'] == current_pid:
                        cmdline = ' '.join(proc.info['cmdline']) if proc.info['cmdline'] else ''
                        if any(x in cmdline for x in ['rag_server', 'streamlit', 'uvicorn', 'app_v2']):
                            try:
                                psutil.Process(proc.info['pid']).kill()
                                zombie_count += 1
                                print(f"    🧟 좀비 프로세스 정리: PID {proc.info['pid']}")
                            except:
                                pass
                except:
                    continue
            
            if zombie_count > 0:
                print(f"    ✅ {zombie_count}개 좀비 프로세스 정리됨")
            else:
                print("    ℹ️ 좀비 프로세스가 없습니다")
                
        except Exception as e:
            print(f"    ❌ 좀비 프로세스 정리 실패: {e}")
    
    def _cleanup_resources(self):
        """추가 리소스 정리 - 강화된 버전"""
        try:
            print("  🧹 5단계: 추가 리소스 정리 중...")
            
            # ChromaDB 파일 핸들 정리
            self._cleanup_file_handles()
            
            # Windows에서 Chroma DB 파일 락 해제를 위한 대기
            if os.name == 'nt':
                time.sleep(5)  # 3초 → 5초로 증가
            
            # 메모리 정리
            import gc
            gc.collect()
            
            # 포트 사용 상황 확인
            self._check_ports()
            
            print("    ✅ 리소스 정리 완료")
            
        except Exception as e:
            print(f"    ⚠️ 리소스 정리 중 오류: {e}")
    
    def _cleanup_file_handles(self):
        """파일 핸들 정리 (ChromaDB 관련)"""
        try:
            import psutil
            
            chroma_files = [
                'chroma.sqlite3',
                'chroma.sqlite3-wal', 
                'chroma.sqlite3-shm'
            ]
            
            processes_to_kill = []
            
            for proc in psutil.process_iter(['pid', 'name', 'open_files']):
                try:
                    if proc.info['open_files']:
                        for file_info in proc.info['open_files']:
                            file_path = file_info.path.replace('\\', '/')
                            
                            for chroma_file in chroma_files:
                                if chroma_file in file_path and 'todo-rag-agent' in file_path:
                                    processes_to_kill.append(proc.info['pid'])
                                    break
                except (psutil.AccessDenied, psutil.NoSuchProcess):
                    continue
            
            # 파일을 열고 있는 프로세스들 종료
            killed_count = 0
            for pid in set(processes_to_kill):  # 중복 제거
                try:
                    psutil.Process(pid).kill()
                    killed_count += 1
                    print(f"    🔒 파일 핸들 프로세스 종료: PID {pid}")
                except:
                    pass
            
            if killed_count > 0:
                print(f"    ✅ {killed_count}개 파일 핸들 프로세스 정리됨")
                time.sleep(2)  # 파일 락 해제 대기
                
        except Exception as e:
            print(f"    ⚠️ 파일 핸들 정리 중 오류: {e}")
    
    def _check_ports(self):
        """포트 사용 상황 확인"""
        try:
            import psutil
            
            target_ports = [8000, 8501, 5000]  # RAG Server, Streamlit, Webhook
            open_ports = []
            
            for port in target_ports:
                for conn in psutil.net_connections():
                    if conn.laddr.port == port and conn.status == 'LISTEN':
                        open_ports.append(port)
                        break
            
            if open_ports:
                print(f"    ⚠️ 아직 사용 중인 포트: {open_ports}")
                print(f"    📝 force_cleanup.py를 실행하여 완전히 정리하세요")
            else:
                print(f"    ✅ 모든 포트가 해제됨")
                
        except Exception as e:
            print(f"    ⚠️ 포트 확인 중 오류: {e}")

def main():
    """메인 실행 함수"""
    print_banner()
    
    # 기존 프로세스 확인 및 정리 제안
    if check_existing_processes():
        response = input("프로세스를 정리하고 계속하시겠습니까? [Y/n]: ")
        if response.lower() not in ['n', 'no']:
            cleanup_existing_processes()
        else:
            print("❌ 사용자가 시스템 시작을 취소했습니다.")
            return False
    
    # 필요 조건 확인
    if not check_requirements():
        print("❌ 패키지 의존성 확인에 실패했습니다.")
        return False
    
    if not check_env_file():
        print("❌ 환경변수 설정 확인에 실패했습니다.")
        return False
    
    # 프로세스 매니저 초기화
    manager = ProcessManager()
    
    # 신호 핸들러 등록 (Ctrl+C 처리)
    def signal_handler(signum, frame):
        print("\n\n🛑 종료 신호 받음...")
        manager.stop_all_processes()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        # 1. RAG Server 시작 (포트 8000)
        print("1️⃣ RAG Server 시작...")
        rag_success = manager.start_process(
            "RAG Server",
            [sys.executable, "rag_server.py"],
            wait_time=5
        )
        
        if not rag_success:
            print("❌ RAG Server 시작에 실패했습니다.")
            return False
        
        # 2. Webhook Proxy 시작 (포트 5000)
        print("\n2️⃣ Webhook Proxy 시작...")
        webhook_success = manager.start_process(
            "Webhook Proxy",
            [sys.executable, "webhook_proxy.py"],
            wait_time=3
        )
        
        if not webhook_success:
            print("❌ Webhook Proxy 시작에 실패했습니다.")
            return False
        
        # 3. Streamlit App 시작 (포트 8501)
        print("\n3️⃣ Streamlit App 시작...")
        streamlit_success = manager.start_process(
            "Streamlit App",
            [sys.executable, "-m", "streamlit", "run", "app_v2.py", "--server.port=8501", "--logger.level=info"],
            wait_time=5
        )
        
        if not streamlit_success:
            print("❌ Streamlit App 시작에 실패했습니다.")
            return False
        
        # 로그 모니터링 시작
        manager.start_log_display()
        
        # 시작 완료 메시지
        print("\n" + "="*60)
        print("🎉 TODO RAG Agent v2.0 시스템이 성공적으로 시작되었습니다!")
        print("="*60)
        print()
        print("📋 실행 중인 서비스:")
        print("  🤖 RAG Server      : http://localhost:8000")
        print("  🔗 Webhook Proxy   : http://localhost:5000")
        print("  🌐 Streamlit App   : http://localhost:8501")
        print()
        print("📘 사용법:")
        print("  1. http://localhost:8501 에서 Streamlit 앱 사용")
        print("  2. http://localhost:8000/docs 에서 RAG API 문서 확인")
        print("  3. Spring Boot 서버(8080)도 함께 실행하세요")
        print()
        print("🛑 종료: Ctrl+C를 누르세요")
        print("="*60)
        
        # 프로세스들이 실행되는 동안 대기
        while True:
            time.sleep(1)
            
            # 프로세스가 죽었는지 확인
            for i, process in enumerate(manager.processes):
                if process.poll() is not None:
                    name = manager.process_names[i] if i < len(manager.process_names) else f"Process-{i}"
                    print(f"\n❌ {name}이 예상치 못하게 종료되었습니다!")
                    manager.stop_all_processes()
                    return False
    
    except KeyboardInterrupt:
        print("\n\n🛑 사용자가 종료를 요청했습니다...")
        manager.stop_all_processes()
        return True
    
    except Exception as e:
        print(f"\n❌ 시스템 실행 중 오류 발생: {e}")
        manager.stop_all_processes()
        return False

if __name__ == "__main__":
    try:
        success = main()
        
        if success:
            print("\n" + "="*60)
            print("✅ TODO RAG Agent v2.0 시스템이 정상적으로 종료되었습니다.")
            print("\n📝 참고:")
            print("  - 프로세스가 완전히 종료되지 않았다면 'python force_cleanup.py'를 실행하세요")
            print("  - 다시 시작하려면 'python run_system_v2.py'를 실행하세요")
            print("="*60)
        else:
            print("\n" + "="*60)
            print("❌ TODO RAG Agent v2.0 시스템 실행에 실패했습니다.")
            print("\n🔧 해결 방법:")
            print("  1. 'python force_cleanup.py'로 기존 프로세스 정리")
            print("  2. 환경변수 .env 파일 확인")
            print("  3. 필수 패키지 설치: pip install -r requirements_v2.txt")
            print("  4. 관리자 권한으로 실행")
            print("="*60)
        
        sys.exit(0 if success else 1)
        
    except KeyboardInterrupt:
        print("\n\n🛑 사용자가 시스템을 중단했습니다.")
        print("🧹 프로세스 정리를 위해 'python force_cleanup.py'를 실행하세요.")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ 예상치 못한 오류 발생: {e}")
        print("🧹 프로세스 정리를 위해 'python force_cleanup.py'를 실행하세요.")
        sys.exit(1)
