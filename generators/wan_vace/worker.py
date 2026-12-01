"""VACE-Fun 공식 BF16 전문가를 AMD GPU에서 실행한다."""
from pathlib import Path
import sys
import os
VACE_WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
if __name__ == '__main__':
    os.environ['PYTORCH_ALLOC_CONF'] = 'expandable_segments:False'
    os.environ.pop('PYTORCH_CUDA_ALLOC_CONF', None)
    # Keep compiler temporary files off the shared, quota-limited /tmp tmpfs.
    current_temp_directory = VACE_WORKSPACE_ROOT / '.tmp' / 'wan22-vace-runtime-tmp'
    current_temp_directory.mkdir(parents=True, exist_ok=True)
    os.environ['TMPDIR'] = str(current_temp_directory)
sys.path.insert(0, str(VACE_WORKSPACE_ROOT))
from generators.wan_vace.contracts import VACE_JOB_STORAGE, verify_vace_weights
from generators.common.reference_video_worker import run_reference_video_worker


def execute_vace_inference(current_job_root, current_attempt_root, current_request_record, current_metrics_recorder):
    """공식 비양자화 파이프라인으로 실행한다."""
    if current_request_record.get('model_profile') not in ('official-bf16-resident-v1', 'q8-gguf-resident-v1'):
        raise ValueError('폐기된 Q4 작업은 재실행할 수 없습니다. 새 작업을 생성하세요.')
    from generators.wan_vace.official_runtime import execute_official_inference
    from generators.wan_vace.memory_diagnostics import record_cuda_memory_failure
    with record_cuda_memory_failure(current_attempt_root):
        return execute_official_inference(current_job_root, current_attempt_root, current_request_record, current_metrics_recorder)


if __name__ == '__main__':
    run_reference_video_worker(VACE_JOB_STORAGE, Path(__file__), lambda request: verify_vace_weights(request.get('model_profile', 'official-bf16-resident-v1')), execute_vace_inference, assets_validator_takes_request=True)
