"""AMD GPU 프로세스와 부모 실행 명령을 읽는 공용 상태 조회."""
from workflow.common.gpu_activity_contract import (
    GPU_STATUS_BUSY,
    GPU_STATUS_IDLE,
    GPU_STATUS_UNAVAILABLE,
)
import json
import re
import subprocess
import threading
import time
from pathlib import Path
from workflow.common.gpu_job_contract import (
    GPU_BYTE_UNIT,
    HERMES_SERVICE_NAME,
    KIMODO_GENERATOR_SERVICE,
    GPU_EMPTY_PROCESS_MESSAGE,
    GPU_MEMORY_GTT,
    GPU_MEMORY_VRAM,
)

GPU_COMMANDS = (
    ('workflow/domains/hermes_agent/', HERMES_SERVICE_NAME, '헤르메스 작업'),
    ('generators/kimodo/', KIMODO_GENERATOR_SERVICE, 'Kimodo 모션·SOMA 렌더'),
)

_status_lock = threading.Lock()
_status_cache = (0, {})


def identify_gpu_command(process_identifier):
    process_chain = []
    current_ancestor_identifiers = []
    for _ in range(12):
        try:
            root = Path('/proc') / str(process_identifier)
            process_chain.append((root/'cmdline').read_bytes().replace(b'\0', b' ').decode(errors='replace'))
            status = (root/'status').read_text()
            process_identifier = int(re.search(r'^PPid:\s+(\d+)', status, re.M)[1])
            if process_identifier <= 1:
                break
            current_ancestor_identifiers.append(process_identifier)
        except (OSError, ValueError, TypeError):
            break
    combined = ' '.join(process_chain)
    generation_id = re.search(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}', combined)
    label = '식별되지 않은 GPU 프로세스'
    service = None
    for marker, service_id, name in GPU_COMMANDS:
        if marker in combined:
            label = name
            service = service_id
            break
    current_process_role = 'DWPose 출력' if process_chain and 'dwpose_export.py' in process_chain[0] else '생성 작업자' if process_chain and 'worker.py' in process_chain[0] else None
    return {'service':service,'command':label,'id':generation_id[0] if generation_id else None,'ancestor_pids':current_ancestor_identifiers,'process_role':current_process_role}


def read_gpu_status():
    global _status_cache
    if not _status_lock.acquire(blocking=False):
        return _status_cache[1] or {'status':GPU_STATUS_UNAVAILABLE,'processes':[]}
    try:
        if time.monotonic()-_status_cache[0] < 2:
            return _status_cache[1]
        try:
            result = subprocess.run(['amd-smi','process','--json'],capture_output=True,text=True,timeout=10,check=True)
            processes = []
            for current_gpu_record in json.loads(result.stdout):
                for current_process_record in current_gpu_record.get('process_list', []):
                    current_process_values = current_process_record['process_info']
                    if current_process_values == GPU_EMPTY_PROCESS_MESSAGE:
                        continue
                    pid = current_process_values['pid']
                    current_memory_records = current_process_values['memory_usage']
                    current_gpu_memory = [current_memory_records['vram_mem'], current_memory_records['gtt_mem']]
                    current_memory_value = (sum(current_memory_record['value'] for current_memory_record in current_gpu_memory) + 1048575) // 1048576 if all(current_memory_record['unit'] == GPU_BYTE_UNIT for current_memory_record in current_gpu_memory) else None
                    current_process_memory = {f'{current_domain_name}_memory_mib': (current_memory_records[f'{current_domain_name}_mem']['value'] + 1048575) // 1048576 if current_memory_records[f'{current_domain_name}_mem']['unit'] == GPU_BYTE_UNIT else None for current_domain_name in (GPU_MEMORY_GTT, GPU_MEMORY_VRAM)}
                    occupancy = current_process_values.get('cu_occupancy')
                    processes.append({'pid':pid,'cu_occupancy_percent':occupancy if type(occupancy) in (int,float) and 0 <= occupancy <= 100 else None,'memory_mib':current_memory_value,**current_process_memory,**identify_gpu_command(pid)})
            current_gpu_process_ids = {current_process_record['pid'] for current_process_record in processes}
            for current_process_record in processes:
                current_process_record['gpu_parent_pid'] = next((current_parent_pid for current_parent_pid in current_process_record.get('ancestor_pids', []) if current_parent_pid in current_gpu_process_ids), None)
            memory_result = subprocess.run(['amd-smi','metric','-m','-u','--json'],capture_output=True,text=True,timeout=10,check=True)
            current_memory_totals = {f'{current_domain_name}_{current_measure_name}_mib':0 for current_domain_name in (GPU_MEMORY_GTT, GPU_MEMORY_VRAM) for current_measure_name in ('total','used','free')}
            current_gpu_records=json.loads(memory_result.stdout)['gpu_data']
            if not isinstance(current_gpu_records,list) or not current_gpu_records:raise ValueError('GPU 장치 정보가 없습니다.')
            current_queue_memory=current_gpu_records[0]['mem_usage']
            current_queue_device={f'{current_domain_name}_{current_measure_name}_mib':int(current_queue_memory[f'{current_measure_name}_{current_domain_name}']['value']) for current_domain_name in (GPU_MEMORY_GTT, GPU_MEMORY_VRAM) for current_measure_name in ('total','free')}
            for current_gpu_record in current_gpu_records:
                current_memory_values = current_gpu_record['mem_usage']
                for current_domain_name in (GPU_MEMORY_GTT, GPU_MEMORY_VRAM):
                    for current_measure_name in ('total','used','free'):
                        current_memory_totals[f'{current_domain_name}_{current_measure_name}_mib'] += int(current_memory_values[f'{current_measure_name}_{current_domain_name}']['value'])
            if current_memory_totals['gtt_total_mib'] <= 0:
                raise ValueError('GPU 메모리 정보를 읽을 수 없습니다.')
            activity = (current_gpu_records[0].get('usage') or {}).get('gfx_activity')
            percent = activity.get('value') if isinstance(activity, dict) and activity.get('unit') == '%' else None
            record = {'gpu_activity_percent':percent if type(percent) in (int,float) and 0 <= percent <= 100 else None,'status':GPU_STATUS_BUSY if processes else GPU_STATUS_IDLE,'processes':processes,'gpu_count':len(current_gpu_records),'queue_device_memory':current_queue_device,
                **current_memory_totals, **{f'memory_{current_measure_name}_mib':current_memory_totals[f'gtt_{current_measure_name}_mib'] for current_measure_name in ('total','used','free')}}
        except (OSError,subprocess.SubprocessError,ValueError,KeyError,TypeError):
            record = {'gpu_activity_percent':None,'status':GPU_STATUS_UNAVAILABLE,'processes':[]}
        _status_cache = (time.monotonic(),record)
        return record
    finally:
        _status_lock.release()
