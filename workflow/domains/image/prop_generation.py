"""폐기된 소품 생성기의 기존 이력과 모델 상태를 제공한다."""
from urllib.parse import urlsplit

from workflow.common.management_transport import send_management_json_response
from workflow.domains.image.qwen_21_generation import QwenPlainGenerationManager, WORKFLOW_ROOT_PATH
from workflow.domains.image.image_generation import MANAGER_HISTORY_ROOT


class PropGenerationManager(QwenPlainGenerationManager):
    def __init__(self):
        super().__init__()
        self.route_prefix_value = '/prop-generator'
        self.job_storage_root = WORKFLOW_ROOT_PATH / '.tmp/test/prop-generator'

    def history_storage_path(self):
        return MANAGER_HISTORY_ROOT / 'prop-generator'

    def validate_generation_runtime(self, saved_request_record=None):
        raise ValueError('소품 생성기는 폐기되어 모델 준비와 생성을 지원하지 않습니다.')

    def handle_image_request(self, current_http_handler):
        current_request_path = urlsplit(current_http_handler.path).path
        current_command_payload = getattr(current_http_handler, 'management_command_payload', None)
        if current_http_handler.command == 'GET' and current_request_path == self.route_prefix_value + '/model-status':
            send_management_json_response(current_http_handler, 200, {
                'ready': False, 'generation_ready': False,
                'message': '소품 생성기는 폐기되었습니다.', 'preparation_status': 'unavailable',
            })
            return True
        if current_command_payload is not None:
            if (current_http_handler.command == 'POST' and current_request_path == self.route_prefix_value + '/jobs'
                    and isinstance(current_command_payload, dict) and current_command_payload.get('action') == 'prepare'):
                raise ValueError('소품 생성기는 폐기되어 모델 준비를 지원하지 않습니다.')
        return super().handle_image_request(current_http_handler)
