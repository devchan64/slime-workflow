"""GPU 작업별 실측 최고 메모리 기록과 보수적 예약량 추정."""
from workflow.common.generation_storage import resolve_generation_paths
import json
import fcntl
import os
from pathlib import Path
import subprocess
import time
from workflow.common.gpu_job_contract import (
    GPU_BYTE_UNIT,
    GPU_EMPTY_PROCESS_MESSAGE,
    GPU_MEMORY_GTT,
    GPU_MEMORY_VRAM,
    HERMES_SERVICE_NAME,
    MINIMAX_IMAGE_SERVICE,
    MINIMAX_VIDEO_SERVICE,
    PROMPT_TRANSLATION_SERVICE,
    UNIRIG_EXPERIMENT_SERVICE,
    WORKER_COMPLETED_STATE,
    WRITER_AGENT_SERVICE,
)
from workflow.common.generation_records import write_record_atomically


COMBINED_MEMORY_DOMAIN = 'combined'
HERMES_COMMAND_PREFIX = 'hermes:'

WORKFLOW_ROOT_DIRECTORY = Path(__file__).resolve().parents[2]

FL2VA_JOB_DIRECTORY = resolve_generation_paths(WORKFLOW_ROOT_DIRECTORY, MINIMAX_VIDEO_SERVICE)[0]
MEMORY_HISTORY_DIRECTORY = Path(__file__).resolve().parents[2]/'.tmp/gpu-memory-history'


def read_worker_memory(worker_pid, current_memory_domain=COMBINED_MEMORY_DOMAIN):
    if current_memory_domain not in (COMBINED_MEMORY_DOMAIN, GPU_MEMORY_GTT, GPU_MEMORY_VRAM):
        raise ValueError('알 수 없는 GPU 메모리 영역입니다.')
    parent_process_map = {}
    for process_path in Path('/proc').glob('[0-9]*/stat'):
        try:
            fields = process_path.read_text().rsplit(') ', 1)[1].split()
            parent_process_map[int(process_path.parent.name)] = int(fields[1])
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
    worker_process_ids = {worker_pid}
    while True:
        descendants = {pid for pid, parent in parent_process_map.items() if parent in worker_process_ids}
        if descendants <= worker_process_ids:
            break
        worker_process_ids.update(descendants)
    query_result = subprocess.run(['amd-smi', 'process', '--json'], capture_output=True, text=True, check=True, timeout=10)
    total_memory_mib = 0
    for current_device_record in json.loads(query_result.stdout):
        for current_process_record in current_device_record.get('process_list', []):
            current_process_values = current_process_record['process_info']
            if current_process_values == GPU_EMPTY_PROCESS_MESSAGE:
                continue
            if current_process_values['pid'] in worker_process_ids:
                try:
                    current_memory_records = current_process_values['memory_usage']
                    current_domain_names = (GPU_MEMORY_VRAM,GPU_MEMORY_GTT) if current_memory_domain == COMBINED_MEMORY_DOMAIN else (current_memory_domain,)
                    current_gpu_memory = [current_memory_records[f'{current_domain_name}_mem'] for current_domain_name in current_domain_names]
                    if any(current_memory_record['unit'] != GPU_BYTE_UNIT or not isinstance(current_memory_record['value'], int) or current_memory_record['value'] < 0 for current_memory_record in current_gpu_memory):
                        raise ValueError('AMD 프로세스 GPU 메모리 값 오류')
                    total_memory_mib += (sum(current_memory_record['value'] for current_memory_record in current_gpu_memory) + 1048575) // 1048576
                except (KeyError, TypeError) as current_measurement_error:
                    raise ValueError('AMD 프로세스 GPU 메모리 정보를 읽을 수 없습니다.') from current_measurement_error
    return total_memory_mib


