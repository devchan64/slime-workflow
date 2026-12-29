"""별도 프로세스에서 GPU 메모리와 공용 실행 잠금을 기다리는 영속 작업 대기열."""
import argparse
import errno
from datetime import datetime, timezone
import hashlib
import fcntl
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
import traceback
import signal
import stat
import uuid

WORKFLOW_ROOT_DIRECTORY = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORKFLOW_ROOT_DIRECTORY))
from generators.music.service_constants import MINIMAX_MUSIC_SERVICE
from workflow.common.generation_storage import managed_generation_path, resolve_queue_storage
from workflow.common import gpu_residency as residency
from workflow.common.minimax_recovery_contract import REPEATED_FAILURE_SIGNAL
from workflow.common.gpu_job_contract import (
    HERMES_REPORT_WRITING,
    WORKER_RESUME_LOCK_FILENAME,
    RESIDENT_RELEASE_QUEUE,
    GPU_EXECUTOR_UNVERIFIED,
    GPU_EXECUTOR_VERIFIED,
    GPU_IMAGE_SERVICE,
    GPU_MEMORY_GTT,
    GPU_MEMORY_VRAM,
    HERMES_SERVICE_NAME,
    MINIMAX_IMAGE_SERVICE,
    MINIMAX_REFERENCE_SERVICE,
    MINIMAX_VIDEO_SERVICE,
    PROMPT_TRANSLATION_SERVICE,
    RESIDENT_IDLE_STATE,
    RESIDENT_RUNNING_STATE,
    RESIDENT_STOP_STATE,
    UNIRIG_EXPERIMENT_SERVICE,
    WORKER_CANCELLED_STATE,
    WORKER_COMMAND_FILENAME,
    WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE,
    WORKER_PAUSED_STATE,
    WORKER_QUEUED_STATE,
    WORKER_RUNNING_STATE,
    WORKER_STATUS_FILENAME,
    WRITER_AGENT_SERVICE,
)
from workflow.common.hermes_model_routing import COMPLEX_MODEL
from workflow.common.generation_records import write_record_atomically
from workflow.common.queue_generation_telemetry import QueueGenerationTelemetry
from workflow.common.gpu_memory_history import read_worker_memory, save_memory_observation, estimate_required_memory, identify_execution_command, identify_hermes_memory_profile
from workflow.common.host_memory_guard import start_host_memory_guard, read_memory_field_kib, read_worker_group_rss_kib, HOST_MEMORY_RESERVE_KIB

RESIDENT_RELEASE_INCOMPATIBLE = 'incompatible'
RESIDENT_RELEASE_CAPACITY = 'capacity'
RESIDENT_RELEASE_IDENTITY = 'identity'

GPU_QUEUE_DIRECTORY = WORKFLOW_ROOT_DIRECTORY / '.tmp/gpu-queue'
GPU_MEMORY_REQUIREMENTS = {GPU_IMAGE_SERVICE: 6144}
GPU_MEMORY_REQUIREMENTS[WRITER_AGENT_SERVICE] = 32768
GPU_MEMORY_REQUIREMENTS[HERMES_SERVICE_NAME] = 32768
GPU_MEMORY_REQUIREMENTS['kimodo-cache-check'] = 1024  # 모델 적재 없이 장치와 캐시 식별자만 확인한다.
GPU_MEMORY_REQUIREMENTS['trellis-experiment'] = 32768  # 실측 전 보수적 예약; 단독 실행으로 다른 작업과 경합하지 않는다.
GPU_MEMORY_REQUIREMENTS['pixal-experiment'] = 65536  # 초기 실측 전 GPU 단독 예약.
GPU_MEMORY_REQUIREMENTS[MINIMAX_VIDEO_SERVICE] = 81920
GPU_MEMORY_REQUIREMENTS[MINIMAX_REFERENCE_SERVICE] = 81920
GPU_MEMORY_REQUIREMENTS['minimax-h3-experiment'] = 81920  # H3 최초 실행 전 보수적 GPU 단독 예약.
GPU_MEMORY_REQUIREMENTS[MINIMAX_IMAGE_SERVICE] = residency.IMAGE_RESERVATION_MIB
GPU_MEMORY_REQUIREMENTS[UNIRIG_EXPERIMENT_SERVICE] = 32768  # 초기 실측 전 보수적 단독 예약.
# 공유 실행 환경을 변경하는 동안에만 새 작업 시작을 막는다.
GPU_EXCLUSIVE_SERVICES = frozenset({'management-setup'})
GPU_MEMORY_REQUIREMENTS[PROMPT_TRANSLATION_SERVICE] = 32768  # 번역 후 작가 AI 의미 검토 모델을 순차 사용한다.
# 음악 모델의 초기 예약값. 실제 관측 피크는 공용 메모리 이력이 갱신한다.
GPU_MEMORY_REQUIREMENTS.update({MINIMAX_MUSIC_SERVICE:7000,'sfx-dasheng-audiogen':20000})
GPU_POLL_INTERVAL = 2
GPU_QUERY_FAILURE_LIMIT = 4
GPU_MEMORY_QUERY_COMMAND = ('amd-smi', 'metric', '-m', '--json')
GPU_GENERATION_WAIT = '다른 GPU 작업이 끝날 때까지 기다립니다. Hermes 모델만 함께 실행할 수 있습니다.'
HERMES_RESIDENT_HOST_FLOOR_MIB = 12 * 1024  # Qwen 3.8 실측 약 9.6 GiB와 로딩 여유를 포함한 초기 추정.
PRIORITY_ORDER_FILE = 'priority-order'
PRIORITY_MEMORY_WAIT = '앞선 우선 작업의 GPU 메모리를 확보하기 위해 신규 실행을 보류합니다.'
GPU_QUEUE_PUBLIC_WAIT_MESSAGES = frozenset((
    PRIORITY_MEMORY_WAIT,
    'GPU 실행 대기', 'GPU 대기열 잠금을 기다리는 중입니다.',
    '앞선 작업이 끝나면 같은 모델을 재사용할 수 있는지 확인합니다.',
    'GPU 대기열 순서를 확인할 수 없어 대기 중입니다. 기록을 확인하세요.',
    'GPU 대기열 예약을 확인하는 중입니다.', '대기열 실행 조건을 확인할 수 없어 대기 중입니다.',
    '실행 중인 GPU 예약을 확인할 수 없어 대기 중입니다.',
    GPU_GENERATION_WAIT,
    '공유 실행 환경 설치가 끝나기를 기다리는 중입니다.',
    'Qwen 적재에 필요한 시스템 메모리와 보호 여유가 부족해 대기 중입니다.',
    '실행 중인 Hermes 작업의 세션을 확인할 수 없어 대기 중입니다.',
    '같은 대화 세션의 앞선 Hermes 작업이 끝나기를 기다리는 중입니다.',
    'Hermes 동시 실행 한도(2개)에 도달해 대기 중입니다.',
    'GPU 또는 시스템 메모리 여유가 부족해 대기 중입니다.',
    '시스템 메모리 보호 여유가 부족해 대기 중입니다.',
    'GPU 메모리 여유 또는 예약 가능량이 부족해 대기 중입니다.',
    '실행 가능한 앞선 작업이 예약되기를 기다리는 중입니다.',
    '이전 실행기의 대기 기록을 확인해야 합니다. 작업 기록과 잠금을 확인하세요.',
    '이전 GPU 대기 실행기를 기존 순서로 복구하는 중입니다.',
))
HERMES_PIDFD_GROUP_FLAG = 4  # Linux PIDFD_SIGNAL_PROCESS_GROUP
# 실측 프로세스 최대 사용량과 현재 여유를 직접 비교한다.
# 고정 여유분 추가 차감은 단독 실행이 가능한 작업도 무기한 차단한다.


class GpuObservationError(RuntimeError):
    """예약을 결정할 수 없는 일시적 장치 조회 실패."""


def query_gpu_memory_snapshot():
    try:
        query_result_record = subprocess.run(list(GPU_MEMORY_QUERY_COMMAND), capture_output=True,
                                             text=True, check=True, timeout=10)
        device_memory_values = json.loads(query_result_record.stdout)['gpu_data'][0]['mem_usage']
        selected_memory_domain = select_gpu_memory_domain(device_memory_values)
        total_memory_mib = int(device_memory_values[f'total_{selected_memory_domain}']['value'])
        free_memory_mib = int(device_memory_values[f'free_{selected_memory_domain}']['value'])
        if total_memory_mib <= 0 or free_memory_mib > total_memory_mib:
            raise ValueError('GPU 메모리 범위 오류')
        return selected_memory_domain, total_memory_mib, max(0, free_memory_mib)
    except (subprocess.SubprocessError, OSError, ValueError, KeyError, IndexError,
            TypeError, AttributeError, OverflowError) as query_failure_error:
        raise GpuObservationError(type(query_failure_error).__name__) from query_failure_error


def read_gpu_memory():
    return query_gpu_memory_snapshot()[1:]


def select_gpu_memory_domain(current_memory_values):
    """이 호스트의 ROCm 장치 한도로 보고되는 더 큰 풀을 선택한다."""
    return GPU_MEMORY_VRAM if int(current_memory_values.get('total_vram', {'value':0})['value']) > int(current_memory_values['total_gtt']['value']) else GPU_MEMORY_GTT


def read_gpu_memory_domain():
    return query_gpu_memory_snapshot()[0]


def read_host_available_memory():
    """GTT는 시스템 RAM을 사용하므로 실제 사용 가능한 RAM도 확인한다."""
    return read_memory_field_kib('/proc/meminfo', 'MemAvailable') // 1024


def calculate_gpu_pool_capacity(current_memory_domain,current_gpu_free_mib,current_host_available_mib):
    """공유 GTT 사용에도 시스템 RAM 보호 여유를 남긴다."""
    if current_memory_domain not in (GPU_MEMORY_GTT,GPU_MEMORY_VRAM) or any(type(current_value) is not int or current_value<0 for current_value in (current_gpu_free_mib,current_host_available_mib)):
        raise ValueError('GPU 또는 호스트 메모리 정보 오류')
    current_host_reserve_mib=HOST_MEMORY_RESERVE_KIB//1024
    if current_memory_domain==GPU_MEMORY_GTT:
        return min(current_gpu_free_mib,max(0,current_host_available_mib-current_host_reserve_mib))
    return current_gpu_free_mib if current_host_available_mib>=current_host_reserve_mib else 0


def launch_gpu_process(command_argument_values, generation_job_path, generation_service_name, **process_option_values):
    from workflow.common.management_gateway import RETIRED_GENERATOR_SERVICES
    if generation_service_name in RETIRED_GENERATOR_SERVICES:
        raise ValueError(f'{generation_service_name} 서비스는 폐기 대상이라 새 GPU 작업을 접수할 수 없습니다.')
    if generation_service_name == UNIRIG_EXPERIMENT_SERVICE:
        raise ValueError('UniRig 실험은 폐기되어 새 GPU 작업을 접수할 수 없습니다.')
    generation_job_path = Path(generation_job_path).resolve()
    generation_request_record = {'command': command_argument_values, 'service': generation_service_name}
    write_record_atomically(generation_job_path/WORKER_COMMAND_FILENAME, generation_request_record)
    write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME, {'status':WORKER_QUEUED_STATE, 'message':'GPU 실행 대기'})
    try:
        return subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--job-dir', str(generation_job_path)], **process_option_values)
    except Exception as process_launch_error:
        write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME, {'status':WORKER_FAILED_STATE, 'error':str(process_launch_error)})
        raise


def fingerprint_resume_job_records(current_job_directory):
    """저장 요청·상태·실행 명령이 모두 있을 때만 바이트 확인값을 만든다."""
    current_job_directory = Path(current_job_directory)
    current_fingerprint_hash = hashlib.sha256()
    for current_record_name in ('request.json',WORKER_STATUS_FILENAME,WORKER_COMMAND_FILENAME):
        current_record_path = current_job_directory / current_record_name
        if current_record_path.is_symlink():
            raise ValueError('재개 기록은 심볼릭 링크일 수 없습니다.')
        try:
            current_record_bytes = current_record_path.read_bytes()
        except FileNotFoundError as current_record_error:
            raise ValueError('검토할 재개 요청·상태·실행 명령 기록이 모두 필요합니다.') from current_record_error
        current_fingerprint_hash.update(current_record_name.encode('ascii') + b'\x00')
        current_fingerprint_hash.update(b'present\x00' + len(current_record_bytes).to_bytes(8,'big') + current_record_bytes)
    return current_fingerprint_hash.hexdigest()


def open_gpu_resume_lock(current_job_directory):
    """재개·취소 공용 잠금을 심볼릭 링크 추종 없이 연다."""
    current_lock_path=Path(current_job_directory)/WORKER_RESUME_LOCK_FILENAME
    try:
        current_lock_descriptor=os.open(current_lock_path,os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW,0o666)
    except OSError as current_lock_error:
        if current_lock_error.errno==errno.ELOOP:
            raise ValueError('재개 잠금 경로가 심볼릭 링크입니다.') from current_lock_error
        raise
    return os.fdopen(current_lock_descriptor,'a')


