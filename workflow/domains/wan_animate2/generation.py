"""Animate-2를 기존 공용 GPU 대기열과 기록 저장소에 연결한다."""
import base64
import hashlib
from pathlib import Path
from workflow.common.model_prepare_process import inspect_registered_preparation, start_registered_preparation
from urllib.parse import urlsplit
from generators.wan_animate2.contracts import ANIMATE_JOB_STORAGE, inspect_animate_assets, validate_animate_assets, validate_animate_request
from workflow.common.management_transport import send_management_json_response
from workflow.common.reference_video_generation import ReferenceVideoGenerationManager
from workflow.common.video_attachment_verification import verify_saved_video_attachments


class AnimateTwoGenerationManager(ReferenceVideoGenerationManager):
    def __init__(self):
        super().__init__('/wan22-animate2',ANIMATE_JOB_STORAGE,'generators/wan_animate2/worker.py',validate_animate_request,validate_animate_assets,self.inspect_model_download)

    def validate_generation_runtime(self, saved_request_record=None):
        super().validate_generation_runtime(saved_request_record)
        if (saved_request_record or {}).get('lora_mode', 'none') == 'lightx2v':
            from generators.wan_animate2.lightx2v_assets import validate_lightx2v
            validate_lightx2v()

    def validate_generation_resume(self, selected_job_directory, recover_interrupted_value=True):
        saved_request_record = super().validate_generation_resume(selected_job_directory, recover_interrupted_value=recover_interrupted_value)
        self.validate_generation_runtime(saved_request_record)
        if len(saved_request_record['references']) != 1:
            raise ValueError('Animate-2 재개에는 참조 이미지 1장이 필요합니다.')
        verify_saved_video_attachments(selected_job_directory, saved_request_record, ('driving_video',))

    def inspect_model_download(self):
        from workflow.common.model_licenses import add_license_status
        with self.current_request_lock:
            current_download_status = inspect_registered_preparation(Path(__file__).resolve().parents[3], 'wan-animate2')
            if current_download_status == 'running':
                return {'ready': False, 'message': '모델 다운로드 및 파일 해시 기록 중입니다.', 'preparation_status': current_download_status}
            current_asset_status = inspect_animate_assets()
            if current_download_status == 'failed' and not current_asset_status['ready']:
                current_asset_status['message'] = '모델 다운로드 실패. .local/model-preparation/wan-animate2/worker.log에서 디스크 공간, 모델 접근 권한, Diffusers 리비전을 확인하세요.'
            return add_license_status({**current_asset_status, 'preparation_status': current_download_status}, 'wan-animate2')

    def start_model_download(self):
        from workflow.common.model_licenses import license_preparation_needed
        with self.current_request_lock:
            current_workflow_root = Path(__file__).resolve().parents[3]
            if inspect_registered_preparation(current_workflow_root, 'wan-animate2') == 'running':
                return {'preparation_status': 'running'}
            if inspect_animate_assets()['ready']:
                if license_preparation_needed('wan-animate2'):
                    return start_registered_preparation(current_workflow_root, 'wan-animate2', licenses_only=True)
                return {'preparation_status': 'completed'}
            license_preparation_needed('wan-animate2')
            try:
                return start_registered_preparation(current_workflow_root, 'wan-animate2')
            except OSError as current_start_error:
                raise ValueError('모델 다운로드를 시작할 수 없습니다.') from current_start_error

    def handle_image_request(self, current_http_handler):
        current_command_payload = getattr(current_http_handler, 'management_command_payload', None)
        if (current_http_handler.command == 'POST'
                and urlsplit(current_http_handler.path).path == '/wan22-animate2/jobs'
                and isinstance(current_command_payload, dict)
                and current_command_payload.get('action') == 'prepare'):
            if set(current_command_payload) != {'action'}:
                raise ValueError('Animate-2 모델 준비는 추가 입력을 받지 않습니다.')
            send_management_json_response(current_http_handler, 200, self.start_model_download())
            return True
        return super().handle_image_request(current_http_handler)

    def save_generation_attachments(self,current_job_root,current_request_record):
        current_saved_request=dict(current_request_record)
        current_video_bytes=base64.b64decode(current_saved_request.pop('driving_video'),validate=True)
        (current_job_root/'driving.mp4').write_bytes(current_video_bytes)
        current_saved_request.update(driving_video_file='driving.mp4',driving_video_sha256=hashlib.sha256(current_video_bytes).hexdigest())
        return current_saved_request
