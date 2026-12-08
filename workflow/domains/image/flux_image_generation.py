"""FLUX 이력 조회 및 폐기된 작업 명령의 호환 경계."""
import json
from urllib.parse import urlsplit

from workflow.domains.image.image_generation import ImageGenerationManager, MANAGER_HISTORY_ROOT, WORKFLOW_ROOT_PATH
from workflow.domains.image.flux_profiles import ARCHIVED_FLUX_SERVICES, FLUX_IMAGE_PROFILE_RECORDS, FLUX_RETIREMENT_MESSAGE, reject_archived_flux_execution


class FluxImageGenerationManager(ImageGenerationManager):
    def __init__(self, current_profile_name):
        if current_profile_name not in ARCHIVED_FLUX_SERVICES:
            raise ValueError('등록되지 않은 FLUX 생성기입니다.')
        super().__init__(three_reference_mode=True)
        self.current_profile_name = current_profile_name
        self.route_prefix_value = '/' + current_profile_name + '-generator'
        self.job_storage_root = WORKFLOW_ROOT_PATH / '.tmp/test' / (current_profile_name + '-generator')

    def history_storage_path(self):
        return MANAGER_HISTORY_ROOT / self.current_profile_name

    def select_generation_service(self, saved_request_record=None):
        return 'flux-expression' if self.current_profile_name == 'flux-expression' else 'flux-image'

    def inspect_flux_model_status(self):
        return {'ready': False, 'generation_ready': False, 'can_prepare': False,
                'message': FLUX_RETIREMENT_MESSAGE, 'prepare_blocked_reason': FLUX_RETIREMENT_MESSAGE}

    def _reject_execution(self, *args, **kwargs):
        reject_archived_flux_execution()

    start_flux_model_preparation = validate_generation_request = validate_generation_runtime = _reject_execution
    select_generation_runner = launch_generation_worker = resume_generation_job = _reject_execution
    validate_generation_resume_target = validate_generation_resume = preview_generation_resume = _reject_execution
    resume_reviewed_generation_job = resume_reviewed_generation_guarded = resume_reviewed_untranslated_generation = _reject_execution

    def list_generation_history(self):
        records = super().list_generation_history()
        for record in records:
            request = self.job_storage_root / record['id'] / 'request.json'
            if request.is_file() and not request.is_symlink():
                record['request'] = json.loads(request.read_text())
        return records

    def handle_image_request(self, current_http_handler):
        from workflow.common.management_transport import send_management_json_response
        current_request_path = urlsplit(current_http_handler.path).path
        if current_http_handler.command == 'GET' and current_request_path == self.route_prefix_value + '/model-status':
            send_management_json_response(current_http_handler, 200, self.inspect_flux_model_status())
            return True
        return super().handle_image_request(current_http_handler)

    def enrich_generation_status(self, current_job_root, current_status_record):
        if self.current_profile_name == 'flux-seamless' and (current_job_root/'request.json').is_file():
            current_request_record=json.loads((current_job_root/'request.json').read_text())
            current_status_record['seamless_method']=current_request_record.get('seamless_method','edge-blend')
        return current_status_record
