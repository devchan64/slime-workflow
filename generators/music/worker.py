"""음악 모델 준비·생성을 공용 GPU 실행기 아래에서 수행한다."""
import argparse
import os
from pathlib import Path
import signal
import sys
import time
import traceback
import uuid


WORKFLOW_ROOT_DIRECTORY = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(WORKFLOW_ROOT_DIRECTORY))
from generators.music.audio_layout import (
    ATTEMPTS_DIRECTORY,
    REQUEST_FILENAME,
    RESULT_FILENAME,
)
from generators.music.stem_recovery import restore_stem_source, save_stem_source
from generators.music.minimax_progress import MiniMaxTelemetryRecorder, arrangement_key
from generators.music.service_constants import MINIMAX_MUSIC_SERVICE, SOUND_EFFECT_SERVICE
from workflow.common.gpu_job_contract import (
    WORKER_CANCELLED_STATE,
    WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE,
    WORKER_STATUS_FILENAME,
)
from workflow.common.management_commands import GENERATION_COMMAND_NAME, PREPARATION_COMMAND_NAME
from generators.music.contracts import AUDIO_SERVICE_NAMES, read_music_record, resolve_music_paths, resolve_music_profile, verify_music_request, validate_music_identifier
from generators.music.runtime import prepare_music_model, execute_music_inference, calculate_music_checksum
from workflow.common.generation_records import write_record_atomically
from workflow.common.generation_telemetry import GenerationTelemetryRecorder


def handle_music_signal(current_signal_number,current_stack_frame):
    raise InterruptedError(f'음악 작업 종료 신호 {current_signal_number}')


def collect_music_durations(current_storage_root,current_request_record,current_device_name):
    current_duration_samples = []
    current_runtime_path = WORKFLOW_ROOT_DIRECTORY/('generators/sound_effects/runtime.py' if current_request_record['service']==SOUND_EFFECT_SERVICE else 'generators/music/runtime.py')
    current_condition_fields = ('action','model_id','duration_seconds','min_duration_seconds','lyrics','separate_mr','defaults_sha256')
    minimax = current_request_record['service'] == MINIMAX_MUSIC_SERVICE
    if minimax:
        current_condition_fields = tuple(key for key in current_condition_fields if key != 'lyrics')
        arrangement = arrangement_key(current_request_record.get('lyrics', ''))
    for current_result_path in current_storage_root.glob(f"*/{ATTEMPTS_DIRECTORY}/*/{RESULT_FILENAME}"):
        current_previous_request = read_music_record(current_result_path.parent/REQUEST_FILENAME)
        if minimax and arrangement_key(current_previous_request.get('lyrics', '')) != arrangement:
            continue
        current_previous_metrics = read_music_record(current_result_path.parent/'metrics.json')
        current_previous_result = read_music_record(current_result_path)
        if current_previous_result.get('restored_from_attempt') or current_previous_result.get('included_download') or current_previous_result.get('runtime_sha256') != calculate_music_checksum(current_runtime_path):
            continue
        if current_previous_metrics['status'] == WORKER_COMPLETED_STATE and current_previous_metrics.get('gpu_name') == current_device_name and all(current_previous_request.get(current_field_name)==current_request_record.get(current_field_name) for current_field_name in current_condition_fields):
            current_duration_samples.append(current_previous_metrics['elapsed_seconds'])
    return current_duration_samples[-20:]


