"""MiniMax H3 I2V를 공용 관리 서비스와 GPU 대기열에 연결한다."""
from generators.minimax_h3.video_contract import ART_REFERENCE_MODE, MAX_ART_REFERENCES, NO_MOTION_LORA
from workflow.domains.image.three_reference_generation import REFERENCE_IMAGE_LIMIT
from workflow.generators.minimax_h3_ref2va.assets import inspect_runtime as inspect_reference_runtime
from generators.minimax_h3.contracts import JOB_STORAGE, PYTHON, ROOT, MOTION_LORAS, inspect_runtime, validate_request, selected_motion_lora
from workflow.common.gpu_memory_history import prune_deleted_fl2va_observations
from workflow.common.reference_video_generation import MINIMAX_REFERENCE_PROFILE, ReferenceVideoGenerationManager
from workflow.common.selective_generation_cleanup import SelectiveGenerationCleanup


def validate_runtime():
    status=inspect_runtime()
    if not status['ready']:
        raise ValueError(status['message'])


class MiniMaxH3GenerationManager(SelectiveGenerationCleanup, ReferenceVideoGenerationManager):
    # 원화별 Base64 본문과 프롬프트·설정 JSON의 여유 공간을 합산한다.
    reference_request_limit = MAX_ART_REFERENCES * (REFERENCE_IMAGE_LIMIT * 4 // 3) + 100_000

    def __init__(self):
        super().__init__('/minimax-h3-i2v',JOB_STORAGE,'generators/minimax_h3/worker.py',validate_request,validate_runtime,inspect_runtime)

    def read_generation_status_record(self, current_job_root, fallback_status_record=None, include_log_value=False):
        from workflow.common.minimax_failure_guard import recovery_summary
        status = super().read_generation_status_record(current_job_root, fallback_status_record, include_log_value)
        if include_log_value:
            status['id'] = current_job_root.name
            summary = recovery_summary(current_job_root, status)
            if summary:
                status['numericRecovery'] = summary
        return status

    def delete_generation_history(self, generation_job_identifier):
        result = super().delete_generation_history(generation_job_identifier)
        if self.job_storage_root == JOB_STORAGE:
            prune_deleted_fl2va_observations()
        return result

    def clear_image_generation_files(self, current_expected_jobs=None):
        result = super().clear_image_generation_files(current_expected_jobs)
        if self.job_storage_root == JOB_STORAGE:
            prune_deleted_fl2va_observations()
        return result

    def select_generation_python(self,saved_request_record=None):
        return PYTHON

    def select_generation_service(self,saved_request_record=None):
        return 'minimax-h3-i2v'

    def select_resume_profile(self, saved_request_record):
        if saved_request_record and saved_request_record.get('mode') == ART_REFERENCE_MODE:
            return MINIMAX_REFERENCE_PROFILE
        return super().select_resume_profile(saved_request_record)

    def validate_resume_inputs(self, selected_job_directory, saved_request_record):
        if not isinstance(saved_request_record, dict) or saved_request_record.get('mode') != ART_REFERENCE_MODE:
            return super().validate_resume_inputs(selected_job_directory, saved_request_record)
        from workflow.domains.minimax_h3.input_restore import restore_video_request
        restore_video_request(selected_job_directory, saved_request_record)
        self.validate_generation_runtime(saved_request_record)

    def validate_generation_runtime(self,saved_request_record=None):
        if saved_request_record and saved_request_record.get('mode') == ART_REFERENCE_MODE:
            status = inspect_reference_runtime()
            if not status['ready']:
                raise ValueError(status['message'])
            if saved_request_record.get('turbo', True) and not status.get('turbo_ready'):
                raise ValueError('Ref2VA Turbo LoRA 파일을 준비한 뒤 다시 시도하세요.')
            return
        validate_runtime()
        if saved_request_record is not None:
            motion,_ = selected_motion_lora(saved_request_record)
            if motion != NO_MOTION_LORA:
                filename,size,_ = MOTION_LORAS[motion]
                path=ROOT/'.model/minimax-h3-motion-loras'/filename
                if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
                    raise ValueError('선택한 동작 LoRA 파일이 없습니다. 모델 파일을 준비한 뒤 다시 시도하세요.')
