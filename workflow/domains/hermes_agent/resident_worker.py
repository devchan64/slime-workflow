"""공용 GPU 예약에서 3.8 서버를 유지하고 연결이 끝난 뒤 안전하게 내린다.

이 작업자는 아직 서비스 접수나 대화 경로에 연결되지 않았다. 작업 디렉터리와
release 요청의 소유권은 호출 측에서 검증해야 한다.
"""
import json
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from workflow.common.hermes_model_routing import COMPLEX_MODEL
from workflow.domains.hermes_agent.gpu_handoff_contract import (
    RESIDENT_LEASE_SOCKET,
    RESIDENT_MODEL_DRAINING,
    RESIDENT_MODEL_FAILED,
    RESIDENT_MODEL_LOADING,
    RESIDENT_MODEL_READY,
    RESIDENT_MODEL_STOPPED,
    RESIDENT_RELEASE_REQUEST,
    RESIDENT_SOCKET_NAME,
    RESIDENT_STATUS_FILENAME,
    WORKER_REQUEST_FILENAME,
)
from workflow.domains.hermes_agent.worker_event_contract import WORKER_SERVER_LOG
from workflow.common.generation_records import write_record_atomically
from workflow.common.model_prepare_process import hold_hermes_model_usage_guard
from workflow.domains.hermes_agent import worker


DFLASH_MODEL = ROOT / '.model/qwen3.8-27b-dflash2/Qwen3.8-27B-DFlash2-Q4_K_M.gguf'
DFLASH_SHA256 = 'd169ad335929adc0d77e10e2523f968f3e75f547637ad739b0a137ccde111b5f'


DFLASH_MODEL_BYTES = 1143006816


def dflash_model_present():
    try:
        return DFLASH_MODEL.is_file() and DFLASH_MODEL.stat().st_size == DFLASH_MODEL_BYTES
    except OSError:
        return False


def dflash_arguments(enabled):
    if not enabled:
        return []
    if not dflash_model_present() or worker.calculate_file_digest(DFLASH_MODEL) != DFLASH_SHA256:
        raise ValueError('DFlash2 초안 모델 파일 또는 체크섬을 확인하세요.')
    return ['--spec-type', 'draft-dflash', '--spec-draft-model', str(DFLASH_MODEL),
            '--spec-draft-ngl', 'all', '--spec-draft-n-max', '4']


def _release_requested(path, token):
    try:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1024:
            return False
        request = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False
    return request == {'token': token}


def _run_proxy(server_process, port, directory, token, offload, dflash=False, *, idle_timeout=None):
    """연결 접수를 중지하고 이미 접수된 연결이 끝난 뒤 반환한다."""
    state_path = directory / RESIDENT_STATUS_FILENAME
    lock = threading.Lock()
    state = {'active': 0, 'leases': 0}

    def publish(status):
        write_record_atomically(state_path, {'status': status, 'model': COMPLEX_MODEL,
            'worker_pid': os.getpid(), 'server_pid': server_process.pid, 'offload': offload, 'dflash': dflash})

    def relay(client):
        try:
            worker.relay_worker_model_connection(client, port)
        finally:
            with lock:
                state['active'] -= 1

    def hold_lease(client):
        try:
            with client:
                client.sendall(b'OK\n')
                while client.recv(1024):
                    pass
        except OSError:
            pass
        finally:
            with lock:
                state['leases'] -= 1

    # Linux Unix socket paths are limited to 108 bytes; this process owns its cwd.
    os.chdir(directory)
    with socket.socket(socket.AF_UNIX) as listener, socket.socket(socket.AF_UNIX) as lease_listener:
        listener.bind(RESIDENT_SOCKET_NAME)
        os.chmod(RESIDENT_SOCKET_NAME, 0o600)
        listener.listen(8)
        lease_listener.bind(RESIDENT_LEASE_SOCKET)
        os.chmod(RESIDENT_LEASE_SOCKET, 0o600)
        lease_listener.listen(8)
        draining = False
        publish(RESIDENT_MODEL_READY)
        last_use = time.monotonic()
        while True:
            if server_process.poll() is not None:
                raise RuntimeError('상주 모델 서버가 예기치 않게 종료되었습니다.')
            with lock:
                if state['leases'] or state['active']:
                    last_use = time.monotonic()
            idle = idle_timeout is not None and time.monotonic() - last_use >= idle_timeout
            if not draining and (idle or _release_requested(directory / RESIDENT_RELEASE_REQUEST, token)):
                draining = True
                lease_listener.close()
                publish(RESIDENT_MODEL_DRAINING)
            if draining:
                with lock:
                    if not state['active'] and not state['leases']:
                        return
            readable, _, _ = select.select([listener] if draining else [listener, lease_listener], [], [], .2)
            for ready_listener in readable:
                client, _ = ready_listener.accept()
                if ready_listener is lease_listener:
                    with lock:
                        state['leases'] += 1
                    threading.Thread(target=hold_lease, args=(client,), daemon=True).start()
                else:
                    with lock:
                        # 해제 중에는 기존 대화의 사용권이 있어야 새 추론 연결을 받는다.
                        if draining and not state['leases']:
                            client.close()
                            continue
                        state['active'] += 1
                    threading.Thread(target=relay, args=(client,), daemon=True).start()


