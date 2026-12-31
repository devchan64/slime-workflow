"""별도 GPU 작업자의 5초 heartbeat·단계 ETA·장치별 관측 기록."""
from workflow.common.gpu_job_contract import (
    WORKER_INFERENCE_STAGE,
    WORKER_METRICS_FILENAME,
    WORKER_PREPARE_STAGE,
    WORKER_RUNNING_STATE,
)
from datetime import datetime
from zoneinfo import ZoneInfo
import os
import json
from pathlib import Path
import subprocess
import threading
import time
from workflow.common.generation_estimates import calculate_generation_estimate
from workflow.common.generation_records import write_record_atomically

GENERATION_SAMPLE_INTERVAL = 5


class GenerationTelemetryRecorder:
    estimate_basis = '같은 설정의 성공 실행 총시간; 표본 없으면 계산 중'
    estimate_scope = 'GPU 대기 제외; 모델 준비·인코딩·추론·디코딩·저장 전체'

    def __init__(self, current_attempt_root, current_step_total, historical_duration_values):
        self.current_attempt_root = current_attempt_root
        self.current_step_total = current_step_total
        self.historical_duration_values = historical_duration_values
        self.current_stop_event = threading.Event()
        self.current_state_lock = threading.RLock()
        self.current_start_clock = time.monotonic()
        self.current_step_clock = None
        self.current_step_samples = []
        self.current_run_state = {'status':WORKER_RUNNING_STATE,'stage':WORKER_PREPARE_STAGE,'step':0,'step_total':current_step_total,'started_at':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'gpu_observations':{},'measurement_gaps':[]}
        self.current_worker_thread = threading.Thread(target=self.run_telemetry_heartbeat,daemon=True)

    def start_generation_telemetry(self):
        self.current_worker_thread.start()

    def update_generation_stage(self, current_stage_name):
        with self.current_state_lock:
            self.current_run_state['stage'] = current_stage_name
            if current_stage_name==WORKER_INFERENCE_STAGE:
                self.current_step_clock = time.monotonic()
        self.capture_generation_memory()
        self.save_generation_metrics()

    def record_generation_step(self, current_step_number):
        with self.current_state_lock:
            current_clock_value = time.monotonic()
            self.current_step_samples.append(current_clock_value-self.current_step_clock)
            self.current_step_clock = current_clock_value
            self.current_run_state['step'] = current_step_number
        self.save_generation_metrics()

    def sample_generation_memory(self):
        current_process_ids = {os.getpid()}
        if getattr(self, 'resident_worker_pid', None):
            current_process_ids.add(self.resident_worker_pid)
        current_parent_records = {}
        for current_stat_path in Path('/proc').glob('[0-9]*/stat'):
            try:
                current_parent_records[int(current_stat_path.parent.name)] = int(current_stat_path.read_text().rsplit(')',1)[1].split()[1])
            except (OSError,ValueError,IndexError):
                continue
        while True:
            current_child_ids = {current_pid_value for current_pid_value,current_parent_value in current_parent_records.items() if current_parent_value in current_process_ids}
            if current_child_ids <= current_process_ids:
                break
            current_process_ids.update(current_child_ids)
        current_device_text = subprocess.check_output(['amd-smi', 'metric', '-m', '--json'], text=True, timeout=10)
        if not current_device_text.strip():
            raise ValueError('GPU 장치 표본이 비어 있습니다. 사용량을 0으로 간주하지 않습니다.')
        current_device_values = json.loads(current_device_text)['gpu_data']
        if not current_device_values:
            raise ValueError('GPU 장치 표본이 비어 있습니다. 사용량을 0으로 간주하지 않습니다.')
        current_process_text = subprocess.check_output(['amd-smi', 'process', '--json'], text=True, timeout=10)
        current_usage_records = {}
        current_process_keys = set()
        for current_device_record in json.loads(current_process_text):
            current_device_identifier = current_device_record['gpu']
            if current_device_identifier == '':
                raise ValueError('GPU 장치 식별자가 없습니다.')
            current_uuid_value = 'GPU-' + str(current_device_identifier)
            for current_process_record in current_device_record.get('process_list', []):
                current_process_values = current_process_record['process_info']
                if current_process_values == 'No running processes detected':
                    continue
                if not isinstance(current_process_values['pid'], int):
                    raise ValueError('AMD GPU 프로세스 ID 오류')
                if current_process_values['pid'] not in current_process_ids:
                    continue
                current_process_key = (current_uuid_value, current_process_values['pid'])
                if current_process_key in current_process_keys:
                    raise ValueError('GPU 작업 프로세스 표본의 장치·PID가 중복되었습니다.')
                current_process_keys.add(current_process_key)
                current_memory_records = current_process_values['memory_usage']
                current_gpu_memory = [current_memory_records['vram_mem'], current_memory_records['gtt_mem']]
                if any(current_memory_record['unit'] != 'B' or current_memory_record['value'] < 0 for current_memory_record in current_gpu_memory):
                    raise ValueError('AMD GPU 프로세스 메모리 값 오류')
                current_process_usage = (sum(current_memory_record['value'] for current_memory_record in current_gpu_memory) + 1048575) // 1048576
                current_usage_records[current_uuid_value] = current_usage_records.get(current_uuid_value,0)+current_process_usage
        current_device_samples = {}
        for current_device_record in current_device_values:
            current_device_identifier = current_device_record['gpu']
            if current_device_identifier == '':
                raise ValueError('GPU 장치 식별자가 없습니다.')
            current_uuid_value = 'GPU-' + str(current_device_identifier)
            if not current_uuid_value or current_uuid_value in current_device_samples:
                raise ValueError('GPU 장치 표본의 식별자가 없거나 중복되었습니다.')
            current_memory_values = current_device_record['mem_usage']
            current_usage_value = int(current_memory_values['used_vram']['value']) + int(current_memory_values['used_gtt']['value'])
            if current_usage_value < 0:
                raise ValueError('GPU 장치 사용량은 음수일 수 없습니다.')
            current_device_samples[current_uuid_value] = current_usage_value
        if set(current_usage_records)-set(current_device_samples):
            raise ValueError('GPU 작업 프로세스의 장치가 현재 장치 표본에 없습니다.')
        with self.current_state_lock:
            current_sample_timestamp = datetime.now(ZoneInfo('Asia/Seoul')).isoformat()
            for current_uuid_value,current_device_record in self.current_run_state['gpu_observations'].items():
                if current_uuid_value not in current_device_samples:
                    current_missing_reason = '현재 GPU 장치 표본에서 식별자가 누락되었습니다: '+current_uuid_value
                    current_device_record.update(process_current_mib=None,device_current_mib=None,
                        measurement_reason=current_missing_reason,updated_at=current_sample_timestamp)
                    self.current_run_state['measurement_gaps'].append({'at':current_sample_timestamp,'error':current_missing_reason})
            for current_uuid_value,current_usage_value in current_device_samples.items():
                current_device_record = self.current_run_state['gpu_observations'].setdefault(current_uuid_value,{'process_peak_mib':None,'device_peak_mib':None,'sample_count':0,'method':'amd-smi','unit':'MiB','interval_seconds':5,'scope':'작업자 및 자식 프로세스; 장치 전체 VRAM과 GTT 사용량에는 다른 작업 포함; 샘플 사이 순간 피크 누락 가능'})
                current_process_usage = current_usage_records.get(current_uuid_value)
                current_device_record.update(process_current_mib=current_process_usage,device_current_mib=current_usage_value,updated_at=current_sample_timestamp)
                current_device_record['device_peak_mib'] = max(current_device_record['device_peak_mib'] or 0,current_usage_value)
                if current_process_usage is not None:
                    current_device_record['process_peak_mib'] = max(current_device_record['process_peak_mib'] or 0,current_process_usage)
                current_device_record['measurement_reason'] = None if current_process_usage is not None else 'GPU 프로세스 표본 없음; 0으로 간주하지 않음'
                current_device_record['sample_count'] += 1

    def save_generation_metrics(self):
        with self.current_state_lock:
            current_elapsed_seconds = time.monotonic()-self.current_start_clock
            self.current_run_state['elapsed_seconds'] = current_elapsed_seconds
            self.current_run_state['estimate'] = calculate_generation_estimate(self.current_run_state,self.historical_duration_values,self.estimate_basis,self.estimate_scope)
            current_estimated_totals = []
            if self.current_run_state['stage'] == WORKER_INFERENCE_STAGE:
                remaining_steps = self.current_step_total - self.current_run_state['step']
                if remaining_steps > 0:
                    recent_durations = self.current_step_samples[1:][-5:]
                    current_estimated_totals = [
                        current_elapsed_seconds + remaining_steps * duration
                        for duration in recent_durations
                    ]
            self.current_run_state['inference_estimate'] = calculate_generation_estimate(self.current_run_state,current_estimated_totals,'최근 최대 5개 추론 스텝; 첫 스텝 제외','시작부터 추론 종료까지만; 디코딩·저장 제외')
            self.current_run_state['updated_at'] = datetime.now(ZoneInfo('Asia/Seoul')).isoformat()
            write_record_atomically(self.current_attempt_root/WORKER_METRICS_FILENAME,self.current_run_state)
            print(f"{self.current_run_state['updated_at']}/generation/{self.current_run_state['stage']} step={self.current_run_state['step']}/{self.current_step_total} elapsed={current_elapsed_seconds:.1f}s",flush=True)

    def capture_generation_memory(self):
        try:
            self.sample_generation_memory()
        except (OSError,ValueError,KeyError,TypeError,subprocess.SubprocessError) as current_measurement_error:
            with self.current_state_lock:
                current_failure_timestamp = datetime.now(ZoneInfo('Asia/Seoul')).isoformat()
                self.current_run_state['measurement_gaps'].append({'at':current_failure_timestamp,'error':str(current_measurement_error)})
                for current_device_record in self.current_run_state['gpu_observations'].values():
                    current_device_record.update(
                        process_current_mib=None, device_current_mib=None,
                        measurement_reason='현재 GPU 측정 실패: '+str(current_measurement_error),
                        updated_at=current_failure_timestamp,
                    )

    def run_telemetry_heartbeat(self):
        while not self.current_stop_event.is_set():
            current_heartbeat_clock = time.monotonic()
            self.capture_generation_memory()
            self.save_generation_metrics()
            self.current_stop_event.wait(max(0,GENERATION_SAMPLE_INTERVAL-(time.monotonic()-current_heartbeat_clock)))

    def finish_generation_telemetry(self, current_status_name):
        self.current_stop_event.set()
        # 시작 단계에서 실패해도 확보한 관측 기록을 종료 상태로 저장한다.
        if self.current_worker_thread.ident is not None:
            self.current_worker_thread.join(timeout=6)
        self.capture_generation_memory()
        self.current_run_state.update(status=current_status_name,stage=current_status_name)
        self.save_generation_metrics()
