"""공용 대기열 영상 작업자의 기록·종료·출력 저장."""
from generators.minimax_h3.video_contract import DIFFUSERS_STEPS
from workflow.common.gpu_job_contract import (
    WORKER_CANCELLED_STATE,
    WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE,
    WORKER_REQUEST_FILENAME,
    WORKER_RUNNING_STATE,
    WORKER_STATUS_FILENAME,
)
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
import signal
import traceback
import uuid
import zipfile
from workflow.common.generation_records import write_record_atomically
from workflow.common.generation_telemetry import GenerationTelemetryRecorder
from workflow.domains.image.three_reference_generation import verify_reference_snapshots


def handle_video_signal(current_signal_number, current_stack_frame):
    raise InterruptedError(f'종료 신호 {current_signal_number}')


def save_video_outputs(current_attempt_root, current_frame_arrays, current_frame_rate):
    from PIL import Image
    import imageio.v2 as imageio
    output_frame_hashes = []
    with zipfile.ZipFile(current_attempt_root / 'frames.zip', 'w', compression=zipfile.ZIP_DEFLATED) as current_frame_archive:
        for current_frame_index, current_frame_array in enumerate(current_frame_arrays):
            current_frame_path = current_attempt_root / f'output-{current_frame_index:03d}.png'
            Image.fromarray(current_frame_array).save(current_frame_path)
            output_frame_hashes.append(hashlib.sha256(current_frame_path.read_bytes()).hexdigest())
            current_frame_archive.write(current_frame_path, current_frame_path.name)
    imageio.mimwrite(str(current_attempt_root / 'preview.mp4'), current_frame_arrays, fps=current_frame_rate, codec='libx264', quality=8, macro_block_size=1)
    return output_frame_hashes


def run_reference_video_worker(current_storage_root, current_worker_path, current_assets_validator, current_inference_callback, recorder_class=GenerationTelemetryRecorder, *, assets_validator_takes_request=False, use_attempt_temp=False, retryable_errors=()):
    current_argument_parser = argparse.ArgumentParser(description=__doc__)
    current_argument_parser.add_argument('--job-dir', type=Path, required=True)
    current_job_root = current_argument_parser.parse_args().job_dir.resolve()
    if current_job_root.parent != current_storage_root.resolve():
        raise ValueError('작업 경로가 관리 루트 밖입니다.')
    current_request_record = json.loads((current_job_root / WORKER_REQUEST_FILENAME).read_text())
    verify_reference_snapshots(current_job_root, current_request_record)
    current_attempt_root = current_job_root / 'attempts' / uuid.uuid4().hex
    current_attempt_root.mkdir(parents=True)
    if use_attempt_temp:
        temp_root = current_attempt_root / 'runtime-tmp'
        temp_root.mkdir(mode=0o700)
        for variable in ('TMPDIR', 'TMP', 'TEMP'):
            os.environ[variable] = str(temp_root)
        tempfile.tempdir = str(temp_root)
        print('임시 작업 경로:', temp_root, flush=True)
    write_record_atomically(current_job_root / 'current-attempt.json', {'id': current_attempt_root.name})
    write_record_atomically(current_attempt_root / WORKER_REQUEST_FILENAME, current_request_record)
    (current_attempt_root / 'executor-source.py').write_bytes(current_worker_path.read_bytes())
    current_metrics_recorder = recorder_class(current_attempt_root, (current_request_record['steps']-(1 if current_request_record.get('step_convention')==DIFFUSERS_STEPS else 0))*len(current_request_record.get('segment_frames',[current_request_record['frames']])), [])
    current_metrics_recorder.start_generation_telemetry()
    retry_pending = False
    current_final_status = WORKER_FAILED_STATE
    signal.signal(signal.SIGTERM, handle_video_signal)
    signal.signal(signal.SIGINT, handle_video_signal)
    try:
        current_assets_validator(current_request_record) if assets_validator_takes_request else current_assets_validator()
        import torch
        if not getattr(torch.version, 'hip', None) or not torch.cuda.is_available():
            raise RuntimeError('GPU 사용 불가: ROCm PyTorch와 AMD GPU 장치 접근을 확인하세요.')
        with torch.inference_mode():
            current_result_record = current_inference_callback(current_job_root, current_attempt_root, current_request_record, current_metrics_recorder)
        write_record_atomically(current_attempt_root / 'result.json', current_result_record)
        write_record_atomically(current_job_root / 'result.json', current_result_record)
        current_final_status = WORKER_COMPLETED_STATE
    except BaseException as current_execution_error:
        current_final_status = WORKER_CANCELLED_STATE if isinstance(current_execution_error, (InterruptedError, KeyboardInterrupt)) else WORKER_FAILED_STATE
        write_record_atomically(current_attempt_root / 'error.json', {'error': str(current_execution_error), 'traceback': traceback.format_exc()})
        retry_pending = isinstance(current_execution_error, retryable_errors)
        traceback.print_exc()
        raise
    finally:
        current_metrics_recorder.finish_generation_telemetry(current_final_status)
        status = {'status': current_final_status, 'attempt': current_attempt_root.name}
        if retry_pending:
            status.update(status=WORKER_RUNNING_STATE, retry_pending=True)
        write_record_atomically(current_job_root / WORKER_STATUS_FILENAME, status)
