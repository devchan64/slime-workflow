"""독립 Hermes 프로세스의 소유 신원 확인.

이 모듈은 종료 신호를 보내거나 프로세스를 시작하지 않는다. 반환한 pidfd의
수명은 호출자가 관리한다. 프로세스 신원과 진행 작업 부재는 별도 계약이다.
"""
import os
from pathlib import Path
import select
import subprocess
import re
import uuid

from workflow.common.gpu_job_queue import open_verified_hermes_process_group


def capture_owned_hermes_process(process, token):
    """방금 기동한 리더의 커널 신원을 기록한다. 결과는 비밀 취급해야 한다."""
    if (not isinstance(process, subprocess.Popen) or not isinstance(token, str)
            or re.fullmatch(r'[0-9a-f]{32}', token) is None or process.poll() is not None):
        raise ValueError('Hermes 기동 프로세스 신원 오류')
    try:
        fields = Path(f'/proc/{process.pid}/stat').read_text().rpartition(') ')[2].split()
        record = {'worker_pgid': process.pid, 'worker_start_token': fields[19], 'worker_process_token': token,
                  'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                  'pid_namespace': os.readlink('/proc/self/ns/pid')}
    except (OSError, IndexError):
        raise ValueError('Hermes 기동 프로세스 신원을 확인할 수 없습니다.') from None
    descriptor = open_owned_hermes_process(record)
    if descriptor is None:
        raise ValueError('Hermes 기동 리더를 확인할 수 없습니다.')
    os.close(descriptor)
    return record


def open_owned_hermes_process(record):
    """부팅·PID 네임스페이스·시작 토큰·무작위 환경 토큰이 같으면 pidfd를 연다.

    확인 불가, PID 재사용, 이미 종료된 프로세스는 모두 None이다. None은
    프로세스 그룹 전체의 부재나 재시작이 안전하다는 뜻이 아니다.
    """
    if not isinstance(record, dict):
        return None
    boot_id = record.get('boot_id')
    namespace = record.get('pid_namespace')
    if not isinstance(boot_id, str) or not isinstance(namespace, str):
        return None
    try:
        if (str(uuid.UUID(boot_id)) != boot_id
                or Path('/proc/sys/kernel/random/boot_id').read_text().strip() != boot_id
                or os.readlink('/proc/self/ns/pid') != namespace):
            return None
    except (OSError, ValueError):
        return None
    descriptor = open_verified_hermes_process_group(record)
    if descriptor is None:
        return None
    try:
        if select.select([descriptor], [], [], 0)[0]:
            os.close(descriptor)
            return None
        return descriptor
    except (OSError, ValueError):
        os.close(descriptor)
        return None


def observe_owned_group_absence(record):
    """현재 PID 네임스페이스의 리더와 프로세스 그룹 부재를 관측한다.

    별도 그룹의 자식, GPU 예약 또는 이후 PID 재사용은 확인하지 않는다.
    이 관측만으로 재시작하거나 접수를 열어서는 안 된다.
    """
    from workflow.domains.hermes_agent.reservation_observer import is_generator_process_group_absent

    if not isinstance(record, dict) or not isinstance(record.get('pid_namespace'), str):
        return {'state': 'unconfirmed', 'detached_processes_verified': False}
    try:
        if os.readlink('/proc/self/ns/pid') != record['pid_namespace']:
            return {'state': 'unconfirmed', 'detached_processes_verified': False}
        absent = is_generator_process_group_absent(record)
    except (OSError, ValueError, TypeError):
        absent = False
    return {'state': 'observed_absent' if absent else 'unconfirmed',
            'detached_processes_verified': False}
