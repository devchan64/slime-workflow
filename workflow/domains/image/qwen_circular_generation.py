"""폐기된 순환 Qwen 생성기의 기존 이력과 비교 결과를 제공한다."""
from workflow.domains.image.qwen_21_generation import QwenPlainGenerationManager, WORKFLOW_ROOT_PATH
from workflow.domains.image.image_generation import MANAGER_HISTORY_ROOT


class QwenCircularGenerationManager(QwenPlainGenerationManager):
    def __init__(self):
        super().__init__()
        self.route_prefix_value = '/image-generation-21-circular'
        self.job_storage_root = WORKFLOW_ROOT_PATH / '.tmp/test/qwen-image-21-circular'

    def validate_generation_request(self, request_record_value):
        raise ValueError('Qwen 순환 생성기는 폐기되어 신규 생성을 지원하지 않습니다.')

    def enrich_generation_status(self, current_job_root, current_status_record):
        for current_image_name in ('baseline', 'baseline-preview'):
            if (current_job_root / (current_image_name + '.png')).is_file():
                current_status_record[current_image_name] = f'{self.route_prefix_value}/jobs/{current_job_root.name}/{current_image_name}.png'
        return current_status_record

    def history_storage_path(self):
        return MANAGER_HISTORY_ROOT / 'qwen-21-circular'