def fl2va_job_exists(record):
    job_id = record.get('job_id')
    return (isinstance(job_id, str) and job_id not in ('', '.', '..')
            and Path(job_id).name == job_id and (FL2VA_JOB_DIRECTORY / job_id).is_dir())


def prune_deleted_fl2va_observations():
    """삭제된 작업의 원시 측정과 요약을 기록기와 같은 잠금으로 정리한다."""
    if not MEMORY_HISTORY_DIRECTORY.is_dir():
        return 0
    service = MINIMAX_VIDEO_SERVICE
    with (MEMORY_HISTORY_DIRECTORY / 'update.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        summary_path = MEMORY_HISTORY_DIRECTORY / 'summary.json'
        summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}
        profiles = {}
        removed = 0
        for path in MEMORY_HISTORY_DIRECTORY.glob('[0-9]*.json'):
            record = json.loads(path.read_text())
            if record['service'] != service:
                continue
            if not fl2va_job_exists(record):
                path.unlink()
                removed += 1
                continue
            identity = resolve_observation_identity(record)
            key = service if identity is None else f'{service}:{identity}'
            profiles.setdefault(key, []).append(record)
        for key in list(summary):
            if key == service or key.startswith(service + ':'):
                del summary[key]
        for key, records in profiles.items():
            records.sort(key=lambda record: record['observed_at_ns'], reverse=True)
            summary[key] = summarize_memory_observations(service, records[:20])
        write_record_atomically(summary_path, summary)
        return removed


def load_recent_observations(service, command_identity_name=None):
    records = []
    for record_path in MEMORY_HISTORY_DIRECTORY.glob('[0-9]*.json'):
        try:
            record = json.loads(record_path.read_text())
        except FileNotFoundError:
            continue
        if record['service']==service and resolve_observation_identity(record)==command_identity_name:
            if service == MINIMAX_VIDEO_SERVICE and not fl2va_job_exists(record):
                continue
            records.append((record_path, record))
    return sorted(records, key=lambda item:item[1]['observed_at_ns'], reverse=True)


def summarize_memory_observations(service, records):
    usable = [r for r in records if r['status']==WORKER_COMPLETED_STATE and r['samples']>0 and r['peak_memory_mib']>0 and not r.get('measurement_error')]
    return {'service':service, 'updated_at_ns':time.time_ns(), 'retained_runs':len(records),
            'usable_runs':len(usable), 'peak_memory_mib':max((r['peak_memory_mib'] for r in usable), default=0),
            'average_peak_memory_mib':round(sum(r['peak_memory_mib'] for r in usable)/len(usable),1) if usable else None,
            'runs':records}


def save_memory_observation(service, job_path, peak_memory_mib, samples, status, error=None, command_identity_name=None):
    MEMORY_HISTORY_DIRECTORY.mkdir(parents=True, exist_ok=True)
    observation_record = {'command_identity':command_identity_name, 'service':service, 'job_id':Path(job_path).name, 'observed_at_ns':time.time_ns(),
                          'peak_memory_mib':peak_memory_mib, 'samples':samples, 'status':status, 'measurement_error':error}
    with (MEMORY_HISTORY_DIRECTORY/'update.lock').open('a') as lock_handle:
        fcntl.flock(lock_handle, fcntl.LOCK_EX)
        record_path = MEMORY_HISTORY_DIRECTORY/f'{observation_record["observed_at_ns"]}-{os.getpid()}.json'
        write_record_atomically(record_path, observation_record)
        recent_records = load_recent_observations(service, command_identity_name)
        for expired_path, _ in recent_records[20:]:
            expired_path.unlink(missing_ok=True)
        summary_path = MEMORY_HISTORY_DIRECTORY/'summary.json'
        summary = json.loads(summary_path.read_text()) if summary_path.exists() else {}
        summary[service if command_identity_name is None else f'{service}:{command_identity_name}'] = summarize_memory_observations(service, [record for _,record in recent_records[:20]])
        write_record_atomically(summary_path, summary)
    return observation_record


