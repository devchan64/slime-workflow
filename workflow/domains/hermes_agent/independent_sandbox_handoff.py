"""게이트웨이가 기동한 bubblewrap의 일회성 인증 핸드오프.

이 함수는 프로세스 생성·격리 마운트·종료·재시작을 수행하지 않는다.
info_fd는 해당 Popen의 --info-fd 전용 파이프여야 한다. 반환된 증거와
프로세스·RPC 리스너의 수명은 호출자가 관리한다.
"""
import json
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import time

from workflow.domains.hermes_agent.independent_handoff_verify import send_listener_to_verified_sandbox
from workflow.domains.hermes_agent.independent_process import capture_owned_hermes_process


def handoff_started_sandbox(process, info_fd, provision, listener, secret_fd, process_token, *, timeout=30):
    """bwrap 정보와 peer를 대조하고 한 번만 리스너·비밀을 전달한다.

    실패·시간 초과는 기동 실패 확정이 아니라 결과 미확인이다. 이미 시작한
    프로세스를 자동 종료하거나 같은 요청을 재전송하지 않는다. provision은
    성공 여부와 관계없이 닫힌다. info_fd와 secret_fd는 호출자 소유다.
    """
    if (not isinstance(process, subprocess.Popen) or type(info_fd) is not int or info_fd < 0
            or not isinstance(provision, socket.socket) or not isinstance(listener, socket.socket)
            or not isinstance(process_token, str) or re.fullmatch(r'[0-9a-f]{32}', process_token) is None
            or isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 60):
        raise ValueError('격리 핸드오프 입력 오류')
    deadline = time.monotonic() + timeout
    init_fd = None
    proof = None
    try:
        data = bytearray()
        while b'\n' not in data:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([info_fd], [], [], remaining)[0]:
                raise TimeoutError('격리 프로세스 정보 시간 초과')
            chunk = os.read(info_fd, 4097 - len(data))
            if not chunk:
                break
            data.extend(chunk)
            if len(data) > 4096:
                raise ValueError('격리 프로세스 정보 크기 초과')
        info = json.loads(data)
        init_pid = info.get('child-pid') if isinstance(info, dict) else None
        if type(init_pid) is not int or init_pid <= 1 or process.poll() is not None:
            raise ValueError('격리 프로세스 정보를 확인할 수 없습니다.')
        init_fd = os.pidfd_open(init_pid)
        init_start = Path(f'/proc/{init_pid}/stat').read_text().rpartition(') ')[2].split()[19]
        record = capture_owned_hermes_process(process, process_token)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError('격리 핸드오프 시간 초과')
        provision.settimeout(remaining)
        with provision.accept()[0] as connection:
            proof = send_listener_to_verified_sandbox(connection, listener, record, init_fd, init_pid, init_start,
                                                      secret_fd=secret_fd, capture_identity=True)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('Hermes 준비 시간 초과')
            connection.settimeout(remaining)
            if connection.recv(1) != b'R' or not proof.alive():
                raise ValueError('Hermes 준비를 확인할 수 없습니다.')
        result, proof = proof, None
        return record, result
    finally:
        provision.close()
        if init_fd is not None:
            os.close(init_fd)
        if proof is not None:
            proof.close()