def execute_music_worker(current_service_name,current_job_root):
    if current_service_name not in AUDIO_SERVICE_NAMES:
        raise ValueError('등록되지 않은 오디오 생성기는 실행할 수 없습니다.')
    current_prepare_callback = prepare_music_model
    from generators.music.structured_inputs import execute_structured_inference
    current_inference_callback = execute_structured_inference
    from generators.music.runtime import require_music_cuda
    current_cuda_callback = require_music_cuda
    if current_service_name == SOUND_EFFECT_SERVICE:
        from generators.sound_effects.runtime import prepare_effects_model, execute_effects_inference, require_effects_cuda
        current_prepare_callback = prepare_effects_model
        current_inference_callback = execute_effects_inference
        current_cuda_callback = require_effects_cuda
    current_storage_root,_,_ = resolve_music_paths(current_service_name)
    if current_job_root.parent.resolve() != current_storage_root.resolve() or current_job_root.is_symlink():
        raise ValueError('음악 작업 경로 오류')
    validate_music_identifier(current_job_root.name)
    current_attempt_root = current_job_root/ATTEMPTS_DIRECTORY/uuid.uuid4().hex
    current_attempt_root.mkdir(parents=True)
    write_record_atomically(current_job_root/'current-attempt.json',{'id':current_attempt_root.name})
    recorder = MiniMaxTelemetryRecorder if current_service_name == MINIMAX_MUSIC_SERVICE else GenerationTelemetryRecorder
    current_metrics_recorder = recorder(current_attempt_root,1,[])
    current_metrics_recorder.current_run_state.update(attempt=current_attempt_root.name,generation_id=current_job_root.name,service=current_service_name)
    current_metrics_recorder.start_generation_telemetry()
    current_final_status = WORKER_FAILED_STATE
    signal.signal(signal.SIGTERM,handle_music_signal)
    signal.signal(signal.SIGINT,handle_music_signal)
    try:
        current_request_record = verify_music_request(current_service_name,read_music_record(current_job_root/REQUEST_FILENAME))
        write_record_atomically(current_attempt_root/REQUEST_FILENAME,current_request_record)
        if current_request_record.get('offline_backup') is True:
            from workflow.common.model_offline_audio_check import check_restored_audio
            current_metrics_recorder.update_generation_stage('backup-verification')
            current_last_report = [0.0, None]
            def report_backup_progress(model, phase, path, done, total):
                now = time.monotonic()
                if (model, phase) != current_last_report[1] or now - current_last_report[0] >= 5:
                    print(f'backup-verification model={model} phase={phase} path={path} bytes={done}/{total}', flush=True)
                    current_last_report[:] = [now, (model, phase)]
            current_backup_check = check_restored_audio(current_service_name, progress=report_backup_progress)
            write_record_atomically(current_attempt_root/'backup-verification.json',current_backup_check)
            if current_backup_check['matches'] is not True:
                raise ValueError('백업 스냅샷과 로컬 구성 요소의 SHA-256 검증에 실패했습니다.')
        current_torch_module = current_cuda_callback()
        current_torch_module.cuda.reset_peak_memory_stats()
        current_device_name = current_torch_module.cuda.get_device_name()
        current_metrics_recorder.current_run_state['gpu_name'] = current_device_name
        separate = current_service_name == MINIMAX_MUSIC_SERVICE and current_request_record.get('separate_mr')
        restored = restore_stem_source(current_attempt_root, current_request_record) if separate else None
        # 준비 다운로드 시간은 조건이 일정하지 않으므로 추정 표본으로 쓰지 않는다.
        current_model_ready = (resolve_music_paths(current_service_name)[1]/'prepared.json').exists()
        if not restored and current_model_ready and current_request_record['action']==GENERATION_COMMAND_NAME:
            current_metrics_recorder.historical_duration_values = collect_music_durations(current_storage_root,current_request_record,current_device_name)
        if current_service_name == SOUND_EFFECT_SERVICE and current_request_record['action'] == PREPARATION_COMMAND_NAME:
            from generators.sound_effects.prepare_record_guard import guarded_refresh
            current_model_root = resolve_music_paths(current_service_name)[1]
            if current_request_record.get('offline_backup') is True:
                from workflow.common.model_huggingface_download import local_only_huggingface_downloads
                os.environ['HF_HUB_OFFLINE'] = '1'
                os.environ['TRANSFORMERS_OFFLINE'] = '1'
                with local_only_huggingface_downloads():
                    current_prepared_record = guarded_refresh(current_model_root, lambda: current_prepare_callback(current_service_name,current_metrics_recorder,True))
            else:
                current_prepared_record = guarded_refresh(current_model_root, lambda: current_prepare_callback(current_service_name,current_metrics_recorder,True))
        else:
            current_prepared_record = current_prepare_callback(current_service_name,current_metrics_recorder,current_request_record['action']==PREPARATION_COMMAND_NAME)
        write_record_atomically(current_attempt_root/'model-manifest.json',current_prepared_record)
        if current_request_record['action']==PREPARATION_COMMAND_NAME:
            current_result_record = {'attempt':current_attempt_root.name,'prepared':True,'model_id':current_request_record['model_id']}
        else:
            if restored:
                current_result_record = restored
            elif current_request_record.get('min_duration_seconds',0):
                from generators.music.minimum_duration import apply_minimax_minimum_duration
                current_control_checksum = calculate_music_checksum(WORKFLOW_ROOT_DIRECTORY/'generators/music/minimum_duration.py')
                write_record_atomically(current_attempt_root/'duration-control.json',{'min_duration_seconds':current_request_record['min_duration_seconds'],'control_sha256':current_control_checksum})
                with apply_minimax_minimum_duration(current_request_record['min_duration_seconds']):
                    current_result_record = current_inference_callback(current_service_name,current_request_record,current_attempt_root,current_metrics_recorder)
                current_result_record['duration_control_sha256'] = current_control_checksum
                current_result_record['min_duration_seconds'] = current_request_record['min_duration_seconds']
            else:
                current_result_record = current_inference_callback(current_service_name,current_request_record,current_attempt_root,current_metrics_recorder)
            if separate:
                if not restored:
                    save_stem_source(current_attempt_root, current_result_record)
                from generators.music.minimax_stems import separate_minimax
                current_result_record.update(separate_minimax(current_attempt_root, current_metrics_recorder))
        current_result_record['included_download'] = not current_model_ready
        write_record_atomically(current_attempt_root/RESULT_FILENAME,current_result_record)
        write_record_atomically(current_job_root/RESULT_FILENAME,current_result_record)
        current_final_status = WORKER_COMPLETED_STATE
    except BaseException as current_worker_error:
        current_final_status = WORKER_CANCELLED_STATE if isinstance(current_worker_error,(InterruptedError,KeyboardInterrupt)) else WORKER_FAILED_STATE
        _,current_model_root,current_python_path = resolve_music_paths(current_service_name)
        print(f"model_id={resolve_music_profile(current_service_name)['model_id']} model_root={current_model_root} model_path={current_model_root} binary_path={current_python_path}",flush=True)
        write_record_atomically(current_attempt_root/'error.json',{'error':str(current_worker_error),'traceback':traceback.format_exc()})
        traceback.print_exc()
        raise
    finally:
        current_metrics_recorder.finish_generation_telemetry(current_final_status)
        write_record_atomically(current_job_root/WORKER_STATUS_FILENAME,{'status':current_final_status,'attempt':current_attempt_root.name})


def run_music_jobs(service, job):
    """상주 예약이 있는 MiniMax만 반복한다. 인계마다 새 작업 경로에서 입력과 실행 기록을 다시 연다."""
    from workflow.common import gpu_residency
    if service != MINIMAX_MUSIC_SERVICE or not os.environ.get(gpu_residency.RESIDENT_KEY_ENV):
        return execute_music_worker(service, job)

    from generators.music.runtime import resident_minimax_pipeline
    with resident_minimax_pipeline():
        gpu_residency.run_resident_jobs(lambda: execute_music_worker(service, Path(sys.argv[-1])), job.parent)


if __name__ == '__main__':
    current_argument_parser = argparse.ArgumentParser(description=__doc__)
    current_argument_parser.add_argument('--service',choices=AUDIO_SERVICE_NAMES,required=True)
    current_argument_parser.add_argument('--job-dir',type=Path,required=True)
    current_argument_values = current_argument_parser.parse_args()
    run_music_jobs(current_argument_values.service,current_argument_values.job_dir)