def preview_gpu_resume_records(current_job_directory,current_service_name,current_expected_command,current_validate_request):
    """공용 잠금 아래 저장 기록을 확인하며 GPU 작업을 시작하지 않는다."""
    current_job_directory=Path(current_job_directory)
    if not isinstance(current_service_name,str) or not current_service_name or not isinstance(current_expected_command,list) or not callable(current_validate_request):
        raise ValueError('재개 검토 인자 오류')
    current_resume_lock=current_job_directory/WORKER_RESUME_LOCK_FILENAME
    current_execution_lock=current_job_directory/'execution.lock'
    if current_resume_lock.is_symlink() or current_execution_lock.is_symlink():
        raise ValueError('재개 잠금 경로가 올바르지 않습니다.')
    with open_gpu_resume_lock(current_job_directory) as current_resume_handle:
        fcntl.flock(current_resume_handle,fcntl.LOCK_EX)
        with current_execution_lock.open('a') as current_execution_handle:
            try:
                fcntl.flock(current_execution_handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as current_execution_error:
                raise ValueError('이전 실행이 종료되지 않았습니다.') from current_execution_error
            current_fingerprint_value=fingerprint_resume_job_records(current_job_directory)
            current_status_record=json.loads((current_job_directory/WORKER_STATUS_FILENAME).read_text())
            if not isinstance(current_status_record,dict) or current_status_record.get('status') not in (WORKER_FAILED_STATE,WORKER_CANCELLED_STATE,WORKER_PAUSED_STATE):
                raise ValueError('일시정지·취소·실패 작업만 재개를 검토할 수 있습니다.')
            current_request_record=json.loads((current_job_directory/'request.json').read_text())
            current_validate_request(current_request_record)
            current_command_record=json.loads((current_job_directory/WORKER_COMMAND_FILENAME).read_text())
            if not isinstance(current_command_record,dict) or set(current_command_record)!={'command','service'} or current_command_record.get('service')!=current_service_name or current_command_record.get('command')!=current_expected_command:
                raise ValueError('재개 실행 명령이 선택한 서비스와 작업에 일치하지 않습니다.')
            if fingerprint_resume_job_records(current_job_directory)!=current_fingerprint_value:
                raise ValueError('재개 검토 중 작업 기록이 변경됐습니다.')
            return {'status':current_status_record['status'],'expected_resume_fingerprint':current_fingerprint_value}


def open_gpu_resume_log(current_job_directory):
    """재개 로그는 링크나 특수 파일을 열지 않는다."""
    current_log_descriptor=os.open(Path(current_job_directory)/'worker.log',os.O_WRONLY|os.O_CREAT|os.O_APPEND|os.O_NOFOLLOW|os.O_NONBLOCK,0o666)
    try:
        if not stat.S_ISREG(os.fstat(current_log_descriptor).st_mode):
            raise ValueError('재개 로그는 일반 파일이어야 합니다.')
        return os.fdopen(current_log_descriptor,'a')
    except BaseException:
        os.close(current_log_descriptor)
        raise


def resume_gpu_generation(generation_job_path, legacy_command_record=None, expected_resume_fingerprint=None, expected_resume_service=None, expected_resume_command=None, resume_validation_callback=None, resume_locked_preflight_callback=None):
    generation_job_path = Path(generation_job_path)
    if resume_validation_callback is not None and (not callable(resume_validation_callback) or expected_resume_fingerprint is None or expected_resume_service is None or expected_resume_command is None):
        raise ValueError('재개 추가 검증에는 작업 확인값과 서비스·실행 명령이 필요합니다.')
    if resume_locked_preflight_callback is not None and not callable(resume_locked_preflight_callback):
        raise ValueError('재개 잠금 검증 함수 오류')
    with open_gpu_resume_lock(generation_job_path) as resume_lock_handle:
        fcntl.flock(resume_lock_handle, fcntl.LOCK_EX)
        if expected_resume_fingerprint is not None:
            import re
            if not isinstance(expected_resume_fingerprint,str) or not re.fullmatch(r'[a-f0-9]{64}',expected_resume_fingerprint) or fingerprint_resume_job_records(generation_job_path)!=expected_resume_fingerprint:
                raise ValueError('검토한 재개 작업 기록이 변경됐습니다. 다시 확인하세요.')
        generation_status_record = json.loads((generation_job_path/WORKER_STATUS_FILENAME).read_text())
        if generation_status_record['status'] not in (WORKER_FAILED_STATE, WORKER_CANCELLED_STATE, WORKER_PAUSED_STATE):
            raise ValueError('일시정지·취소·실패 작업만 재개할 수 있습니다.')
        current_execution_path = generation_job_path / 'execution.lock'
        if current_execution_path.is_symlink():
            raise ValueError('작업 실행 잠금 경로가 심볼릭 링크입니다.')
        with current_execution_path.open('a') as current_execution_handle:
            try:
                fcntl.flock(current_execution_handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as current_execution_error:
                raise ValueError('이전 실행의 최종 기록 저장 중입니다. 종료 후 다시 재개하세요.') from current_execution_error
            if expected_resume_fingerprint is not None and fingerprint_resume_job_records(generation_job_path)!=expected_resume_fingerprint:
                raise ValueError('검토한 재개 작업 기록이 변경됐습니다. 다시 확인하세요.')
            generation_status_record = json.loads((generation_job_path/WORKER_STATUS_FILENAME).read_text())
            if generation_status_record['status'] not in (WORKER_FAILED_STATE, WORKER_CANCELLED_STATE, WORKER_PAUSED_STATE):
                raise ValueError('일시정지·취소·실패 작업만 재개할 수 있습니다.')
            if resume_validation_callback is not None:
                resume_validation_callback(generation_job_path)
                if fingerprint_resume_job_records(generation_job_path)!=expected_resume_fingerprint:
                    raise ValueError('검토한 재개 작업 기록이 변경됐습니다. 다시 확인하세요.')
            if resume_locked_preflight_callback is not None:
                resume_locked_preflight_callback(generation_job_path)
        # 새 실행기가 같은 잠금을 획득할 수 있도록 접수 전에 확인 잠금을 해제한다.
        current_command_path = generation_job_path / WORKER_COMMAND_FILENAME
        try:
            current_command_descriptor = os.open(current_command_path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        except FileNotFoundError:
            generation_command_record = legacy_command_record
        except OSError as current_command_error:
            raise ValueError('재개 실행 명령 기록을 확인할 수 없습니다.') from current_command_error
        else:
            with os.fdopen(current_command_descriptor, 'rb') as current_command_stream:
                current_command_stat = os.fstat(current_command_stream.fileno())
                if not stat.S_ISREG(current_command_stat.st_mode) or current_command_stat.st_size > 1024 * 1024:
                    raise ValueError('재개 실행 명령 기록은 크기가 제한된 일반 파일이어야 합니다.')
                current_command_bytes = current_command_stream.read(1024 * 1024 + 1)
                if len(current_command_bytes) > 1024 * 1024:
                    raise ValueError('재개 실행 명령 기록은 크기가 제한된 일반 파일이어야 합니다.')
                generation_command_record = json.loads(current_command_bytes)
        if generation_command_record is None:
            raise ValueError('재개할 작업의 실행 명령 기록이 없습니다.')
        if not isinstance(generation_command_record, dict) or set(generation_command_record) != {'command', 'service'}:
            raise ValueError('재개 실행 명령 기록의 필드가 올바르지 않습니다.')
        current_command_arguments = generation_command_record['command']
        current_service_name = generation_command_record['service']
        if not isinstance(current_command_arguments, list) or not current_command_arguments or any(not isinstance(current_argument_value, str) or '\x00' in current_argument_value for current_argument_value in current_command_arguments) or not current_command_arguments[0].strip():
            raise ValueError('재개 실행 명령은 실행 파일을 포함한 문자열 목록이어야 합니다.')
        if not isinstance(current_service_name, str) or not current_service_name.strip():
            raise ValueError('재개 실행 명령의 서비스 이름이 올바르지 않습니다.')
        if expected_resume_service is not None and (not isinstance(expected_resume_service,str) or current_service_name != expected_resume_service):
            raise ValueError('재개 실행 명령의 서비스가 선택한 서비스와 다릅니다.')
        if expected_resume_command is not None and (not isinstance(expected_resume_command,list) or current_command_arguments != expected_resume_command):
            raise ValueError('재개 실행 명령이 검증된 작업 명령과 다릅니다.')
        # 로그를 열 수 없는 경우 기존 종료 상태와 요청 표시를 유지한다.
        with open_gpu_resume_log(generation_job_path) as generation_log_handle:
            (generation_job_path/'cancel.request').unlink(missing_ok=True)
            (generation_job_path/'pause.request').unlink(missing_ok=True)
            (generation_job_path/'stage-pause.json').unlink(missing_ok=True)
            write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME, {'status':WORKER_QUEUED_STATE, 'message':'GPU 실행 대기'})
            try:
                launch_gpu_process(generation_command_record['command'], generation_job_path, generation_command_record['service'], stdout=generation_log_handle, stderr=subprocess.STDOUT, start_new_session=True)
            except (OSError,ValueError) as current_launch_error:
                write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME, {'status':WORKER_FAILED_STATE, 'error':str(current_launch_error)})
                raise
    return {'id':generation_job_path.name, 'status':WORKER_QUEUED_STATE}


def cancel_gpu_generation(generation_job_path):
    generation_job_path = Path(generation_job_path)
    with open_gpu_resume_lock(generation_job_path) as resume_lock_handle:
        fcntl.flock(resume_lock_handle, fcntl.LOCK_EX)
        generation_status_record = json.loads((generation_job_path/WORKER_STATUS_FILENAME).read_text())
        if generation_status_record['status'] not in (WORKER_RUNNING_STATE, WORKER_QUEUED_STATE, WORKER_PAUSED_STATE):
            raise ValueError('대기·실행·검수 대기 작업만 중지할 수 있습니다.')
        (generation_job_path/'cancel.request').touch()
        if generation_status_record['status'] == WORKER_PAUSED_STATE:
            generation_status_record = {'status':WORKER_CANCELLED_STATE,'message':'사용자가 중지했습니다. 완료한 단계 결과는 유지됩니다.'}
            write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME, generation_status_record)
    return {'status':generation_status_record['status'], 'cancel_requested':True}


def list_gpu_queue_record_paths(current_directory_path):
    """대기·예약 목록 확인 오류를 빈 목록으로 바꾸지 않는다."""
    return [current_record_path for current_record_path in current_directory_path.iterdir() if current_record_path.name.endswith('.json')]


GPU_OBSERVATION_MAXIMUM_FILES = 1000
GPU_OBSERVATION_MAXIMUM_ENTRIES = 5000
GPU_OBSERVATION_MAXIMUM_BYTES = 1048576


