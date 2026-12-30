"""MiniMax H3 영상 편집을 공용 관리·GPU 대기열 계약에 연결한다."""
from workflow.generators.minimax_h3_ref2va.attention_backend import CK_INT8, backend_name, kitchen_installed
from workflow.generators.minimax_h3_ref2va import masked
from workflow.common.video_masks import MASK_FIELD, read_snapshot
from workflow.generators.minimax_h3_ref2va.vanish import VANISH_FIELD, validate_vanish_file
from workflow.common.reference_video_generation import ReferenceVideoGenerationManager
from workflow.common.selective_generation_cleanup import SelectiveGenerationCleanup
from workflow.common.video_attachment_verification import verify_saved_video_attachments
from workflow.generators.minimax_h3_ref2va.assets import inspect_runtime
from workflow.generators.minimax_h3_ref2va.contracts import JOB_STORAGE, PYTHON, save_video_input, validate_request


def validate_runtime():
    status = inspect_runtime()
    if not status['ready']:
        raise ValueError(status['message'])


class MiniMaxH3Ref2VAManager(SelectiveGenerationCleanup, ReferenceVideoGenerationManager):
    def __init__(self):
        super().__init__('/minimax-h3-ref2va', JOB_STORAGE,
                         'workflow/generators/minimax_h3_ref2va/worker.py',
                         validate_request, validate_runtime, inspect_runtime)

    def select_generation_python(self, saved_request_record=None):
        return PYTHON

    def select_generation_service(self, saved_request_record=None):
        return 'minimax-h3-ref2va'

    def validate_generation_runtime(self, saved_request_record=None):
        validate_runtime()
        if backend_name(saved_request_record or {}) == CK_INT8 and not kitchen_installed():
            raise ValueError("Ref2VA용 Comfy Kitchen HIP 패키지를 먼저 준비하세요.")
        if saved_request_record is not None and saved_request_record.get('turbo',True) and not inspect_runtime().get('turbo_ready',False):
            raise ValueError('Ref2VA Turbo LoRA 파일을 준비한 뒤 다시 시도하세요.')
        if saved_request_record:
            if MASK_FIELD in saved_request_record:
                masked.check_asset(saved_request_record[MASK_FIELD]['method'])
            elif 'mask_method' in saved_request_record:
                masked.check_asset(saved_request_record['mask_method'])
        if saved_request_record and VANISH_FIELD in saved_request_record:
            validate_vanish_file()
        if saved_request_record and saved_request_record.get('motion_repair_weight', 0):
            from generators.minimax_h3.contracts import ROOT
            path=ROOT/'.model/minimax-h3-motion-loras/Motion_Repair_V2.safetensors'
            if path.is_symlink() or not path.is_file() or path.stat().st_size != 155110272:
                raise ValueError('Motion Repair V2 파일을 준비한 뒤 다시 시도하세요.')

    def save_generation_attachments(self, current_job_root, current_request_record):
        return save_video_input(current_job_root, current_request_record)

    def validate_generation_resume(self, selected_job_directory, recover_interrupted_value=True):
        saved = super().validate_generation_resume(selected_job_directory, recover_interrupted_value)
        verify_saved_video_attachments(selected_job_directory, saved, ('edit_video',))
        read_snapshot(selected_job_directory, saved)
        return saved
