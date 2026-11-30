"""폐기된 타일 생성기의 카탈로그와 기존 이력을 제공한다."""
import json
from urllib.parse import urlsplit
import yaml
from workflow.domains.image.image_generation import ImageGenerationManager, IMAGE_JOB_ROOT, MANAGER_HISTORY_ROOT, WORKFLOW_ROOT_PATH

from workflow.common.generation_estimates import calculate_generation_estimate

TILE_CONFIGURATION_PATH = WORKFLOW_ROOT_PATH/'generators/terrain/config/tile_map.yaml'

def load_tile_configuration():
    from workflow.domains.character_animation.character_animation_assets import UniqueMappingLoader
    configuration_record_value = yaml.load(TILE_CONFIGURATION_PATH.read_text(),Loader=UniqueMappingLoader)
    if not isinstance(configuration_record_value,dict) or set(configuration_record_value)!={'schema_version','base_prompt','style_prompt'} or configuration_record_value['schema_version']!=2:
        raise ValueError('타일 설정 형식 오류')
    for prompt_field_name in ('base_prompt','style_prompt'):
        if not isinstance(configuration_record_value[prompt_field_name],str) or not configuration_record_value[prompt_field_name].strip():
            raise ValueError(f'타일 프롬프트 설정 오류: {prompt_field_name}')
    return configuration_record_value




class TileGenerationManager(ImageGenerationManager):
    def __init__(self):
        super().__init__()
        self.reference_upload_enabled=True
        self.route_prefix_value='/tile-map-generator'
        self.job_storage_root=IMAGE_JOB_ROOT/'tile-map'
    def history_storage_path(self):return MANAGER_HISTORY_ROOT/'tile-map'
    def list_generation_history(self):
        history_records = super().list_generation_history()
        for current_history_record in history_records:
            current_job_root=self.job_storage_root/current_history_record['id']
            current_history_record['path']=str(current_job_root.resolve())
            current_history_record['image']=f'{self.route_prefix_value}/jobs/{current_history_record["id"]}/result.png' if (current_job_root/'result.png').is_file() else None
            current_history_record['cropped_image']=f'{self.route_prefix_value}/jobs/{current_history_record["id"]}/border-crop.png' if (current_job_root/'border-crop.png').is_file() else None
        return history_records
    def validate_generation_request(self, request_record_value):
        raise ValueError('타일 생성기는 폐기되어 신규 생성을 지원하지 않습니다.')
    def enrich_generation_status(self, current_job_root, current_status_record):
        current_status_record=current_status_record|{'cropped_image':f'{self.route_prefix_value}/jobs/{current_job_root.name}/border-crop.png' if (current_job_root/'border-crop.png').is_file() else None}
        if current_status_record['status']!='running':return current_status_record
        current_request_value=json.loads((current_job_root/'request.json').read_text())
        completed_duration_values=[]
        for history_record_value in self.list_generation_history():
            previous_request_value=history_record_value['request']
            if history_record_value['status']['status']!='completed' or any(previous_request_value.get(key)!=current_request_value.get(key) for key in ('steps','width','height','action','floor_separation','generation_model')):continue
            result_record_path=self.job_storage_root/history_record_value['id']/'result.json'
            if result_record_path.is_file():
                elapsed_seconds_value=json.loads(result_record_path.read_text()).get('elapsed_seconds')
                if isinstance(elapsed_seconds_value,(int,float)) and elapsed_seconds_value>0:completed_duration_values.append(elapsed_seconds_value)
            if len(completed_duration_values)==5:break
        current_estimate_record = calculate_generation_estimate(
            current_status_record, completed_duration_values,
            '동일 타일 설정의 완료 이력; 실행 시작 시각이나 표본이 없으면 계산 중',
            'GPU 대기 제외; 타일 생성 전체',
        )
        return current_status_record | {'estimate': current_estimate_record}

    def handle_image_request(self,current_http_handler):
        route_path_value=urlsplit(current_http_handler.path).path
        if current_http_handler.command=='GET' and route_path_value=='/tile-map-generator/catalog':
            response_payload_value=json.dumps(load_tile_configuration(),ensure_ascii=False).encode()
            current_http_handler.send_response(200);current_http_handler.send_header('Content-Type','application/json; charset=utf-8');current_http_handler.send_header('Content-Length',str(len(response_payload_value)));current_http_handler.end_headers();current_http_handler.wfile.write(response_payload_value);return True
        return super().handle_image_request(current_http_handler)