def read_bounded_gpu_observation_bytes(current_observation_path,current_maximum_bytes):
    """관측 전용: 일반 파일을 제한해 읽고 조회 중 변경을 거부한다."""
    current_descriptor_value=os.open(current_observation_path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(current_descriptor_value,'rb') as current_file_handle:
        current_before_stat=os.fstat(current_file_handle.fileno())
        if not stat.S_ISREG(current_before_stat.st_mode):raise ValueError('GPU 관측 파일 형식 오류')
        current_file_bytes=current_file_handle.read(current_maximum_bytes+1)
        current_after_stat=os.fstat(current_file_handle.fileno())
    if len(current_file_bytes)>current_maximum_bytes or (current_before_stat.st_dev,current_before_stat.st_ino,current_before_stat.st_size,current_before_stat.st_mtime_ns)!=(current_after_stat.st_dev,current_after_stat.st_ino,current_after_stat.st_size,current_after_stat.st_mtime_ns):
        raise ValueError('GPU 관측 파일 크기 또는 변경 오류')
    return current_file_bytes,current_after_stat


def read_gpu_priority_order(observation_limits=False):
    """기록이 없는 경우만 기본 순서를 사용하고 읽기 실패는 전달한다."""
    current_priority_path = GPU_QUEUE_DIRECTORY / PRIORITY_ORDER_FILE
    if current_priority_path.is_symlink():raise ValueError('GPU 우선순위 기록 경로 오류')
    try:
        current_priority_values=json.loads(read_bounded_gpu_observation_bytes(current_priority_path,GPU_OBSERVATION_MAXIMUM_BYTES)[0]) if observation_limits else json.loads(current_priority_path.read_text())
    except FileNotFoundError:
        current_priority_values={}
    if not isinstance(current_priority_values,dict) or any(not isinstance(current_key,str) or type(current_value) is not int for current_key,current_value in current_priority_values.items()):
        raise ValueError('GPU 우선순위 기록 형식 오류')
    return current_priority_values


def read_priority_tickets(observation_limits=False, *, priority_values=None):
    """티켓 경로는 유지하고 영속 우선순위로 정렬한다."""
    current_priority_values = priority_values
    if current_priority_values is None:
        current_priority_values = read_gpu_priority_order(observation_limits=observation_limits)
    try:
        if observation_limits:
            current_ticket_paths=[]
            with os.scandir(GPU_QUEUE_DIRECTORY) as current_directory_entries:
                for current_entry_count,current_directory_entry in enumerate(current_directory_entries,start=1):
                    if current_entry_count>GPU_OBSERVATION_MAXIMUM_ENTRIES:raise ValueError('GPU 대기 경로 항목 수 초과')
                    if current_directory_entry.name.endswith('.json'):
                        current_ticket_paths.append(GPU_QUEUE_DIRECTORY/current_directory_entry.name)
                        if len(current_ticket_paths)>GPU_OBSERVATION_MAXIMUM_FILES:raise ValueError('GPU 대기 기록 수 초과')
        else:
            current_ticket_paths=list_gpu_queue_record_paths(GPU_QUEUE_DIRECTORY)
    except FileNotFoundError:
        return []
    return sorted(current_ticket_paths, key=lambda current_ticket_path: (current_priority_values.get(current_ticket_path.name, 0), current_ticket_path.name))



def validate_gpu_ticket_process_identifier(current_ticket_record):
    """시그널 0 조회 전 양의 정수 PID만 허용한다."""
    if not isinstance(current_ticket_record,dict) or type(current_ticket_record.get('pid')) is not int or not 0<current_ticket_record['pid']<=2147483647:
        raise ValueError('GPU 대기 실행기 PID 오류')
    return current_ticket_record['pid']


def gpu_ticket_same_pid_namespace(ticket):
    """다른 PID 네임스페이스 또는 구형 티켓의 PID 부재는 종료 증거가 아니다."""
    namespace = ticket.get('pid_namespace') if isinstance(ticket, dict) else None
    if not isinstance(namespace, str) or not re.fullmatch(r'pid:\[\d+\]', namespace):
        return False
    try:
        return os.readlink('/proc/self/ns/pid') == namespace
    except OSError:
        return False


def gpu_ticket_foreign_pid_namespace(ticket):
    namespace = ticket.get('pid_namespace') if isinstance(ticket, dict) else None
    if not isinstance(namespace, str) or not re.fullmatch(r'pid:\[\d+\]', namespace):
        return False
    try:
        return os.readlink('/proc/self/ns/pid') != namespace
    except OSError:
        return False


def gpu_ticket_execution_lock_held(ticket):
    """공유 파일 잠금으로 다른 PID 네임스페이스의 실행기 생존을 확인한다."""
    try:
        job = Path(ticket['path'])
        if not job.is_absolute() or job.is_symlink() or not job.is_dir():
            return False
        descriptor = os.open(job / 'execution.lock', os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(descriptor, 'r+') as lock:
            if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
                return False
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return True
            fcntl.flock(lock, fcntl.LOCK_UN)
    except (OSError, ValueError, TypeError, KeyError):
        return False
    return False


def has_unlocked_foreign_gpu_ticket(ticket_paths):
    """다른 PID 네임스페이스의 확인 가능한 빈 작업 잠금을 관측한다.

    관측은 복구나 삭제 권한이 아니며, 잠금 오류는 빈 잠금으로 간주하지 않는다.
    """
    for ticket_path in ticket_paths:
        try:
            record = json.loads(Path(ticket_path).read_text())
            if not gpu_ticket_foreign_pid_namespace(record):
                continue
            job = Path(record['path'])
            if not job.is_absolute() or job.is_symlink() or not job.is_dir():
                continue
            descriptor = os.open(job / 'execution.lock', os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(descriptor, 'r+') as lock:
                if not stat.S_ISREG(os.fstat(lock.fileno()).st_mode):
                    continue
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                fcntl.flock(lock, fcntl.LOCK_UN)
                return True
        except (OSError, ValueError, TypeError, KeyError):
            continue
    return False


def inspect_gpu_ticket_executor_identity(current_ticket_record):
    """시작 식별값이 있는 티켓은 PID 재사용을 거부하고 구버전은 미확인으로 둔다."""
    current_process_identifier=validate_gpu_ticket_process_identifier(current_ticket_record)
    if 'pid_namespace' in current_ticket_record and not gpu_ticket_same_pid_namespace(current_ticket_record):
        raise ValueError('GPU 대기 실행기의 PID 네임스페이스를 확인할 수 없습니다.')
    if 'pid_start_token' not in current_ticket_record:
        if 'boot_id' in current_ticket_record:raise ValueError('GPU 대기 실행기 식별 정보 오류')
        return GPU_EXECUTOR_UNVERIFIED
    current_start_token=current_ticket_record['pid_start_token']
    if not isinstance(current_start_token,str) or not current_start_token.isascii() or not current_start_token.isdigit():
        raise ValueError('GPU 대기 실행기 식별 정보 오류')
    current_boot_identifier=current_ticket_record.get('boot_id')
    if 'boot_id' in current_ticket_record and current_boot_identifier is None:
        raise ValueError('GPU 대기 실행기 부팅 식별 정보 오류')
    try:
        current_process_fields=Path(f'/proc/{current_process_identifier}/stat').read_text().rpartition(') ')[2].split()
        if current_process_fields[0] in ('Z','X') or current_process_fields[19]!=current_start_token:
            raise ValueError('GPU 대기 실행기 신원이 일치하지 않습니다.')
    except (OSError,IndexError) as current_identity_error:
        raise ValueError('GPU 대기 실행기 신원을 확인할 수 없습니다.') from current_identity_error
    if current_boot_identifier is None:return GPU_EXECUTOR_UNVERIFIED
    try:
        if not isinstance(current_boot_identifier,str) or str(uuid.UUID(current_boot_identifier))!=current_boot_identifier:
            raise ValueError('GPU 대기 실행기 부팅 식별 정보 오류')
        if Path('/proc/sys/kernel/random/boot_id').read_text().strip()!=current_boot_identifier:
            raise ValueError('GPU 대기 실행기 부팅 신원이 일치하지 않습니다.')
    except OSError as current_boot_error:
        raise ValueError('GPU 대기 실행기 부팅 신원을 확인할 수 없습니다.') from current_boot_error
    return GPU_EXECUTOR_VERIFIED


def fingerprint_gpu_queue_ticket(current_ticket_path,observation_limits=False):
    """티켓 교체를 감지할 불투명 식별자를 만들며 경로 원문은 반환하지 않는다."""
    current_ticket_path=Path(current_ticket_path)
    if current_ticket_path.is_symlink() or not current_ticket_path.is_file():
        raise ValueError('대기 티켓을 확인할 수 없습니다.')
    if observation_limits:
        current_ticket_bytes,current_after_stat=read_bounded_gpu_observation_bytes(current_ticket_path,65536)
        current_before_stat=current_after_stat
    else:
        with current_ticket_path.open('rb') as current_ticket_stream:
            current_before_stat=os.fstat(current_ticket_stream.fileno())
            current_ticket_bytes=current_ticket_stream.read(65537)
            current_after_stat=os.fstat(current_ticket_stream.fileno())
    if len(current_ticket_bytes)>65536 or (current_before_stat.st_dev,current_before_stat.st_ino,current_before_stat.st_size,current_before_stat.st_mtime_ns)!=(current_after_stat.st_dev,current_after_stat.st_ino,current_after_stat.st_size,current_after_stat.st_mtime_ns):
        raise ValueError('대기 티켓이 변경됐거나 크기가 너무 큽니다.')
    current_identity_text=f'{current_ticket_path.name}:{current_after_stat.st_dev}:{current_after_stat.st_ino}:{current_after_stat.st_size}:{current_after_stat.st_mtime_ns}:'
    return hashlib.sha256(current_identity_text.encode('utf-8')+current_ticket_bytes).hexdigest()


def is_gpu_control_requested(current_control_path):
    """신호 파일이 실제로 없을 때만 요청이 없다고 판단한다."""
    try:
        current_control_path.lstat()
    except FileNotFoundError:
        return False
    return True


def priority_review_revision(ticket_identity: str, priority: int) -> str:
    """대상 자체의 순서 변경만 새 검토로 구분한다. 최초 검토와 기존 미처리 영수증은 호환한다."""
    if priority == 0:
        return ticket_identity
    return hashlib.sha256(f'{ticket_identity}:{priority}'.encode()).hexdigest()


def prioritize_waiting_generation(current_job_identifier,current_expected_service=None,current_expected_ticket_revision=None):
    """실행 예약과 같은 잠금으로 대기 작업만 맨 앞으로 옮긴다."""
    if not isinstance(current_job_identifier, str) or not current_job_identifier or Path(current_job_identifier).name != current_job_identifier:
        raise ValueError('생성 ID 형식 오류')
    GPU_QUEUE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    with (GPU_QUEUE_DIRECTORY / 'execution.lock').open('a') as current_queue_lock:
        fcntl.flock(current_queue_lock, fcntl.LOCK_EX)
        current_matching_tickets = []
        for current_ticket_path in read_priority_tickets():
            current_ticket_record = json.loads(current_ticket_path.read_text())
            current_job_directory = Path(current_ticket_record['path'])
            if current_job_directory.name != current_job_identifier:
                continue
            if json.loads((current_job_directory / WORKER_STATUS_FILENAME).read_text())['status'] != WORKER_QUEUED_STATE or is_gpu_control_requested(current_job_directory / 'cancel.request') or is_gpu_control_requested(current_job_directory / 'pause.request'):
                raise ValueError('중지 요청이 없는 GPU 대기 작업만 우선 실행할 수 있습니다.')
            os.kill(validate_gpu_ticket_process_identifier(current_ticket_record), 0)
            inspect_gpu_ticket_executor_identity(current_ticket_record)
            current_matching_tickets.append((current_ticket_path,current_job_directory))
        if len(current_matching_tickets) != 1:
            raise ValueError('유일한 대기 티켓을 찾을 수 없습니다. 실행이 시작됐거나 대기 등록 중입니다. 상태를 갱신하세요.')
        current_ticket_path,current_job_directory=current_matching_tickets[0]
        current_priority_values = read_gpu_priority_order()
        if current_expected_ticket_revision is not None:
            revision = priority_review_revision(
                fingerprint_gpu_queue_ticket(current_ticket_path), current_priority_values.get(current_ticket_path.name, 0)
            )
            import re
            if not isinstance(current_expected_ticket_revision,str) or not re.fullmatch(r'[a-f0-9]{64}',current_expected_ticket_revision) or revision != current_expected_ticket_revision:
                raise ValueError('검토한 대기 티켓이 변경됐습니다. 다시 확인하세요.')
        if current_expected_service is not None:
            if not isinstance(current_expected_service,str) or not current_expected_service:
                raise ValueError('요청 서비스 확인 필요')
            current_command_path=current_job_directory/WORKER_COMMAND_FILENAME
            if current_command_path.is_symlink() or not current_command_path.is_file():
                raise ValueError('대기 작업의 서비스 기록을 확인할 수 없습니다.')
            current_command_record=json.loads(current_command_path.read_text())
            current_queue_service=current_command_record.get('service') if isinstance(current_command_record,dict) else None
            if current_queue_service == GPU_IMAGE_SERVICE:
                current_source_service=identify_gpu_queue_source(current_job_directory,current_queue_service)
            elif is_dedicated_gpu_source_verifiable(current_queue_service):
                current_source_service=identify_dedicated_gpu_reservation_source(str(current_job_directory),current_queue_service)
            else:
                current_source_service=current_queue_service
            if current_source_service!=current_expected_service:
                raise ValueError('요청 서비스와 대기 작업의 소유 서비스가 일치하지 않습니다.')
        current_priority_path = GPU_QUEUE_DIRECTORY / PRIORITY_ORDER_FILE
        current_priority_values[current_ticket_path.name] = min([0, *current_priority_values.values()]) - 1
        write_record_atomically(current_priority_path, current_priority_values)
        return {'id': current_job_identifier, 'status': WORKER_QUEUED_STATE, 'queue_position': 1, 'message': '대기열 맨 앞으로 이동했습니다. 실행 중 작업은 유지하며 GPU 메모리가 확보되면 실행합니다.'}


def read_hermes_queue_session(job_directory):
    """검증할 수 없는 세션은 병렬 허용 근거로 사용하지 않는다."""
    import re
    try:
        path = Path(job_directory) / 'request.json'
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_048_576:
            return None
        request = json.loads(path.read_text(encoding='utf-8'))
        context = request.get('context') if isinstance(request, dict) else None
        session = context.get('session_id') if isinstance(context, dict) else None
        return session if isinstance(session, str) and re.fullmatch(r'[a-f0-9]{32}', session) else None
    except (OSError, ValueError, TypeError):
        return None


def is_registered_minimax_report(directory):
    """원 MiniMax 작업과 일치하는 보고서 작성만 상주 모델 반환 대상으로 허용한다."""
    try:
        directory = Path(directory)
        if directory.parent != WORKFLOW_ROOT_DIRECTORY / '.tmp/test/hermes-agent/jobs' or directory.resolve() != directory:
            return False
        request = json.loads(read_bounded_gpu_observation_bytes(directory / 'request.json', 65536)[0])
        if not re.fullmatch(r'report_[0-9a-f]{64}', request['request_id']):
            return False
        payload = json.loads(request['prompt'].split('\n', 1)[1])
        evidence = payload['evidence']
        service, job = evidence['service'], evidence['job_id']
        if service not in (MINIMAX_IMAGE_SERVICE, MINIMAX_VIDEO_SERVICE) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[0-9a-f]{8}', job):
            return False
        source = resolve_queue_storage(WORKFLOW_ROOT_DIRECTORY, service) / job
        if source.resolve() != source:
            return False
        report = json.loads(read_bounded_gpu_observation_bytes(source / 'hermes-report.json', 131072)[0])
        return (report.get('hermes_job_id') == directory.name and report.get('state') == HERMES_REPORT_WRITING
                and report.get('report_request_id') == request['request_id']
                and report.get('report_prompt') == request['prompt'])
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return False


def is_hermes_resident_job(waiting_job_directory):
    return Path(waiting_job_directory).parent == WORKFLOW_ROOT_DIRECTORY / '.local/hermes-agent/residents'


def gpu_generation_slot_busy(service: str, active_services) -> bool:
    """일반 GPU 작업은 서비스 전체에서 한 건만 예약한다. Hermes는 별도 세션 검사를 거친다."""
    return service != HERMES_SERVICE_NAME and any(active != HERMES_SERVICE_NAME for active in active_services)


def select_runnable_ticket(available_memory_mib, current_memory_domain=None, active_service_names=(), active_hermes_sessions=None, active_kimodo_count=0, available_host_memory_mib=None, *, memory_barriers: list[Path] | None = None):
    """실행 가능한 첫 작업을 고른다. 메모리만 부족한 우선 티켓은 뒤 작업의 신규 예약을 막는다."""
    # 이전 호출자가 Kimodo 수만 넘겨도 일반 작업 한 건으로 계산한다.
    if active_kimodo_count and GPU_IMAGE_SERVICE not in active_service_names:
        active_service_names = [*active_service_names, GPU_IMAGE_SERVICE]
    if GPU_EXCLUSIVE_SERVICES.intersection(active_service_names) or 'unreadable' in active_service_names:
        return None
    try:
        priority_values = read_gpu_priority_order()
        current_waiting_tickets = read_priority_tickets(priority_values=priority_values)
        from workflow.common.gpu_chat_admission import list_live_chat_admissions
        admissions = list_live_chat_admissions(GPU_QUEUE_DIRECTORY, WORKFLOW_ROOT_DIRECTORY)
    except (OSError,ValueError,TypeError,AttributeError):
        return None
    for waiting_ticket_path in current_waiting_tickets:
        try:
            waiting_ticket_record = json.loads(waiting_ticket_path.read_text())
            current_ticket_pid = validate_gpu_ticket_process_identifier(waiting_ticket_record)
            if 'pid_namespace' in waiting_ticket_record and (not isinstance(waiting_ticket_record['pid_namespace'], str) or not re.fullmatch(r'pid:\[\d+\]', waiting_ticket_record['pid_namespace'])):
                return None
            try:
                os.kill(current_ticket_pid, 0)
                inspect_gpu_ticket_executor_identity(waiting_ticket_record)
            except ProcessLookupError:
                if gpu_ticket_foreign_pid_namespace(waiting_ticket_record) and gpu_ticket_execution_lock_held(waiting_ticket_record):
                    pass
                elif gpu_ticket_same_pid_namespace(waiting_ticket_record):
                    continue
                else:
                    return None
            except ValueError:
                if gpu_ticket_foreign_pid_namespace(waiting_ticket_record) and gpu_ticket_execution_lock_held(waiting_ticket_record):
                    pass
                else:
                    return None
            waiting_job_directory = Path(waiting_ticket_record['path'])
            if is_gpu_control_requested(waiting_job_directory/'cancel.request') or is_gpu_control_requested(waiting_job_directory/'pause.request'):
                continue
            waiting_command_record = json.loads((waiting_job_directory/WORKER_COMMAND_FILENAME).read_text())
        except FileNotFoundError:
            try:
                waiting_ticket_path.lstat()
            except FileNotFoundError:
                continue
            except OSError:
                return None
            return None
        except ProcessLookupError:
            if gpu_ticket_same_pid_namespace(waiting_ticket_record):
                continue
            return None
        except (OSError,ValueError,TypeError,KeyError):
            return None
        if not isinstance(waiting_command_record,dict) or not isinstance(waiting_command_record.get('service'),str) or waiting_command_record['service'] not in GPU_MEMORY_REQUIREMENTS or not isinstance(waiting_command_record.get('command'),list):
            return None
        waiting_service = waiting_command_record['service']
        if gpu_generation_slot_busy(waiting_service, active_service_names):
            continue
        if (current_memory_domain == GPU_MEMORY_VRAM and available_host_memory_mib is not None
                and waiting_service == HERMES_SERVICE_NAME and is_hermes_resident_job(waiting_job_directory)
                and available_host_memory_mib < HERMES_RESIDENT_HOST_FLOOR_MIB):
            continue
        active_hermes_count = active_service_names.count(HERMES_SERVICE_NAME)
        if active_hermes_count and waiting_service == HERMES_SERVICE_NAME:
            waiting_session = read_hermes_queue_session(waiting_job_directory)
            if (active_hermes_sessions is None or len(active_hermes_sessions) != active_hermes_count
                    or None in active_hermes_sessions or waiting_session is None
                    or waiting_session in active_hermes_sessions or active_hermes_count >= 2):
                continue
        waiting_memory_estimate = estimate_required_memory(
            waiting_command_record['service'], GPU_MEMORY_REQUIREMENTS[waiting_command_record['service']],
            identify_execution_command(waiting_command_record['command'], waiting_job_directory, current_memory_domain))
        if (waiting_memory_estimate['required_memory_mib'] > available_memory_mib
                and priority_values.get(waiting_ticket_path.name, 0) < 0):
            if memory_barriers is not None:
                memory_barriers.append(waiting_ticket_path)
            return None
        if waiting_memory_estimate['required_memory_mib'] <= available_memory_mib:
            if admissions:
                active_hermes_count = active_service_names.count(HERMES_SERVICE_NAME)
                for admission in admissions:
                    if (current_memory_domain == GPU_MEMORY_VRAM and available_host_memory_mib is not None
                            and available_host_memory_mib < HERMES_RESIDENT_HOST_FLOOR_MIB):
                        continue
                    if (active_hermes_count and (active_hermes_sessions is None
                            or len(active_hermes_sessions) != active_hermes_count or None in active_hermes_sessions
                            or admission['session_id'] in active_hermes_sessions or active_hermes_count >= 2)):
                        continue
                    admission_key = (0, f"{admission['order_ns']:020d}-0.json")
                    candidate_key = (priority_values.get(waiting_ticket_path.name, 0), waiting_ticket_path.name)
                    if admission_key >= candidate_key:
                        continue
                    resident_path = str(WORKFLOW_ROOT_DIRECTORY / '.local/hermes-agent/residents' / admission['resident_id'])
                    if any(_ticket_matches_resident(path, resident_path) for path in current_waiting_tickets):
                        continue
                    from workflow.common.hermes_model_routing import COMPLEX_MODEL
                    estimate = estimate_required_memory(HERMES_SERVICE_NAME, GPU_MEMORY_REQUIREMENTS[HERMES_SERVICE_NAME],
                                                        identify_hermes_memory_profile(COMPLEX_MODEL, current_memory_domain))
                    if estimate['required_memory_mib'] <= available_memory_mib:
                        return None
            return waiting_ticket_path
    return None


def select_ticket_after_resident_release(current_available_memory_mib, released_available_memory_mib,
                                         current_memory_domain, resident_session_identifier,
                                         current_host_available_mib, released_host_available_mib):
    """상주 예약이 반환되면 실행 가능해지는 선행 티켓을 선택한다.

    호출자는 공용 GPU 잠금 안에서 모든 상주 예약과 입력값을 확인해야 한다.
    """
    resident_session_identifiers = ([resident_session_identifier] if isinstance(resident_session_identifier, str)
                                    else resident_session_identifier)
    if (current_memory_domain not in (GPU_MEMORY_VRAM, GPU_MEMORY_GTT)
            or not isinstance(resident_session_identifiers, list) or not resident_session_identifiers
            or any(not isinstance(session_identifier, str) or not session_identifier for session_identifier in resident_session_identifiers)
            or len(set(resident_session_identifiers)) != len(resident_session_identifiers)
            or any(type(memory_value) is not int or memory_value < 0 for memory_value in
                   (current_available_memory_mib, released_available_memory_mib,
                    current_host_available_mib, released_host_available_mib))
            or released_available_memory_mib < current_available_memory_mib
            or released_host_available_mib < current_host_available_mib):
        raise ValueError('상주 모델 반환 후 대기열 자원 정보 오류')
    current_runnable_ticket = select_runnable_ticket(current_available_memory_mib, current_memory_domain,
        [HERMES_SERVICE_NAME] * len(resident_session_identifiers), resident_session_identifiers, available_host_memory_mib=current_host_available_mib)
    if current_runnable_ticket is not None:
        return None
    released_runnable_ticket = select_runnable_ticket(released_available_memory_mib, current_memory_domain,
        [], [], available_host_memory_mib=released_host_available_mib)
    if released_runnable_ticket is None:
        return None
    released_ticket_record = json.loads(read_bounded_gpu_observation_bytes(released_runnable_ticket, 65536)[0])
    released_job_directory = Path(released_ticket_record['path'])
    released_command_record = json.loads(read_bounded_gpu_observation_bytes(released_job_directory / WORKER_COMMAND_FILENAME, 65536)[0])
    if (released_command_record.get('service') == HERMES_SERVICE_NAME
            and not is_registered_minimax_report(released_job_directory)):
        waiting_session_identifier = read_hermes_queue_session(released_job_directory)
        if (not is_hermes_resident_job(released_job_directory) or waiting_session_identifier is None
                or waiting_session_identifier in resident_session_identifiers):
            return None
    return released_runnable_ticket


def _ticket_matches_resident(ticket_path, resident_path):
    try:
        record = json.loads(read_bounded_gpu_observation_bytes(ticket_path, 65536)[0])
        if not isinstance(record, dict) or record.get('path') != resident_path:
            return False
        os.kill(validate_gpu_ticket_process_identifier(record), 0)
        return inspect_gpu_ticket_executor_identity(record) in (GPU_EXECUTOR_VERIFIED, GPU_EXECUTOR_UNVERIFIED)
    except (OSError, ValueError, TypeError, KeyError):
        return False


def calculate_queue_revision():
    """실행기·메모리 추정·호스트 보호 기준의 변경을 감지한다."""
    source_file_paths = [Path(__file__), Path(__file__).with_name('gpu_queue_recovery.py'), Path(__file__).with_name('gpu_memory_history.py'), Path(__file__).with_name('host_memory_guard.py'),
                         Path(__file__).with_name('gpu_chat_admission.py'), Path(residency.__file__)]
    return hashlib.sha256(b''.join(source_file_path.read_bytes() for source_file_path in source_file_paths)).hexdigest()


def reload_waiting_executor(queue_ticket_path, initial_source_revision):
    """대기 중에만 동일 PID로 교체하여 부모 감시와 접수 순서를 유지한다."""
    if calculate_queue_revision() == initial_source_revision:
        return
    replacement_environment_values = dict(os.environ, SLIME_GPU_QUEUE_TICKET=str(queue_ticket_path.resolve()))
    os.execve(sys.executable, [sys.executable, str(Path(__file__).resolve()), *sys.argv[1:]], replacement_environment_values)


def stop_hermes_worker_process_group(worker_process_identifier, worker_pid_descriptor):
    """모델 서버와 격리 프로세스가 사라질 때까지 GPU 예약을 유지한다."""
    try:
        signal.pidfd_send_signal(worker_pid_descriptor, signal.SIGKILL, None, HERMES_PIDFD_GROUP_FLAG)
    except ProcessLookupError:
        # 리더가 종료됐더라도 같은 그룹의 자식이 남았는지 확인한다.
        pass
    while True:
        remaining_group_processes = []
        for current_process_path in Path('/proc').glob('[0-9]*/stat'):
            try:
                current_stat_fields = current_process_path.read_text().rpartition(') ')[2].split()
                if int(current_stat_fields[2]) == worker_process_identifier and current_stat_fields[0] not in ('Z', 'X'):
                    remaining_group_processes.append(current_process_path)
            except (FileNotFoundError, ProcessLookupError, ValueError, IndexError):
                continue
        if not remaining_group_processes:
            return
        time.sleep(.1)


def open_verified_hermes_process_group(reservation_record_value):
    """시작 시각과 임의 토큰이 일치하는 리더의 안정적인 PID 핸들을 연다."""
    worker_group_identifier = reservation_record_value.get('worker_pgid')
    worker_start_token = reservation_record_value.get('worker_start_token')
    worker_process_token = reservation_record_value.get('worker_process_token')
    if type(worker_group_identifier) is not int or not 1<worker_group_identifier<=2147483647 or not isinstance(worker_start_token, str) or not isinstance(worker_process_token, str) or len(worker_process_token) != 32 or any(worker_hex_digit not in '0123456789abcdef' for worker_hex_digit in worker_process_token):
        return None
    try:
        worker_pid_descriptor = os.pidfd_open(worker_group_identifier)
    except (OSError, AttributeError):
        return None
    try:
        worker_process_path = Path(f'/proc/{worker_group_identifier}')
        worker_stat_fields = (worker_process_path / 'stat').read_text().rpartition(') ')[2].split()
        worker_environment_values = (worker_process_path / 'environ').read_bytes().split(b'\0')
        worker_expected_entry = ('SLIME_HERMES_PROCESS_TOKEN=' + worker_process_token).encode('ascii')
        if worker_stat_fields[0] in ('Z', 'X') or worker_stat_fields[19] != worker_start_token or int(worker_stat_fields[2]) != worker_group_identifier or int(worker_stat_fields[3]) != worker_group_identifier or worker_expected_entry not in worker_environment_values:
            os.close(worker_pid_descriptor)
            return None
        return worker_pid_descriptor
    except (OSError, ValueError, IndexError):
        os.close(worker_pid_descriptor)
        return None


def recover_stale_hermes_reservation(reservation_record_value):
    """실행기가 죽은 Hermes 예약은 하위 그룹 종료를 확인한 뒤에만 회수한다."""
    if reservation_record_value.get('cleanup_unverified') is True:
        # 작업 그룹 종료를 확인하지 못한 예약은 운영자가 확인할 때까지 보존한다.
        return False
    if reservation_record_value.get('service') != HERMES_SERVICE_NAME:
        # 실행기 종료만으로 다른 서비스의 하위 GPU 프로세스 종료를 입증할 수 없다.
        return False
    worker_pid_descriptor = open_verified_hermes_process_group(reservation_record_value)
    if worker_pid_descriptor is None:
        return False
    try:
        stop_hermes_worker_process_group(reservation_record_value['worker_pgid'], worker_pid_descriptor)
    except OSError:
        return False
    finally:
        os.close(worker_pid_descriptor)
    worker_job_value = reservation_record_value.get('path')
    if isinstance(worker_job_value, str):
        worker_job_path = Path(worker_job_value)
        worker_status_path = worker_job_path / WORKER_STATUS_FILENAME
        if (worker_job_path.resolve().is_relative_to(WORKFLOW_ROOT_DIRECTORY / '.tmp/test') or managed_generation_path(WORKFLOW_ROOT_DIRECTORY, worker_job_path)) and not worker_status_path.is_symlink() and worker_status_path.is_file():
            worker_status_record = json.loads(worker_status_path.read_text())
            if worker_status_record.get('status') in (WORKER_QUEUED_STATE, WORKER_RUNNING_STATE):
                write_record_atomically(worker_status_path, {'status':WORKER_FAILED_STATE, 'error':'GPU 대기열 실행기가 종료되어 Hermes 하위 프로세스를 정리했습니다.'})
    return True


def reservation_release_reason(record):
    """잠금 안에서만 호출한다. 신원을 확인할 수 없으면 회수하지 않는다."""
    boot = record.get('boot_id')
    if boot is not None:
        current = Path('/proc/sys/kernel/random/boot_id').read_text().strip()
        if not isinstance(boot, str) or str(uuid.UUID(boot)) != boot or str(uuid.UUID(current)) != current:
            raise ValueError('GPU 예약 부팅 식별 오류')
        if current != boot:
            return 'previous-boot'
    if 'pid_namespace' in record and not gpu_ticket_same_pid_namespace(record):
        raise ValueError('GPU 예약 PID 네임스페이스 미확인')
    if is_gpu_queue_executor_alive(record['pid'], record.get('pid_start_token')):
        return None
    if record.get('cleanup_unverified'):
        raise ValueError('작업 그룹 정리 미확인')
    pgid = record.get('worker_pgid')
    if (boot and 'pid_namespace' in record and record.get('pid_start_token')
            and type(pgid) is int and 1 < pgid <= 2147483647
            and isinstance(record.get('worker_start_token'), str)
            and re.fullmatch('[0-9]+', record['worker_start_token'])):
        # 그룹 리더가 종료되어도 하위 프로세스가 남아 있을 수 있다.
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return 'executor-and-group-gone'
    if record.get('service') == HERMES_SERVICE_NAME and recover_stale_hermes_reservation(record):
        return 'hermes-cleanup'
    raise ValueError('실행기 종료 후 작업 그룹 종료 미확인')


def archive_gpu_reservation(path, reason):
    archive = path.parent.parent / 'recovered'
    archive.mkdir(exist_ok=True)
    if archive.is_symlink():
        raise ValueError('GPU 회수 기록 경로 오류')
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    path.rename(archive / f'{timestamp}-{reason}-{path.name}')
    print(f'{timestamp}/gpu-queue/recovered {path.name} {reason}', flush=True)


def public_reservation_job_id(value):
    if isinstance(value, str) and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}-[a-f0-9]{8}', value):
        return value
    return None


def is_gpu_queue_executor_alive(queue_process_identifier, queue_start_token=None):
    """종료된 좀비와 PID 재사용을 살아 있는 실행기로 간주하지 않는다."""
    if type(queue_process_identifier) is not int or not 0<queue_process_identifier<=2147483647:
        raise ValueError('GPU 예약 실행기 PID 오류')
    try:
        os.kill(queue_process_identifier, 0)
    except ProcessLookupError:
        return False
    try:
        queue_stat_fields = Path(f'/proc/{queue_process_identifier}/stat').read_text().rpartition(') ')[2].split()
        return queue_stat_fields[0] not in ('Z', 'X') and (queue_start_token is None or queue_stat_fields[19] == queue_start_token)
    except FileNotFoundError:
        return False
    except (OSError, IndexError):
        return True


def execute_queued_generation(generation_job_path, recovery_ticket=None, recovery_fingerprint=None, recovery_lock_fd=None):
    """최종 관측 기록까지 삭제와 겹치지 않도록 실행 수명 잠금을 유지한다."""
    if recovery_ticket and not recovery_job_path_allowed(Path(generation_job_path)):
        raise ValueError('복구 작업 경로를 확인할 수 없습니다.')
    if recovery_ticket:
        if type(recovery_lock_fd) is not int or recovery_lock_fd < 3:
            raise ValueError('복구 잠금을 확인할 수 없습니다.')
        recovery_lock = Path(generation_job_path) / 'recovery.lock'
        current_stat = os.fstat(recovery_lock_fd)
        path_stat = recovery_lock.lstat()
        if not stat.S_ISREG(current_stat.st_mode) or not stat.S_ISREG(path_stat.st_mode) or (current_stat.st_dev, current_stat.st_ino) != (path_stat.st_dev, path_stat.st_ino):
            raise ValueError('복구 잠금 신원이 일치하지 않습니다.')
        fcntl.flock(recovery_lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        os.set_inheritable(recovery_lock_fd, True)
    current_execution_lock = Path(generation_job_path) / 'execution.lock'
    if current_execution_lock.is_symlink():
        raise ValueError('작업 실행 잠금 경로가 심볼릭 링크입니다.')
    if recovery_ticket:
        descriptor = os.open(current_execution_lock, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            os.close(descriptor)
            raise ValueError('복구 작업 잠금은 일반 파일이어야 합니다.')
        execution_handle = os.fdopen(descriptor, 'r+')
    else:
        execution_handle = current_execution_lock.open('a')
    with execution_handle as current_execution_handle:
        fcntl.flock(current_execution_handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if recovery_ticket:
            return execute_locked_generation(generation_job_path, recovery_ticket, recovery_fingerprint)
        return execute_locked_generation(generation_job_path)


def recovery_job_path_allowed(job):
    job = Path(job)
    try:
        if (not job.is_absolute() or job.is_symlink() or not job.is_dir()
                or job.resolve(strict=True) != job or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', job.name)):
            return False
        test_root = WORKFLOW_ROOT_DIRECTORY / '.tmp/test'
        return (managed_generation_path(WORKFLOW_ROOT_DIRECTORY, job) or (test_root.resolve(strict=True) == test_root and job.is_relative_to(test_root))
                or verify_hermes_resident_queue_job_path(job) or verify_writer_queue_job_path(job))
    except (OSError, ValueError, RuntimeError):
        return False


def validate_waiter_recovery(ticket_path, expected_fingerprint, job_path, *, cancelled=False):
    """작업 실행 잠금과 공용 대기열 잠금을 보유한 상태에서 재검증한다."""
    ticket = Path(ticket_path)
    job = Path(job_path)
    if (ticket.is_symlink() or ticket.parent.resolve() != GPU_QUEUE_DIRECTORY.resolve()
            or not re.fullmatch(r'[0-9]{20}-[0-9]+\.json', ticket.name)
            or not isinstance(expected_fingerprint, str) or not re.fullmatch('[a-f0-9]{64}', expected_fingerprint)):
        raise ValueError('복구 티켓 경로 또는 확인값 오류')
    raw, _ = read_bounded_gpu_observation_bytes(ticket, 65536)
    if hashlib.sha256(raw).hexdigest() != expected_fingerprint:
        raise ValueError('복구 대상 티켓이 변경됐습니다.')
    record = json.loads(raw)
    validate_gpu_ticket_process_identifier(record)
    if (record.get('path') != str(job) or not gpu_ticket_foreign_pid_namespace(record)
            or not isinstance(record.get('pid_start_token'), str) or not record['pid_start_token'].isascii()
            or not record['pid_start_token'].isdigit()
            or record.get('boot_id') != Path('/proc/sys/kernel/random/boot_id').read_text().strip()):
        raise ValueError('복구 실행기의 신원 또는 부팅 정보 오류')
    if (not recovery_job_path_allowed(job)
            or (GPU_QUEUE_DIRECTORY / 'active' / ticket.name).exists()):
        raise ValueError('복구 작업 경로 또는 활성 예약 오류')
    for reservation in list_gpu_queue_record_paths(GPU_QUEUE_DIRECTORY / 'active'):
        try:
            active_record = json.loads(read_bounded_gpu_observation_bytes(reservation, 65536)[0])
        except (OSError, ValueError, TypeError):
            raise ValueError('활성 예약을 확인할 수 없습니다.') from None
        if not isinstance(active_record, dict) or not isinstance(active_record.get('path'), str):
            raise ValueError('활성 예약의 작업 경로를 확인할 수 없습니다.')
        if active_record['path'] == str(job):
            raise ValueError('복구 대상에 활성 예약이 있습니다.')
    status = json.loads(read_bounded_gpu_observation_bytes(job / WORKER_STATUS_FILENAME, 65536)[0])
    command = json.loads(read_bounded_gpu_observation_bytes(job / WORKER_COMMAND_FILENAME, 1048576)[0])
    cancel_path = job / 'cancel.request'
    if cancelled and (cancel_path.is_symlink() or not cancel_path.is_file()):
        raise ValueError('중지 요청 기록을 확인할 수 없습니다.')
    if (not isinstance(status, dict) or status.get('status') not in ((WORKER_QUEUED_STATE, WORKER_CANCELLED_STATE) if cancelled else (WORKER_QUEUED_STATE,))
            or not isinstance(command, dict) or set(command) != {'command', 'service'}
            or not isinstance(command['command'], list) or not command['command']
            or any(not isinstance(item, str) or '\x00' in item for item in command['command'])
            or command['service'] not in GPU_MEMORY_REQUIREMENTS
            or (not cancelled and is_gpu_control_requested(cancel_path))
            or is_gpu_control_requested(job / 'pause.request')):
        raise ValueError('복구 대상이 실행 전 대기 작업이 아닙니다.')
    service = command['service']
    allowed_resident = service == HERMES_SERVICE_NAME and verify_hermes_resident_queue_job_path(job)
    allowed_writer = service == WRITER_AGENT_SERVICE and verify_writer_queue_job_path(job)
    allowed_registered = (identify_dedicated_gpu_reservation_source(str(job), service) is not None
                          or identify_gpu_queue_source(job, service) is not None)
    if not (allowed_resident or allowed_writer or allowed_registered):
        raise ValueError('자동 복구를 지원하지 않는 작업 경로입니다.')
    return record


def queue_ticket_order_ns(generation_job_path, service, now_ns):
    """대화 접수에서 시작한 상주 모델은 원래 접수 시각을 사용한다."""
    directory = Path(generation_job_path)
    resident_root = WORKFLOW_ROOT_DIRECTORY / '.local/hermes-agent/residents'
    if service != HERMES_SERVICE_NAME or directory.parent != resident_root:
        return now_ns
    request_path = directory / 'request.json'
    if request_path.is_symlink() or directory.is_symlink():
        raise ValueError('상주 모델 대기 순서 경로 오류')
    request = json.loads(request_path.read_text(encoding='utf-8'))
    if not isinstance(request, dict):
        raise ValueError('상주 모델 대기 순서 기록 오류')
    order = request.get('queue_order_ns')
    if order is None:
        return now_ns
    if type(order) is not int or not 0 < order <= now_ns:
        raise ValueError('상주 모델 대기 순서 오류')
    return order


def signal_worker(process, sig):
    if isinstance(process, residency.AdoptedWorker):
        process.send_signal(sig)
    else:
        os.killpg(process.pid, sig)


def execute_locked_generation(generation_job_path, recovery_ticket=None, recovery_fingerprint=None):
    generation_job_path = Path(generation_job_path)
    generation_command_record = json.loads((generation_job_path/WORKER_COMMAND_FILENAME).read_text())
    GPU_QUEUE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    initial_source_revision = calculate_queue_revision()
    inherited_ticket_value = os.environ.pop('SLIME_GPU_QUEUE_TICKET', None)
    if inherited_ticket_value:
        recovery_ticket = recovery_fingerprint = None
    queue_ticket_path = Path(inherited_ticket_value or recovery_ticket) if (inherited_ticket_value or recovery_ticket) else GPU_QUEUE_DIRECTORY/f'{queue_ticket_order_ns(generation_job_path, generation_command_record.get("service"), time.time_ns()):020d}-{os.getpid()}.json'
    if inherited_ticket_value:
        inherited_ticket_record = json.loads(queue_ticket_path.read_text())
        if (queue_ticket_path.resolve().parent != GPU_QUEUE_DIRECTORY.resolve() or not isinstance(inherited_ticket_record,dict)
                or set(inherited_ticket_record)-{'pid','path','pid_start_token','boot_id','pid_namespace'} or inherited_ticket_record.get('pid')!=os.getpid()
                or inherited_ticket_record.get('path')!=str(generation_job_path)):
            raise ValueError('대기열 갱신 티켓이 현재 작업과 일치하지 않습니다.')
        inspect_gpu_ticket_executor_identity(inherited_ticket_record)
    current_ticket_record={'pid':os.getpid(), 'path':str(generation_job_path)}
    try:
        current_namespace = os.readlink('/proc/self/ns/pid')
        if re.fullmatch(r'pid:\[\d+\]', current_namespace):
            current_ticket_record['pid_namespace'] = current_namespace
    except OSError:
        pass
    try:
        current_ticket_start=Path(f'/proc/{os.getpid()}/stat').read_text().rpartition(') ')[2].split()[19]
        if current_ticket_start.isascii() and current_ticket_start.isdigit():current_ticket_record['pid_start_token']=current_ticket_start
    except (OSError,IndexError):
        pass
    if 'pid_start_token' in current_ticket_record:
        try:
            current_boot_identifier=Path('/proc/sys/kernel/random/boot_id').read_text().strip()
            if str(uuid.UUID(current_boot_identifier))==current_boot_identifier:current_ticket_record['boot_id']=current_boot_identifier
        except (OSError,ValueError):
            pass
    active_reservation_directory = GPU_QUEUE_DIRECTORY/'active'
    active_reservation_directory.mkdir(exist_ok=True)
    from workflow.common.gpu_chat_admission import hold_gpu_queue_lock, clear_chat_admission_locked
    signal.signal(signal.SIGTERM, lambda *_: (generation_job_path/"cancel.request").touch())
    while True:
        if (generation_job_path / 'cancel.request').exists():
            if inherited_ticket_value:
                queue_ticket_path.unlink(missing_ok=True)
            write_record_atomically(generation_job_path / WORKER_STATUS_FILENAME, {'status':WORKER_CANCELLED_STATE})
            return 0
        if (generation_job_path / 'pause.request').exists():
            if inherited_ticket_value:
                queue_ticket_path.unlink(missing_ok=True)
            write_record_atomically(generation_job_path / WORKER_STATUS_FILENAME, {'status':WORKER_PAUSED_STATE,'message':'대기 중 일시정지'})
            return 0
        queue_lock_acquired = False
        try:
            with hold_gpu_queue_lock(GPU_QUEUE_DIRECTORY, acquire_without_wait=True):
                queue_lock_acquired = True
                if (generation_job_path / 'cancel.request').exists() or (generation_job_path / 'pause.request').exists():
                    continue
                recovery_previous_record = None
                if recovery_ticket:
                    recovery_previous_record = validate_waiter_recovery(queue_ticket_path, recovery_fingerprint, generation_job_path)
                ticket_published_successfully = False
                try:
                    write_record_atomically(queue_ticket_path,current_ticket_record)
                    ticket_published_successfully = True
                    if generation_command_record.get('service') == HERMES_SERVICE_NAME and generation_job_path.parent == WORKFLOW_ROOT_DIRECTORY / '.local/hermes-agent/residents':
                        resident_request = json.loads((generation_job_path / 'request.json').read_text(encoding='utf-8'))
                        if isinstance(resident_request, dict) and resident_request.get('queue_order_ns') is not None:
                            context = resident_request.get('context')
                            if not isinstance(context, dict) or not isinstance(context.get('session_id'), str):
                                raise ValueError('상주 모델 대화 세션을 확인할 수 없습니다.')
                            clear_chat_admission_locked(GPU_QUEUE_DIRECTORY, generation_job_path.name, context['session_id'], resident_request['queue_order_ns'])
                    if recovery_ticket:
                        print(f'GPU 대기 실행기 복구: {queue_ticket_path.name}', flush=True)
                        recovery_ticket = None
                except Exception as queue_publication_error:
                    if recovery_ticket:
                        if ticket_published_successfully:
                            write_record_atomically(queue_ticket_path, recovery_previous_record)
                        print(f'GPU 대기 실행기 복구 중단: {type(queue_publication_error).__name__}', flush=True)
                        return 1
                    if ticket_published_successfully or inherited_ticket_value:
                        queue_ticket_path.unlink(missing_ok=True)
                    write_record_atomically(generation_job_path / WORKER_STATUS_FILENAME, {'status':WORKER_FAILED_STATE, 'error':str(queue_publication_error)})
                    return 1
                break
        except BlockingIOError:
            if queue_lock_acquired:
                raise
            write_record_atomically(generation_job_path / WORKER_STATUS_FILENAME, {'status':WORKER_QUEUED_STATE, 'message':'GPU 대기열 잠금을 기다리는 중입니다.'})
            time.sleep(GPU_POLL_INTERVAL)
    active_reservation_path = active_reservation_directory/queue_ticket_path.name
    peak_memory_mib = 0
    memory_sample_count = 0
    memory_measurement_error = None
    last_memory_sample_time = 0
    generation_worker_process = None
    resident_key = None
    resident_done = False
    transferred = False
    lease = uuid.uuid4().hex
    hermes_worker_pid_descriptor = None
    hermes_group_signal_supported = False
    current_writer_cleanup_unverified = False
    current_memory_guard = None
    current_telemetry_recorder = None
    current_memory_domain = None
    consecutive_query_failures = 0
    pending_query_error = None
    try:
        with (GPU_QUEUE_DIRECTORY/'execution.lock').open('a') as gpu_execution_handle:
            while True:
                if (generation_job_path/'cancel.request').exists():
                    write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME, {'status':WORKER_CANCELLED_STATE})
                    return 0
                if (generation_job_path/'pause.request').exists():
                    message = '대기 중 일시정지'
                    if generation_command_record['service'] == MINIMAX_VIDEO_SERVICE:
                        try:
                            if read_bounded_gpu_observation_bytes(generation_job_path/'pause.request', 128)[0] == REPEATED_FAILURE_SIGNAL.encode('ascii'):
                                message = 'MiniMax 영상 생성에서 같은 오류가 2회 연속 발생해 일시정지했습니다. 원인 확인 후 생성 재개를 선택하세요.'
                        except (OSError, ValueError):
                            pass
                    write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME, {'status':WORKER_PAUSED_STATE,'message':message})
                    return 0
                reload_waiting_executor(queue_ticket_path, initial_source_revision)
                # 죽은 대기 프로세스의 표만 제거한다. 생성 기록은 보존한다.
                for previous_ticket_path in GPU_QUEUE_DIRECTORY.glob('*.json'):
                    try:
                        current_previous_ticket=json.loads(previous_ticket_path.read_text())
                        os.kill(validate_gpu_ticket_process_identifier(current_previous_ticket),0)
                    except ProcessLookupError:
                        if gpu_ticket_same_pid_namespace(current_previous_ticket):
                            previous_ticket_path.unlink(missing_ok=True)
                    except (OSError,ValueError,TypeError,KeyError): pass
                try:
                    queued_ticket_values = read_priority_tickets()
                    queue_position_value = queued_ticket_values.index(queue_ticket_path)+1
                except (OSError,ValueError,TypeError,AttributeError):
                    write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME,{'status':WORKER_QUEUED_STATE,'message':'GPU 대기열 순서를 확인할 수 없어 대기 중입니다. 기록을 확인하세요.'})
                    time.sleep(GPU_POLL_INTERVAL)
                    continue
                # 예약 잠금을 반환한 뒤에만 재시도한다. 기존 티켓과 취소·일시정지 처리를 유지한다.
                if pending_query_error:
                    consecutive_query_failures += 1
                    failure_message_text = f'GPU 메모리 조회 실패 {consecutive_query_failures}/{GPU_QUERY_FAILURE_LIMIT} ({pending_query_error})'
                    print(failure_message_text, flush=True)
                    if consecutive_query_failures >= GPU_QUERY_FAILURE_LIMIT:
                        raise GpuObservationError(failure_message_text) from pending_query_error
                    write_record_atomically(generation_job_path / WORKER_STATUS_FILENAME, {
                        'status': WORKER_QUEUED_STATE, 'queue_position': queue_position_value,
                        'message': failure_message_text + ' · 기존 순서로 재시도합니다.'})
                    pending_query_error = None
                    time.sleep(GPU_POLL_INTERVAL)
                    continue
                try:
                    current_memory_domain = read_gpu_memory_domain()
                    memory_total_value, memory_free_value = read_gpu_memory()
                except GpuObservationError as memory_query_error:
                    pending_query_error = memory_query_error
                    continue
                resident_key = residency.profile_key(WORKFLOW_ROOT_DIRECTORY, generation_job_path, generation_command_record, current_memory_domain)
                memory_estimate_record = estimate_required_memory(generation_command_record['service'], GPU_MEMORY_REQUIREMENTS[generation_command_record['service']], identify_execution_command(generation_command_record['command'], generation_job_path, current_memory_domain))
                required_memory_value = memory_estimate_record['required_memory_mib']
                if memory_total_value < required_memory_value:
                    raise ValueError(f'GPU 전체 메모리 {memory_total_value} MiB: 요구량 {required_memory_value} MiB보다 작습니다.')
                host_available_memory = None
                blocking_job_id = None
                execution_lock_acquired = False
                available_memory_value = 0
                reserved_memory_value = 0
                reserved_host_memory_value = 0
                wait_message = 'GPU 대기열 예약을 확인하는 중입니다.'
                try:
                    fcntl.flock(gpu_execution_handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    execution_lock_acquired = True
                except BlockingIOError:
                    pass
                if execution_lock_acquired:
                    try:
                        # A previous job can request a pause while this ticket waits for the lock.
                        if (generation_job_path / 'pause.request').exists() or (generation_job_path / 'cancel.request').exists():
                            continue
                        active_service_names = []
                        idle_candidate = None
                        other_idle = []
                        active_hermes_sessions = []
                        try:
                            current_reservation_paths=list_gpu_queue_record_paths(active_reservation_directory)
                        except OSError:
                            active_service_names.append('unreadable')
                            current_reservation_paths=[]
                        for reservation_path in current_reservation_paths:
                            try:
                                if reservation_path.is_symlink():raise ValueError('예약 경로 오류')
                                reservation_record = json.loads(reservation_path.read_text())
                                if (not isinstance(reservation_record,dict) or type(reservation_record.get('pid')) is not int or not 0<reservation_record['pid']<=2147483647
                                        or type(reservation_record.get('required_memory_mib')) is not int or reservation_record['required_memory_mib']<0
                                        or ('path' in reservation_record and not isinstance(reservation_record['path'],str))
                                        or ('service' in reservation_record and not isinstance(reservation_record['service'],str))
                                        or ('pid_start_token' in reservation_record and (not isinstance(reservation_record['pid_start_token'],str) or not reservation_record['pid_start_token'].isascii() or not reservation_record['pid_start_token'].isdigit()))):
                                    raise ValueError('GPU 예약 형식 오류')
                            except FileNotFoundError:
                                continue
                            except (OSError, ValueError, TypeError):
                                active_service_names.append('unreadable')
                                continue
                            try:
                                reason = reservation_release_reason(reservation_record)
                                if reason:
                                    archive_gpu_reservation(reservation_path, reason)
                                    continue
                            except (OSError, ValueError, TypeError, KeyError):
                                active_service_names.append('unreadable')
                                if not blocking_job_id:
                                    blocking_job_id = public_reservation_job_id(Path(reservation_record.get('path', '')).name)
                                continue
                            # 구형 실행기의 고정 예약도 완료된 동일 명령 측정값으로 갱신한다.
                            reservation_job_directory = Path(reservation_record['path']) if 'path' in reservation_record else None
                            if reservation_job_directory and (reservation_job_directory/WORKER_COMMAND_FILENAME).exists():
                                try:
                                    reservation_command_record = json.loads((reservation_job_directory/WORKER_COMMAND_FILENAME).read_text())
                                    reservation_memory_estimate = estimate_required_memory(reservation_command_record['service'], GPU_MEMORY_REQUIREMENTS[reservation_command_record['service']], identify_execution_command(reservation_command_record['command'], reservation_job_directory, current_memory_domain))
                                    if reservation_memory_estimate['samples'] and not reservation_record.get('resident_key'):
                                        reservation_record['required_memory_mib'] = reservation_memory_estimate['required_memory_mib']
                                        write_record_atomically(reservation_path, reservation_record)
                                except (OSError,ValueError,TypeError,KeyError,AttributeError):
                                    active_service_names.append('unreadable')
                                    blocking_job_id = blocking_job_id or public_reservation_job_id(reservation_job_directory.name)
                                    continue
                            else:
                                reservation_command_record = {}
                            reservation_service = reservation_record.get('service') or reservation_command_record.get('service') or 'unknown'
                            active_service_names.append(reservation_service)
                            if reservation_service == HERMES_SERVICE_NAME:
                                active_hermes_sessions.append(read_hermes_queue_session(reservation_job_directory) if reservation_job_directory else None)
                                if current_memory_domain == GPU_MEMORY_VRAM and reservation_job_directory and is_hermes_resident_job(reservation_job_directory):
                                    try:
                                        measured_host_memory_mib = read_worker_group_rss_kib(reservation_record['worker_pgid']) // 1024
                                    except (OSError, ValueError, TypeError, KeyError):
                                        measured_host_memory_mib = 0
                                    reserved_host_memory_value += max(0, HERMES_RESIDENT_HOST_FLOOR_MIB - measured_host_memory_mib)
                            # 실측 여유에는 이미 사용 중인 메모리가 반영되어 있다.
                            try:
                                measured_reservation_mib = read_worker_memory(reservation_record['worker_pgid'] if reservation_record.get('resident_key') and reservation_record.get('worker_pgid') else reservation_record['pid'], current_memory_domain=current_memory_domain)
                            except (OSError, ValueError, subprocess.SubprocessError):
                                measured_reservation_mib = 0
                            unused = max(0, reservation_record['required_memory_mib']-measured_reservation_mib)
                            reserved_memory_value += unused
                            if reservation_record.get('resident_state') != RESIDENT_IDLE_STATE:
                                continue
                            if reservation_service != generation_command_record['service']:
                                other_idle.append((reservation_path, reservation_record))
                            else:
                                ordered = read_priority_tickets()
                                if residency.claimable(reservation_record, resident_key, queue_ticket_path, ordered, current_ticket_record):
                                    idle_candidate = (reservation_path, reservation_record, measured_reservation_mib, unused)
                                elif ordered and ordered[0] == queue_ticket_path:
                                    reservation_record.update(resident_state=RESIDENT_STOP_STATE, release_reason=RESIDENT_RELEASE_INCOMPATIBLE)
                                    write_record_atomically(reservation_path, reservation_record)
                        # 아직 사용하지 않은 예약분만 차감해 모델 로딩 여유를 확보한다.
                        try:
                            memory_total_value, memory_free_value = read_gpu_memory()
                        except GpuObservationError as memory_query_error:
                            pending_query_error = memory_query_error
                            continue
                        consecutive_query_failures = 0
                        host_available_memory = read_host_available_memory()
                        unreserved_host_memory = max(0, host_available_memory - reserved_host_memory_value)
                        current_pool_available = calculate_gpu_pool_capacity(current_memory_domain,memory_free_value,unreserved_host_memory)
                        available_memory_value = max(0, current_pool_available-reserved_memory_value)
                        available_host_memory = max(0, host_available_memory - HOST_MEMORY_RESERVE_KIB // 1024 - reserved_host_memory_value)
                        wait_message = '대기열 실행 조건을 확인할 수 없어 대기 중입니다.'
                        if 'unreadable' in active_service_names:
                            wait_message = '실행 중인 GPU 예약을 확인할 수 없어 대기 중입니다.'
                        elif GPU_EXCLUSIVE_SERVICES.intersection(active_service_names):
                            wait_message = '공유 실행 환경 설치가 끝나기를 기다리는 중입니다.'
                        elif gpu_generation_slot_busy(generation_command_record['service'], active_service_names):
                            wait_message = GPU_GENERATION_WAIT
                        elif (current_memory_domain == GPU_MEMORY_VRAM and generation_command_record['service'] == HERMES_SERVICE_NAME
                                and is_hermes_resident_job(generation_job_path) and available_host_memory < HERMES_RESIDENT_HOST_FLOOR_MIB):
                            wait_message = 'Qwen 적재에 필요한 시스템 메모리와 보호 여유가 부족해 대기 중입니다.'
                        elif generation_command_record['service'] == HERMES_SERVICE_NAME and HERMES_SERVICE_NAME in active_service_names:
                            this_session = read_hermes_queue_session(generation_job_path)
                            if this_session is None or None in active_hermes_sessions:
                                wait_message = '실행 중인 Hermes 작업의 세션을 확인할 수 없어 대기 중입니다.'
                            elif this_session in active_hermes_sessions:
                                wait_message = '같은 대화 세션의 앞선 Hermes 작업이 끝나기를 기다리는 중입니다.'
                            elif len(active_hermes_sessions) >= 2:
                                wait_message = 'Hermes 동시 실행 한도(2개)에 도달해 대기 중입니다.'
                            elif available_memory_value < required_memory_value:
                                wait_message = 'GPU 또는 시스템 메모리 여유가 부족해 대기 중입니다.'
                        elif available_memory_value < required_memory_value:
                            # 전용 VRAM은 호스트 보호분만, 공유 GTT는 작업 예약량까지 확보해야 한다.
                            host_memory_floor_mib = HOST_MEMORY_RESERVE_KIB // 1024
                            host_reserve_exhausted = (
                                current_memory_domain == GPU_MEMORY_VRAM
                                and unreserved_host_memory < host_memory_floor_mib
                            )
                            shared_memory_exhausted = (
                                current_memory_domain == GPU_MEMORY_GTT
                                and host_available_memory - host_memory_floor_mib - reserved_memory_value < required_memory_value
                            )
                            if host_reserve_exhausted or shared_memory_exhausted:
                                wait_message = '시스템 메모리 보호 여유가 부족해 대기 중입니다.'
                            else:
                                wait_message = 'GPU 메모리 여유 또는 예약 가능량이 부족해 대기 중입니다.'
                        # 양도할 예약만 한 번 돌려 계산한다. 다른 티켓에는 이 여유를 제공하지 않는다.
                        if (resident_key and generation_command_record['service'] in active_service_names
                                and wait_message == '대기열 실행 조건을 확인할 수 없어 대기 중입니다.'):
                            wait_message = '앞선 작업이 끝나면 같은 모델을 재사용할 수 있는지 확인합니다.'
                        admission_services = active_service_names.copy()
                        admission_memory = available_memory_value
                        if idle_candidate:
                            _, previous, measured, unused = idle_candidate
                            required = max(required_memory_value, previous['required_memory_mib'])
                            capacity = current_pool_available - reserved_memory_value + unused + measured
                            if capacity >= required and available_host_memory > 0:
                                admission_services.remove(generation_command_record['service'])
                                admission_memory = capacity
                            else:
                                previous.update(resident_state=RESIDENT_STOP_STATE,release_reason=RESIDENT_RELEASE_CAPACITY)
                                write_record_atomically(idle_candidate[0],previous)
                                idle_candidate = None
                        memory_barriers = []
                        selected_ticket = select_runnable_ticket(
                            admission_memory, current_memory_domain, admission_services, active_hermes_sessions,
                            available_host_memory_mib=available_host_memory, memory_barriers=memory_barriers,
                        )
                        if memory_barriers and memory_barriers[0] in queued_ticket_values[:queue_position_value - 1]:
                            wait_message = PRIORITY_MEMORY_WAIT
                        if (selected_ticket is None and wait_message == '대기열 실행 조건을 확인할 수 없어 대기 중입니다.'
                                and has_unlocked_foreign_gpu_ticket(queued_ticket_values)):
                            wait_message = '이전 실행기의 대기 기록을 확인해야 합니다. 작업 기록과 잠금을 확인하세요.'
                            from workflow.common.gpu_queue_recovery import recover_foreign_waiters
                            if recover_foreign_waiters():
                                wait_message = '이전 GPU 대기 실행기를 기존 순서로 복구하는 중입니다.'
                        if (selected_ticket is not None and selected_ticket != queue_ticket_path
                                and wait_message != 'Qwen 적재에 필요한 시스템 메모리와 보호 여유가 부족해 대기 중입니다.'):
                            wait_message = '실행 가능한 앞선 작업이 예약되기를 기다리는 중입니다.'
                        if selected_ticket == queue_ticket_path:
                            for idle_path, idle in other_idle:
                                idle.update(resident_state=RESIDENT_STOP_STATE, release_reason=RESIDENT_RELEASE_QUEUE)
                                write_record_atomically(idle_path, idle)
                            current_queue_stat = Path(f'/proc/{os.getpid()}/stat').read_text().rpartition(') ')[2].split()
                            current_reservation_record={'pid':os.getpid(), 'pid_start_token':current_queue_stat[19], 'path':str(generation_job_path), 'service':generation_command_record['service'], 'required_memory_mib':required_memory_value}
                            if 'pid_namespace' in current_ticket_record:
                                current_reservation_record['pid_namespace'] = current_ticket_record['pid_namespace']
                            if 'boot_id' in current_ticket_record:current_reservation_record['boot_id']=current_ticket_record['boot_id']
                            if resident_key:
                                floor = max(required_memory_value, residency.PROFILES[generation_command_record['service']][1])
                                if idle_candidate:
                                    old_path, previous, _, _ = idle_candidate
                                    try:
                                        adopted = residency.AdoptedWorker(previous)
                                    except (OSError, ValueError, KeyError):
                                        previous.update(resident_state=RESIDENT_STOP_STATE, release_reason=RESIDENT_RELEASE_IDENTITY)
                                        write_record_atomically(old_path, previous)
                                        continue
                                    current_reservation_record.update({k: previous[k] for k in
                                        ('worker_pgid','worker_start_token','worker_process_token')})
                                    current_reservation_record.update(resident_key=resident_key, lease=lease,
                                        resident_state='claimed', required_memory_mib=max(floor,previous['required_memory_mib']))
                                    try:
                                        write_record_atomically(old_path,current_reservation_record)
                                    except BaseException:
                                        adopted.close()
                                        raise
                                    active_reservation_path = old_path
                                    generation_worker_process = adopted
                                elif available_memory_value >= floor and current_ticket_record.get('boot_id') and current_ticket_record.get('pid_namespace'):
                                    current_reservation_record.update(resident_key=resident_key, lease=lease,
                                        resident_state=RESIDENT_RUNNING_STATE, required_memory_mib=floor)
                                else:
                                    resident_key = None
                            if generation_worker_process is None:
                                write_record_atomically(active_reservation_path,current_reservation_record)
                            queue_ticket_path.unlink(missing_ok=True)
                            break
                    finally:
                        fcntl.flock(gpu_execution_handle, fcntl.LOCK_UN)
                queue_status_record = {'status':WORKER_QUEUED_STATE, 'queue_position':queue_position_value, 'memory_domain':current_memory_domain, 'free_memory_mib':memory_free_value, 'host_available_memory_mib':host_available_memory if host_available_memory is not None else read_host_available_memory(), 'required_memory_mib':required_memory_value, 'reserved_memory_mib':reserved_memory_value, 'reserved_host_memory_mib':reserved_host_memory_value, 'available_memory_mib':available_memory_value, 'memory_estimate':memory_estimate_record, 'message':wait_message}
                if blocking_job_id:
                    queue_status_record['blocking_job_id'] = blocking_job_id
                write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME, queue_status_record)
                print(f'{time.strftime("%Y-%m-%dT%H:%M:%S")}/gpu-queue/wait {queue_status_record}', flush=True)
                time.sleep(GPU_POLL_INTERVAL)
            queue_ticket_path.unlink(missing_ok=True)
            current_telemetry_recorder = QueueGenerationTelemetry(generation_job_path, identify_execution_command(generation_command_record['command'], generation_job_path))
            if isinstance(generation_worker_process, residency.AdoptedWorker):
                current_telemetry_recorder.resident_worker_pid = generation_worker_process.pid
                # 다음 작업 로그는 인계받은 작업자와 실행기가 각자 append한다.
                for fd in (1, 2):
                    if stat.S_ISREG(os.fstat(fd).st_mode):
                        fcntl.fcntl(fd, fcntl.F_SETFL, fcntl.fcntl(fd, fcntl.F_GETFL) | os.O_APPEND)
            current_telemetry_recorder.capture_generation_memory()
            current_telemetry_recorder.save_generation_metrics()
            write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME, {'status':WORKER_RUNNING_STATE, 'memory_estimate':memory_estimate_record})
            current_telemetry_recorder.start_generation_telemetry()
            worker_process_token = uuid.uuid4().hex
            worker_environment_values = dict(os.environ, SLIME_GPU_RESERVATION_PATH=str(active_reservation_path.resolve()))
            if worker_process_token is not None:
                worker_environment_values['SLIME_HERMES_PROCESS_TOKEN'] = worker_process_token
            worker_environment_values.pop(residency.RESIDENT_KEY_ENV, None)
            if resident_key:
                worker_environment_values[residency.RESIDENT_KEY_ENV] = resident_key
            if generation_worker_process is None:
                generation_worker_process = subprocess.Popen(generation_command_record['command'], start_new_session=True, env=worker_environment_values)
            else:
                worker_process_token = current_reservation_record['worker_process_token']
                with hold_gpu_queue_lock(GPU_QUEUE_DIRECTORY):
                    current_reservation_record.update(resident_state=RESIDENT_RUNNING_STATE)
                    write_record_atomically(active_reservation_path,current_reservation_record)
                print('GPU 상주 작업자 인수', generation_worker_process.pid, flush=True)
            if generation_command_record['service'] == HERMES_SERVICE_NAME:
                hermes_worker_pid_descriptor = os.pidfd_open(generation_worker_process.pid)
                signal.pidfd_send_signal(hermes_worker_pid_descriptor, 0, None, HERMES_PIDFD_GROUP_FLAG)
                hermes_group_signal_supported = True
                worker_stat_fields = Path(f'/proc/{generation_worker_process.pid}/stat').read_text().rpartition(') ')[2].split()
                fcntl.flock(gpu_execution_handle, fcntl.LOCK_EX)
                try:
                    current_reservation_record = json.loads(active_reservation_path.read_text())
                    current_reservation_record['worker_pgid'] = generation_worker_process.pid
                    current_reservation_record['worker_start_token'] = worker_stat_fields[19]
                    current_reservation_record['worker_process_token'] = worker_process_token
                    write_record_atomically(active_reservation_path, current_reservation_record)
                finally:
                    fcntl.flock(gpu_execution_handle, fcntl.LOCK_UN)
            if generation_command_record['service']!=HERMES_SERVICE_NAME and not isinstance(generation_worker_process, residency.AdoptedWorker):
                try:
                    current_writer_stat_fields=Path(f'/proc/{generation_worker_process.pid}/stat').read_text().rpartition(') ')[2].split()
                    if int(current_writer_stat_fields[2])!=generation_worker_process.pid or int(current_writer_stat_fields[3])!=generation_worker_process.pid:
                        raise ValueError('작업 그룹 식별 오류')
                    fcntl.flock(gpu_execution_handle,fcntl.LOCK_EX)
                    try:
                        current_reservation_record=json.loads(active_reservation_path.read_text())
                        current_reservation_record.update(worker_pgid=generation_worker_process.pid,worker_start_token=current_writer_stat_fields[19],worker_process_token=worker_process_token)
                        write_record_atomically(active_reservation_path,current_reservation_record)
                    finally:
                        fcntl.flock(gpu_execution_handle,fcntl.LOCK_UN)
                except (OSError,ValueError,TypeError,IndexError):
                    # 식별을 기록하지 못해도 이후 정리 미확인 예약은 자동 회수하지 않는다.
                    pass
            if generation_command_record['service']==HERMES_SERVICE_NAME:
                current_memory_guard = start_host_memory_guard(generation_worker_process,current_include_group=True,
                    current_terminate_callback=lambda:signal.pidfd_send_signal(hermes_worker_pid_descriptor,signal.SIGKILL,None,HERMES_PIDFD_GROUP_FLAG))
            elif generation_command_record['service']==WRITER_AGENT_SERVICE and generation_command_record['command'][1:3]==['-m','generators.writer_agent.jobs']:
                current_memory_guard = start_host_memory_guard(generation_worker_process, current_include_group=True)
            elif generation_command_record['service'] in (MINIMAX_VIDEO_SERVICE, MINIMAX_REFERENCE_SERVICE):
                current_memory_guard = start_host_memory_guard(generation_worker_process, current_include_group=True,
                    current_swap_aware=True, low_swap_reserve_kib=3 * 1024 * 1024,
                    pause_on_warning=generation_command_record['service'] == MINIMAX_REFERENCE_SERVICE)
            elif generation_command_record['service'] in ('minimax-h3-experiment',MINIMAX_IMAGE_SERVICE):
                current_memory_guard = start_host_memory_guard(generation_worker_process, current_include_group=True, current_swap_aware=True)
            elif len(generation_command_record['command'])>1 and Path(generation_command_record['command'][1]).resolve()==WORKFLOW_ROOT_DIRECTORY/'generators/kimodo/migraphx_build_worker.py':
                current_memory_guard = start_host_memory_guard(generation_worker_process, current_include_group=True)
            elif len(generation_command_record['command']) > 1 and any(Path(current_argument_value).resolve() in (WORKFLOW_ROOT_DIRECTORY/'generators/kimodo/worker.py', WORKFLOW_ROOT_DIRECTORY/'generators/music/worker.py', WORKFLOW_ROOT_DIRECTORY/'generators/prompt_translation/worker.py') for current_argument_value in generation_command_record['command'][1:3]):
                if generation_command_record['service']==PROMPT_TRANSLATION_SERVICE:
                    current_memory_guard = start_host_memory_guard(generation_worker_process, current_include_group=True)
                else:
                    current_memory_guard = start_host_memory_guard(generation_worker_process)
            while generation_worker_process.poll() is None:
                if (generation_job_path/'cancel.request').exists():
                    if generation_command_record['service'] == WRITER_AGENT_SERVICE:
                        # 종료 확인 전에 실행기가 죽어도 예약이 자동 해제되지 않도록 기록한다.
                        current_writer_cleanup_unverified = True
                        fcntl.flock(gpu_execution_handle, fcntl.LOCK_EX)
                        try:
                            current_reservation_record=json.loads(active_reservation_path.read_text())
                            current_reservation_record.update(cleanup_unverified=True,worker_pgid=generation_worker_process.pid)
                            write_record_atomically(active_reservation_path,current_reservation_record)
                        finally:
                            fcntl.flock(gpu_execution_handle, fcntl.LOCK_UN)
                        current_writer_pid_descriptor=os.pidfd_open(generation_worker_process.pid)
                        try:
                            stop_hermes_worker_process_group(generation_worker_process.pid,current_writer_pid_descriptor)
                        finally:
                            os.close(current_writer_pid_descriptor)
                        generation_worker_process.wait()
                        current_writer_cleanup_unverified = False
                        break
                    if generation_command_record['service'] == HERMES_SERVICE_NAME:
                        try:
                            signal.pidfd_send_signal(hermes_worker_pid_descriptor, signal.SIGTERM, None, HERMES_PIDFD_GROUP_FLAG)
                        except ProcessLookupError:
                            pass
                    else:
                        signal_worker(generation_worker_process, signal.SIGTERM)
                    try: generation_worker_process.wait(timeout=30 if generation_command_record['service'] == HERMES_SERVICE_NAME else 5)
                    except subprocess.TimeoutExpired:
                        if generation_command_record['service'] == HERMES_SERVICE_NAME:
                            try:
                                signal.pidfd_send_signal(hermes_worker_pid_descriptor, signal.SIGKILL, None, HERMES_PIDFD_GROUP_FLAG)
                            except ProcessLookupError:
                                pass
                        else:
                            signal_worker(generation_worker_process, signal.SIGKILL)
                        generation_worker_process.wait()
                    break
                if resident_key and (generation_job_path/'resident-ready.json').is_file():
                    ready = residency.read(generation_job_path/'resident-ready.json')
                    if ready == {'lease':lease,'pid':generation_worker_process.pid}:
                        resident_done = True
                        break
                if time.monotonic()-last_memory_sample_time >= GPU_POLL_INTERVAL:
                    last_memory_sample_time = time.monotonic()
                    try:
                        peak_memory_mib = max(peak_memory_mib, read_worker_memory(generation_worker_process.pid, current_memory_domain=current_memory_domain))
                        memory_sample_count += 1
                    except (OSError, ValueError, subprocess.SubprocessError) as measurement_error:
                        memory_measurement_error = str(measurement_error)
                time.sleep(.25)
            generation_exit_value = 0 if resident_done else generation_worker_process.returncode
            if generation_command_record['service'] == HERMES_SERVICE_NAME:
                stop_hermes_worker_process_group(generation_worker_process.pid, hermes_worker_pid_descriptor)
            if current_memory_guard is not None:
                current_memory_guard[0].set()
                current_memory_guard[1].join()
            generation_status_record = json.loads((generation_job_path/WORKER_STATUS_FILENAME).read_text())
            if (generation_job_path/'cancel.request').exists(): generation_status_record = {'status':WORKER_CANCELLED_STATE}
            elif current_memory_guard is not None and current_memory_guard[2].get('error'):
                generation_status_record = {'status':WORKER_FAILED_STATE, 'exit_code':generation_exit_value, 'error':current_memory_guard[2]['error']}
            elif generation_exit_value == 0 and (generation_job_path/'stage-pause.json').exists():
                generation_status_record = {'status':WORKER_PAUSED_STATE,'message':'단계 결과를 확인한 뒤 다음 단계로 진행하세요.'}
            elif generation_status_record['status'] in (WORKER_RUNNING_STATE,WORKER_QUEUED_STATE):
                generation_status_record = {'status':WORKER_COMPLETED_STATE if generation_exit_value == 0 else WORKER_FAILED_STATE, 'exit_code':generation_exit_value}
            if generation_status_record.get('status') == WORKER_COMPLETED_STATE:
                generation_status_record.setdefault('completed_at', datetime.now(timezone.utc).isoformat())
            write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME, generation_status_record)
            if generation_command_record['service'] == MINIMAX_VIDEO_SERVICE:
                from workflow.common.minimax_failure_guard import record_outcome
                try:
                    jobs = resolve_queue_storage(WORKFLOW_ROOT_DIRECTORY, MINIMAX_VIDEO_SERVICE)
                    record_outcome(GPU_QUEUE_DIRECTORY, jobs, generation_job_path, generation_status_record)
                except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
                    print('MiniMax 반복 실패 확인 오류', exc, flush=True)
            if resident_done and generation_status_record['status']==WORKER_COMPLETED_STATE:
                current_telemetry_recorder.finish_generation_telemetry(WORKER_COMPLETED_STATE)
                current_telemetry_recorder = None
                try:
                    transferred = residency.offer(active_reservation_path, generation_worker_process, resident_key,
                        read_priority_tickets, lambda: read_host_available_memory() <= HOST_MEMORY_RESERVE_KIB//1024,
                        WORKFLOW_ROOT_DIRECTORY, current_memory_domain)
                    if not transferred:
                        generation_worker_process.wait(timeout=5)
                except (OSError, ValueError, KeyError, subprocess.TimeoutExpired) as error:
                    print('GPU 상주 반환 확인', error, flush=True)
                    # 양도 직후 예외가 나더라도 새 소유자의 작업자와 예약은 건드리지 않는다.
                    with hold_gpu_queue_lock(GPU_QUEUE_DIRECTORY):
                        if not active_reservation_path.exists():
                            transferred = True
                        else:
                            state = residency.read(active_reservation_path)
                            transferred = state.get('lease') != lease
                            if not transferred:
                                state.update(resident_state=RESIDENT_STOP_STATE)
                                write_record_atomically(active_reservation_path,state)
            return generation_exit_value
    except Exception as generation_error_value:
        write_record_atomically(generation_job_path/WORKER_STATUS_FILENAME, {'status':WORKER_FAILED_STATE, 'error':str(generation_error_value)})
        print(f'GPU 대기 실행 실패: {generation_error_value}', flush=True)
        if generation_command_record.get('service') == MINIMAX_IMAGE_SERVICE:
            traceback.print_exc()
        return 1
    finally:
        if current_memory_guard is not None:
            current_memory_guard[0].set()
            current_memory_guard[1].join()
        queue_ticket_path.unlink(missing_ok=True)
        if generation_worker_process is not None and generation_command_record['service'] == HERMES_SERVICE_NAME:
            try:
                if hermes_worker_pid_descriptor is not None and hermes_group_signal_supported:
                    stop_hermes_worker_process_group(generation_worker_process.pid, hermes_worker_pid_descriptor)
                elif generation_worker_process.poll() is None:
                    generation_worker_process.kill()
                generation_worker_process.wait()
            finally:
                if hermes_worker_pid_descriptor is not None:
                    os.close(hermes_worker_pid_descriptor)
        elif not transferred and generation_worker_process is not None and generation_worker_process.poll() is None:
            try:
                signal_worker(generation_worker_process, signal.SIGKILL)
            except ProcessLookupError:
                pass  # poll 직후 그룹이 종료된 경우에도 wait와 예약 해제를 마친다.
            generation_worker_process.wait()
        if isinstance(generation_worker_process,residency.AdoptedWorker):
            generation_worker_process.close()
        if not transferred and not current_writer_cleanup_unverified:
            active_reservation_path.unlink(missing_ok=True)
        try:
            if generation_worker_process is not None:
                final_status = json.loads((generation_job_path/WORKER_STATUS_FILENAME).read_text())['status']
                observation_record = save_memory_observation(generation_command_record['service'], generation_job_path, peak_memory_mib, memory_sample_count, final_status, memory_measurement_error, identify_execution_command(generation_command_record['command'], generation_job_path, current_memory_domain))
                write_record_atomically(generation_job_path/'gpu-memory.json', observation_record)
        finally:
            if current_telemetry_recorder is not None:
                current_final_status = json.loads((generation_job_path/WORKER_STATUS_FILENAME).read_text())['status']
                current_telemetry_recorder.finish_generation_telemetry(current_final_status)


if __name__ == '__main__':
    queue_argument_parser = argparse.ArgumentParser()
    queue_argument_parser.add_argument('--job-dir', required=True)
    queue_argument_parser.add_argument('--recover-ticket')
    queue_argument_parser.add_argument('--recovery-fingerprint')
    queue_argument_parser.add_argument('--recovery-lock-fd', type=int)
    parsed_queue_args = queue_argument_parser.parse_args()
    if len([item for item in (parsed_queue_args.recover_ticket, parsed_queue_args.recovery_fingerprint, parsed_queue_args.recovery_lock_fd) if item is not None]) not in (0, 3):
        queue_argument_parser.error('복구 티켓·확인값·잠금을 함께 전달하세요.')
    sys.exit(execute_queued_generation(parsed_queue_args.job_dir, parsed_queue_args.recover_ticket, parsed_queue_args.recovery_fingerprint, parsed_queue_args.recovery_lock_fd))



def identify_gpu_queue_source(current_job_path,current_queue_service,current_workflow_root=None):
    """허용된 작업 루트와 원본 티켓 경로가 일치하면 서비스 ID만 반환한다."""
    import re
    current_root_path=Path(current_workflow_root or WORKFLOW_ROOT_DIRECTORY)
    current_storage_paths={name:name for name in ('kimodo','dwpose')}
    current_expected_service=GPU_IMAGE_SERVICE
    if current_queue_service!=current_expected_service:
        return None
    current_path_value=Path(current_job_path)
    if not current_path_value.is_absolute() or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',current_path_value.name):
        return None
    try:
        if current_root_path.is_symlink() or not current_root_path.is_dir():return None
        current_source_values=[]
        for current_service_name,current_directory_name in current_storage_paths.items():
            try:
                current_storage_path=resolve_queue_storage(current_root_path,current_directory_name)
            except (OSError, ValueError, RuntimeError):
                continue
            if current_storage_path.is_symlink() or not current_storage_path.is_dir() or current_storage_path.resolve()!=current_storage_path.absolute():continue
            current_expected_path=current_storage_path/current_path_value.name
            if current_expected_path.is_symlink() or not current_expected_path.is_dir():continue
            if current_path_value==current_expected_path and current_path_value.resolve()==current_expected_path.resolve():
                current_source_values.append(current_service_name)
        return current_source_values[0] if len(current_source_values)==1 else None
    except (OSError,ValueError,RuntimeError):
        return None



def is_dedicated_gpu_source_verifiable(current_queue_service):
    """원 서비스 작업 루트를 지정해 검증할 수 있는 대기열 서비스다."""
    from generators.music.service_constants import AUDIO_SERVICE_NAMES
    return current_queue_service in (*AUDIO_SERVICE_NAMES,PROMPT_TRANSLATION_SERVICE,'minimax-h3-experiment',MINIMAX_VIDEO_SERVICE,MINIMAX_REFERENCE_SERVICE,MINIMAX_IMAGE_SERVICE,'review-capture')


def identify_dedicated_gpu_reservation_source(current_job_path,current_queue_service,current_workflow_root=None):
    """독립 대기열 서비스의 등록된 작업 디렉터리를 검증한다."""
    import re
    from generators.music.service_constants import AUDIO_SERVICE_NAMES
    current_source_directories={current_audio_name:current_audio_name for current_audio_name in AUDIO_SERVICE_NAMES}
    current_source_directories.update({'prompt-translation':'prompt-translation','minimax-h3-experiment':'minimax-h3-experiment','minimax-h3-i2v':'minimax-h3-i2v','minimax-h3-ref2va':'minimax-h3-ref2va','minimax-h3-image':'minimax-h3-image','review-capture':'review-capture'})
    current_directory_name=current_source_directories.get(current_queue_service)
    if current_directory_name is None or not isinstance(current_job_path,str):return None
    current_root_path=Path(current_workflow_root or WORKFLOW_ROOT_DIRECTORY)
    current_path_value=Path(current_job_path)
    if not current_path_value.is_absolute() or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}',current_path_value.name):return None
    try:
        current_service_root=resolve_queue_storage(current_root_path,current_directory_name)
        if current_service_root.resolve()!=current_service_root.absolute():return None
        current_expected_path=current_service_root/current_path_value.name
        for current_path_part in (current_root_path,current_service_root,current_expected_path):
            if current_path_part.is_symlink() or not current_path_part.is_dir():return None
        if current_path_value!=current_expected_path or current_path_value.resolve()!=current_expected_path.resolve():return None
        return current_queue_service
    except (OSError,ValueError,RuntimeError):
        return None



def verify_writer_queue_job_path(current_job_path):
    """설정된 작가 저장소의 작업 경로인지 부작용 없이 확인한다."""
    import yaml
    from generators.writer_agent.documents import DEFAULT_WORKSPACE_CONFIG, UniqueDocumentLoader, WORKSPACE_REQUIRED_FIELDS
    from generators.writer_agent.jobs import JOB_IDENTIFIER_PATTERN
    current_job_path=Path(current_job_path)
    if not current_job_path.is_absolute() or not JOB_IDENTIFIER_PATTERN.fullmatch(current_job_path.name):return False
    current_config_path=Path(os.environ.get('SLIME_WRITER_WORKSPACE_CONFIG',str(DEFAULT_WORKSPACE_CONFIG)))
    if not current_config_path.is_absolute():raise ValueError('작가 작업 공간 설정 경로 오류')
    try:current_resolved_config=current_config_path.resolve(strict=True)
    except (OSError,RuntimeError) as current_path_error:raise ValueError('작가 작업 공간 설정 경로를 확인할 수 없습니다.') from current_path_error
    current_config_bytes,_=read_bounded_gpu_observation_bytes(current_resolved_config,GPU_OBSERVATION_MAXIMUM_BYTES)
    try:current_config_record=yaml.load(current_config_bytes,Loader=UniqueDocumentLoader)
    except yaml.YAMLError as current_config_error:raise ValueError('작가 작업 공간 설정을 확인할 수 없습니다.') from current_config_error
    if not isinstance(current_config_record,dict) or set(current_config_record)!=WORKSPACE_REQUIRED_FIELDS or type(current_config_record.get('schema_version')) is not int or current_config_record['schema_version']!=1:return False
    current_root_value=current_config_record.get('state_root')
    if not isinstance(current_root_value,str) or not Path(current_root_value).is_absolute():return False
    try:current_state_root=Path(current_root_value).resolve()
    except (OSError,RuntimeError) as current_path_error:raise ValueError('작가 작업 저장소 경로를 확인할 수 없습니다.') from current_path_error
    current_jobs_root=current_state_root/'jobs'
    current_expected_path=current_jobs_root/current_job_path.name
    if not current_state_root.is_dir() or current_jobs_root.is_symlink() or not current_jobs_root.is_dir() or current_expected_path.is_symlink() or not current_expected_path.is_dir():return False
    if current_job_path!=current_expected_path or current_job_path.resolve()!=current_expected_path:return False
    try:current_rechecked_path=current_config_path.resolve(strict=True)
    except (OSError,RuntimeError) as current_path_error:raise ValueError('작가 작업 공간 설정 경로가 조회 중 변경됐습니다.') from current_path_error
    if current_rechecked_path!=current_resolved_config:raise ValueError('작가 작업 공간 설정 경로가 조회 중 변경됐습니다.')
    current_rechecked_bytes,_=read_bounded_gpu_observation_bytes(current_resolved_config,GPU_OBSERVATION_MAXIMUM_BYTES)
    if current_rechecked_bytes!=current_config_bytes:raise ValueError('작가 작업 공간 설정이 조회 중 변경됐습니다.')
    return True


def verify_hermes_resident_queue_job_path(job_path):
    """허용된 상주 모델 디렉터리와 접수 기록만 공용 관측에 포함한다."""
    path = Path(job_path)
    root = WORKFLOW_ROOT_DIRECTORY / '.local/hermes-agent/residents'
    if (not path.is_absolute() or path.parent != root or root.is_symlink() or path.is_symlink()
            or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}', path.name) or not path.is_dir()):
        return False
    try:
        if root.resolve(strict=True) != root or path.resolve(strict=True) != path:
            return False
        request = json.loads(read_bounded_gpu_observation_bytes(path / 'request.json', 4096)[0])
        receipt = json.loads(read_bounded_gpu_observation_bytes(path / 'launch.json', 4096)[0])
        context = request.get('context') if isinstance(request, dict) else None
        return (request.get('model_profile') == COMPLEX_MODEL and isinstance(context, dict)
                and set(context) == {'session_id'} and isinstance(context.get('session_id'), str)
                and re.fullmatch(r'[a-f0-9]{32}', context['session_id']) is not None
                and receipt in ({'id':path.name, 'state':'dispatching'}, {'id':path.name, 'state':'accepted'}))
    except (OSError, ValueError, TypeError, AttributeError):
        return False


def list_waiting_gpu_jobs(include_source_identity=False,observation_limits=False,include_order=False):
    """살아 있는 대기 실행기의 작업 목록만 읽는다."""
    waiting_job_records=[]
    priority_values = read_gpu_priority_order(observation_limits=observation_limits) if include_order or include_source_identity else None
    for waiting_ticket_path in read_priority_tickets(observation_limits, priority_values=priority_values):
        try:
            current_before_revision=(fingerprint_gpu_queue_ticket(waiting_ticket_path,observation_limits=True) if observation_limits else fingerprint_gpu_queue_ticket(waiting_ticket_path)) if include_source_identity else None
            waiting_ticket_record=json.loads(read_bounded_gpu_observation_bytes(waiting_ticket_path,65536)[0]) if observation_limits else json.loads(waiting_ticket_path.read_text())
            current_ticket_pid=validate_gpu_ticket_process_identifier(waiting_ticket_record) if include_source_identity or observation_limits else waiting_ticket_record['pid']
            foreign_live=False
            try:
                os.kill(current_ticket_pid,0)
                if 'pid_namespace' in waiting_ticket_record and not gpu_ticket_same_pid_namespace(waiting_ticket_record):
                    raise ProcessLookupError('다른 PID 네임스페이스')
            except ProcessLookupError:
                if gpu_ticket_foreign_pid_namespace(waiting_ticket_record) and gpu_ticket_execution_lock_held(waiting_ticket_record):
                    foreign_live=True
                elif gpu_ticket_same_pid_namespace(waiting_ticket_record):
                    continue
                else:
                    raise ValueError('대기 실행기의 생존 여부를 확인할 수 없습니다.')
            waiting_job_directory=Path(waiting_ticket_record['path'])
            current_external_job=not (waiting_job_directory.resolve().is_relative_to(WORKFLOW_ROOT_DIRECTORY/'.tmp') or managed_generation_path(WORKFLOW_ROOT_DIRECTORY, waiting_job_directory))
            current_resident_verified = current_external_job and verify_hermes_resident_queue_job_path(waiting_job_directory)
            if observation_limits and current_external_job and not current_resident_verified:
                try:current_writer_verified=verify_writer_queue_job_path(waiting_job_directory)
                except (OSError,RuntimeError) as current_path_error:raise ValueError('대기 티켓의 작업 경로와 서비스를 확인할 수 없습니다.') from current_path_error
                if not current_writer_verified:raise ValueError('대기 티켓의 작업 경로와 서비스를 확인할 수 없습니다.')
            waiting_status_record=json.loads(read_bounded_gpu_observation_bytes(waiting_job_directory/WORKER_STATUS_FILENAME,GPU_OBSERVATION_MAXIMUM_BYTES)[0]) if observation_limits else json.loads((waiting_job_directory/WORKER_STATUS_FILENAME).read_text())
            if (include_source_identity or observation_limits) and (not isinstance(waiting_status_record,dict) or waiting_status_record.get('status') not in (WORKER_QUEUED_STATE,WORKER_RUNNING_STATE,WORKER_COMPLETED_STATE,WORKER_FAILED_STATE,WORKER_CANCELLED_STATE,'canceled',WORKER_PAUSED_STATE)):
                raise ValueError('대기 티켓의 작업 상태를 확인할 수 없습니다.')
            if waiting_status_record['status']!=WORKER_QUEUED_STATE:continue
            waiting_command_record=json.loads(read_bounded_gpu_observation_bytes(waiting_job_directory/WORKER_COMMAND_FILENAME,GPU_OBSERVATION_MAXIMUM_BYTES)[0]) if observation_limits else json.loads((waiting_job_directory/WORKER_COMMAND_FILENAME).read_text())
            if (include_source_identity or observation_limits) and (not isinstance(waiting_command_record,dict) or not isinstance(waiting_command_record.get('service'),str) or not waiting_command_record['service'].strip()):
                raise ValueError('대기 티켓의 작업 서비스 형식을 확인할 수 없습니다.')
            if observation_limits and not current_external_job and waiting_command_record['service']==WRITER_AGENT_SERVICE:
                try:current_writer_verified=verify_writer_queue_job_path(waiting_job_directory)
                except (OSError,RuntimeError) as current_path_error:raise ValueError('대기 티켓의 작업 경로와 서비스를 확인할 수 없습니다.') from current_path_error
                if not current_writer_verified:raise ValueError('대기 티켓의 작업 경로와 서비스를 확인할 수 없습니다.')
            if current_resident_verified:
                command = waiting_command_record.get('command')
                if (waiting_command_record.get('service') != HERMES_SERVICE_NAME or not isinstance(command, list) or len(command) != 3
                        or not all(isinstance(part, str) for part in command)
                        or command[1] != str(WORKFLOW_ROOT_DIRECTORY / 'workflow/domains/hermes_agent/resident_worker.py')
                        or command[2] != str(waiting_job_directory)):
                    raise ValueError('상주 모델 대기 명령을 확인할 수 없습니다.')
            if current_external_job and not current_resident_verified and waiting_command_record.get('service')!=WRITER_AGENT_SERVICE:
                if observation_limits:raise ValueError('대기 티켓의 작업 경로와 서비스를 확인할 수 없습니다.')
                continue
            waiting_job_record={'id':waiting_job_directory.name,'service':waiting_command_record['service']}
            if include_order:
                name_match = re.fullmatch(r'([0-9]{20})-[1-9][0-9]*\.json', waiting_ticket_path.name)
                if name_match is None or int(name_match.group(1)) <= 0:
                    raise ValueError('GPU 대기 티켓의 접수 순서를 확인할 수 없습니다.')
                waiting_job_record['order_ns'] = str(int(name_match.group(1)))
                waiting_job_record['priority'] = priority_values.get(waiting_ticket_path.name, 0)
            if include_order or include_source_identity:
                queue_wait_message = waiting_status_record.get('message')
                if isinstance(queue_wait_message, str) and queue_wait_message in GPU_QUEUE_PUBLIC_WAIT_MESSAGES:
                    blocking_id = public_reservation_job_id(waiting_status_record.get('blocking_job_id'))
                    waiting_job_record['wait_reason'] = queue_wait_message
                    if blocking_id:
                        waiting_job_record['wait_reason'] += f' · 예약 작업 ID {blocking_id}'
            if include_order:
                hermes_session_job_root = WORKFLOW_ROOT_DIRECTORY / '.tmp/test/hermes-agent/jobs'
                waiting_job_record['session_job'] = (waiting_command_record['service'] == HERMES_SERVICE_NAME
                    and waiting_job_directory.parent == hermes_session_job_root and not waiting_job_directory.is_symlink()
                    and waiting_job_directory.resolve() == waiting_job_directory)
            if include_source_identity:
                waiting_job_record['executor_identity']=GPU_EXECUTOR_UNVERIFIED if foreign_live else inspect_gpu_ticket_executor_identity(waiting_ticket_record)
                current_after_revision=fingerprint_gpu_queue_ticket(waiting_ticket_path,observation_limits=True) if observation_limits else fingerprint_gpu_queue_ticket(waiting_ticket_path)
                if current_before_revision!=current_after_revision:
                    raise ValueError('대기 티켓이 조회 중 변경됐습니다.')
                waiting_job_record['ticket_revision'] = priority_review_revision(current_after_revision, priority_values.get(waiting_ticket_path.name, 0))
                current_source_service=identify_gpu_queue_source(waiting_job_directory,waiting_command_record['service'])
                if current_source_service is None and is_dedicated_gpu_source_verifiable(waiting_command_record['service']):
                    current_source_service=identify_dedicated_gpu_reservation_source(str(waiting_job_directory),waiting_command_record['service'])
                if current_source_service is not None:
                    waiting_job_record['source_service']=current_source_service
            waiting_job_records.append(waiting_job_record)
        except FileNotFoundError:
            if not include_source_identity and not observation_limits:
                continue
            try:
                waiting_ticket_path.lstat()
            except FileNotFoundError:
                continue
            raise ValueError('살아 있는 대기 티켓의 작업 기록을 확인할 수 없습니다.')
        except ProcessLookupError:
            continue
    return {'jobs':waiting_job_records}
