"""폐기된 바닥 타일의 카탈로그와 기존 이력 서비스."""
import json
from urllib.parse import urlsplit
import yaml
from workflow.domains.tile.tile_generation import TileGenerationManager
from workflow.domains.image.image_generation import IMAGE_JOB_ROOT, MANAGER_HISTORY_ROOT, WORKFLOW_ROOT_PATH
from workflow.domains.character_animation.character_animation_assets import UniqueMappingLoader

FLOOR_CONFIGURATION_PATH = WORKFLOW_ROOT_PATH/'generators/terrain/config/floor_tile.yaml'
FLOOR_RETIREMENT_MESSAGE = '바닥 타일 생성기는 폐기되었습니다. 생성과 재개는 지원하지 않습니다.'

def load_floor_configuration():
    configuration_record_value = yaml.load(FLOOR_CONFIGURATION_PATH.read_text(), Loader=UniqueMappingLoader)
    if not isinstance(configuration_record_value, dict) or set(configuration_record_value) != {'schema_version','base_prompt','margin_prompt','style_prompt','default_add_margins','default_user_prompt'} or configuration_record_value['schema_version'] != 5:
        raise ValueError('바닥 타일 설정 형식 오류')
    if any(not isinstance(configuration_record_value[current_field_name],str) or not configuration_record_value[current_field_name].strip() for current_field_name in ('base_prompt','margin_prompt','style_prompt','default_user_prompt')):
        raise ValueError('바닥 타일 설정 문자열 오류')
    if type(configuration_record_value['default_add_margins']) is not bool:
        raise ValueError('여백 기본 설정은 boolean이어야 합니다.')
    return configuration_record_value





class FloorGenerationManager(TileGenerationManager):
    def __init__(self):
        super().__init__()
        self.reference_upload_enabled = False
        self.route_prefix_value = '/floor-tile-generator'
        self.job_storage_root = IMAGE_JOB_ROOT/'floor-tile'
    def select_generation_runner(self, saved_request_record=None):
        if saved_request_record is None or saved_request_record.get('generation_model') == 'Qwen/Qwen-Image-Edit-2511':
            return 'generators/image/run_qwen_2511_three_reference.py'
        raise ValueError('이전 맵 타일 생성 이력은 재개할 수 없습니다. 현재 설정으로 새로 생성하세요.')
    def validate_generation_resume(self, selected_job_directory):
        raise ValueError(FLOOR_RETIREMENT_MESSAGE)
    def validate_generation_runtime(self, saved_request_record=None):
        raise ValueError(FLOOR_RETIREMENT_MESSAGE)
    def history_storage_path(self): return MANAGER_HISTORY_ROOT/'floor-tile'
    def validate_generation_request(self, request_record_value):
        raise ValueError(FLOOR_RETIREMENT_MESSAGE)
    def enrich_generation_status(self, current_job_root, current_status_record):
        current_status_record = super().enrich_generation_status(current_job_root,current_status_record)
        current_status_record['resume_allowed'] = False
        current_status_record['resume_block_reason'] = FLOOR_RETIREMENT_MESSAGE
        for current_field_name,current_file_name in (('separated_image','single-tile.png'),('extracted_image','center-tile.png'),('rectified_image','square-crop.png'),('detected_image','quadrilateral.png')):
            current_status_record[current_field_name] = f'{self.route_prefix_value}/jobs/{current_job_root.name}/{current_file_name}' if (current_job_root/current_file_name).is_file() else None
        return current_status_record
    def handle_image_request(self,current_http_handler):
        if current_http_handler.command=='GET' and urlsplit(current_http_handler.path).path==self.route_prefix_value+'/catalog':
            response_payload_value=json.dumps(load_floor_configuration(),ensure_ascii=False).encode()
            current_http_handler.send_response(200)
            current_http_handler.send_header('Content-Type','application/json; charset=utf-8')
            current_http_handler.send_header('Content-Length',str(len(response_payload_value)))
            current_http_handler.end_headers()
            current_http_handler.wfile.write(response_payload_value)
            return True
        return super().handle_image_request(current_http_handler)