def run_resident_worker(job_directory):
    directory = Path(job_directory).resolve(strict=True)
    request_path = directory / WORKER_REQUEST_FILENAME
    if request_path.is_symlink() or request_path.stat().st_size > 4096:
        raise ValueError('상주 모델 요청 형식 오류')
    request = json.loads(request_path.read_text(encoding='utf-8'))
    token = request.get('release_token') if isinstance(request, dict) else None
    if (not isinstance(request, dict) or request.get('model_profile') != COMPLEX_MODEL
            or not isinstance(token, str) or not re.fullmatch(r'[a-f0-9]{32}', token)):
        raise ValueError('상주 모델 요청 형식 오류')
    worker.wait_hermes_gpu_reservation(directory)
    with hold_hermes_model_usage_guard(ROOT, inference=True):
        if not os.access('/dev/kfd', os.R_OK | os.W_OK) or not any(os.access(path, os.R_OK | os.W_OK) for path in Path('/dev/dri').glob('renderD*')):
            raise RuntimeError('ROCm GPU 장치에 접근할 수 없습니다. CPU 모델 적재를 시작하지 않습니다.')
        worker.verify_hermes_model_integrity()
        worker.chat_runtime_mounts()
        runtime_library_paths = worker.verified_model_library_paths()
        model_server_port = worker.select_model_server_port()
        model_server_arguments = worker.build_model_server_arguments(model_server_port)
        from workflow.domains.hermes_agent.session_store import HermesSessionStore
        from workflow.domains.hermes_agent.resident_queue import DESKTOP_OWNER
        owner = request['context']['session_id']
        session = {} if owner == DESKTOP_OWNER else HermesSessionStore().read_session_record(owner)
        dflash = request.get('dflash_enabled', session.get('dflash_enabled')) is True
        model_server_arguments.extend(dflash_arguments(dflash))
        runtime_temp_directory = ROOT / '.tmp' / 'hermes-resident-runtime-tmp'
        if runtime_temp_directory.is_symlink():
            raise ValueError('상주 모델 임시 디렉터리 오류')
        runtime_temp_directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        if not runtime_temp_directory.is_dir() or runtime_temp_directory.stat().st_uid != os.geteuid():
            raise ValueError('상주 모델 임시 디렉터리 소유권 오류')
        model_server_environment = worker.build_model_server_environment(runtime_library_paths, runtime_temp_directory)
        server = None
        try:
            write_record_atomically(directory / RESIDENT_STATUS_FILENAME, {'status':RESIDENT_MODEL_LOADING, 'model':COMPLEX_MODEL, 'worker_pid':os.getpid()})
            with (directory / WORKER_SERVER_LOG).open('w', encoding='utf-8') as log:
                server = subprocess.Popen(model_server_arguments, stdout=log, stderr=subprocess.STDOUT, env=model_server_environment)
                offload = worker.wait_worker_model_ready(server, model_server_port, directory / WORKER_SERVER_LOG)
                if owner == DESKTOP_OWNER:
                    _run_proxy(server, model_server_port, directory, token, offload, dflash, idle_timeout=30)
                else:
                    _run_proxy(server, model_server_port, directory, token, offload, dflash)
            worker.stop_hermes_model_process(server)
            server = None
            write_record_atomically(directory / RESIDENT_STATUS_FILENAME, {'status':RESIDENT_MODEL_STOPPED, 'model':COMPLEX_MODEL, 'worker_pid':os.getpid()})
        except BaseException:
            write_record_atomically(directory / RESIDENT_STATUS_FILENAME, {'status':RESIDENT_MODEL_FAILED, 'model':COMPLEX_MODEL, 'worker_pid':os.getpid()})
            raise
        finally:
            if server is not None:
                worker.stop_hermes_model_process(server)
            (directory / RESIDENT_SOCKET_NAME).unlink(missing_ok=True)
            (directory / RESIDENT_LEASE_SOCKET).unlink(missing_ok=True)


if __name__ == '__main__':
    run_resident_worker(sys.argv[1])