def estimate_required_memory(service, configured_floor_mib, command_identity_name=None):
    if isinstance(command_identity_name, str) and command_identity_name.startswith('kimodo/worker.py:rocm-unquantized-resident-v1'):
        configured_floor_mib = max(configured_floor_mib, 32768)
    if service == HERMES_SERVICE_NAME and command_identity_name and command_identity_name.startswith(HERMES_COMMAND_PREFIX):
        from workflow.common.hermes_model_routing import MODEL_FLOORS_MIB
        configured_floor_mib = MODEL_FLOORS_MIB[command_identity_name.split(':')[1]]
    observations = [record for _,record in load_recent_observations(service, command_identity_name)[:20]]
    summary = summarize_memory_observations(service, observations)
    measured_peak_mib = summary['peak_memory_mib']
    # 안전 여유는 대기열이 GPU 전체에서 한 번만 차감한다.
    # 완료된 실측값이 없을 때만 초기 기준을 사용한다.
    required_memory_mib = measured_peak_mib if measured_peak_mib else configured_floor_mib
    # 작가와 번역은 여러 모델을 순차 사용하므로 기존의 작은 모델 실측으로 예약을 줄이지 않는다.
    if service in {WRITER_AGENT_SERVICE,PROMPT_TRANSLATION_SERVICE,HERMES_SERVICE_NAME,'trellis-experiment','pixal-experiment',MINIMAX_IMAGE_SERVICE,UNIRIG_EXPERIMENT_SERVICE}:
        required_memory_mib = max(configured_floor_mib, measured_peak_mib)
    return {'required_memory_mib':required_memory_mib, 'samples':summary['usable_runs'],
            'retained_runs':summary['retained_runs'], 'observed_peak_mib':measured_peak_mib, 'configured_floor_mib':configured_floor_mib,
            'command_identity':command_identity_name,
            'method':'recent-20-max-successful-peak' if measured_peak_mib else 'configured-initial-estimate'}


def identify_hermes_memory_profile(model_profile_value, memory_domain_value):
    """상주 모델 접수와 실제 실행이 동일한 메모리 관측값을 사용한다."""
    from workflow.common.hermes_model_routing import saved_model_profile
    verified_model_profile = saved_model_profile({'model_profile':model_profile_value})
    return f"hermes:{verified_model_profile}:{memory_domain_value or 'default'}"


def identify_execution_command(command_argument_values, generation_job_directory=None, current_memory_domain=None):
    """이미지는 실행기·해상도·스텝·참조 개수까지 메모리 프로필로 구분한다."""
    if generation_job_directory is not None and len(command_argument_values) > 1 and Path(command_argument_values[1]).parts[-2:] in (('hermes_agent', 'worker.py'), ('hermes_agent', 'resident_worker.py')):
        from workflow.common.hermes_model_routing import saved_model_profile
        request = json.loads((Path(generation_job_directory) / 'request.json').read_text())
        if 'model_profile' in request:
            return identify_hermes_memory_profile(saved_model_profile(request), current_memory_domain)
    current_resident_workers = {('music','worker.py'), ('kimodo','worker.py')}
    for current_argument_value in command_argument_values[1:]:
        current_worker_parts = Path(current_argument_value).parts[-2:]
        if current_worker_parts in current_resident_workers:
            current_profile_name = '/'.join(current_worker_parts) + ':rocm-unquantized-resident-v1'
            return current_profile_name + (f':domain={current_memory_domain}' if current_memory_domain else '')
    if len(command_argument_values)>2 and command_argument_values[1]=='-m':
        return command_argument_values[2]
    if len(command_argument_values)>1 and command_argument_values[1].endswith('.py'):
        return Path(command_argument_values[1]).name
    return Path(command_argument_values[0]).name


def resolve_observation_identity(observation_record_value):
    return observation_record_value.get('command_identity')
