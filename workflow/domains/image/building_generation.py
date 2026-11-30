"""건물 전용 Qwen 작업·이력 저장소. GPU 실행 잠금은 공용 실행기를 사용한다."""
from workflow.domains.image.qwen_21_generation import QwenPlainGenerationManager, WORKFLOW_ROOT_PATH
from workflow.domains.image.image_generation import MANAGER_HISTORY_ROOT

BUILDING_GENERATION_STORAGE = WORKFLOW_ROOT_PATH / '.tmp/test/building-generator'


class BuildingGenerationManager(QwenPlainGenerationManager):
    def __init__(self):
        super().__init__()
        self.route_prefix_value = '/building-generator'
        self.job_storage_root = BUILDING_GENERATION_STORAGE


    def history_storage_path(self):
        return MANAGER_HISTORY_ROOT / 'building-generator'
