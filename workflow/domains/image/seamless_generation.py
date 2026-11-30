"""폐기된 연결 타일 생성기의 기존 이력과 결과를 제공한다."""
import hashlib
import json
from pathlib import Path

from workflow.domains.image.image_generation import ImageGenerationManager, MANAGER_HISTORY_ROOT
from workflow.domains.image.three_reference_generation import verify_reference_snapshots

WORKFLOW_ROOT_PATH = Path(__file__).resolve().parents[3]

















class SeamlessGenerationManager(ImageGenerationManager):
    def __init__(self):
        super().__init__(three_reference_mode=True)
        self.route_prefix_value = '/seamless-tile-generator'
        self.job_storage_root = WORKFLOW_ROOT_PATH / '.tmp/test/seamless-tile-generator'

    def select_generation_runner(self, saved_request_record=None):
        if saved_request_record and saved_request_record.get('seamless_tile', {}).get('schema_version') == 1:
            raise ValueError('Qwen 2511 심리스 이력은 재개할 수 없습니다. 기존 결과를 조회하거나 Qwen 2.1로 새 작업을 생성하세요.')
        return 'generators/image/run_qwen_21_reference.py'

    def validate_generation_runtime(self, saved_request_record=None):
        if self.select_generation_runner(saved_request_record).endswith('run_qwen_21_reference.py'):
            from generators.image.qwen_21_runtime import validate_qwen_model_assets
            validate_qwen_model_assets()
            from workflow.domains.image.image_runtime import validate_image_runtime
            validate_image_runtime(WORKFLOW_ROOT_PATH / '.venv')
        else:
            super().validate_generation_runtime(saved_request_record)

    def history_storage_path(self):
        return MANAGER_HISTORY_ROOT / 'seamless-tile'

    def validate_generation_request(self, request_record_value):
        raise ValueError('연결 타일 생성기는 폐기되어 신규 생성을 지원하지 않습니다.')

    def validate_generation_resume(self, selected_job_directory):
        current_request_record = json.loads((selected_job_directory / 'request.json').read_text())
        self.select_generation_runner(current_request_record)
        current_command_path = selected_job_directory / 'gpu-command.json'
        if current_command_path.exists():
            current_command_record = json.loads(current_command_path.read_text())
            current_command_values = current_command_record.get('command')
            if not isinstance(current_command_values, list) or len(current_command_values) < 2 or Path(current_command_values[1]).name != 'run_qwen_21_reference.py':
                raise ValueError('저장된 심리스 실행 명령이 Qwen 2.1 실행기와 일치하지 않아 재개할 수 없습니다.')
        verify_reference_snapshots(selected_job_directory, current_request_record)
        if current_request_record.get('seamless_tile', {}).get('schema_version') not in (2, 3, 4, 6, 7):
            raise ValueError('폐기되었거나 지원하지 않는 심리스 실행 버전입니다. 기존 결과를 조회하거나 새 작업을 생성하세요.')
        if hashlib.sha256(current_request_record['prompt'].encode()).hexdigest() != current_request_record['seamless_tile']['prompt_sha256']:
            raise ValueError('저장된 프롬프트 해시가 일치하지 않습니다.')

    def read_generation_status_record(self, current_job_root, fallback_status_record=None, include_log_value=False):
        return self.enrich_generation_status(current_job_root,super().read_generation_status_record(current_job_root,fallback_status_record,include_log_value))

    def pause_generation_stage(self, selected_job_directory):
        current_request_record = json.loads((selected_job_directory/'request.json').read_text())
        if current_request_record.get('seamless_tile',{}).get('schema_version') not in (6,7):
            raise ValueError('단계별 패턴 생성 작업만 일시정지할 수 있습니다.')
        current_status_record = json.loads((selected_job_directory/'status.json').read_text())
        if current_status_record['status'] not in ('running','queued','paused'):
            raise ValueError('실행·대기·검수 대기 작업만 일시정지할 수 있습니다.')
        (selected_job_directory/'pause.request').touch()
        return {'id':selected_job_directory.name,'status':current_status_record['status'],'message':'현재 단계 저장 후 일시정지합니다. 완료한 단계는 유지합니다.'}

    def enrich_generation_status(self, current_job_root, current_status_record):
        current_request_path = current_job_root / 'request.json'
        if current_request_path.exists():
            current_request_record = json.loads(current_request_path.read_text())
            if current_request_record.get('seamless_tile', {}).get('schema_version') == 1:
                current_status_record['resume_allowed'] = False
                current_status_record['resume_block_reason'] = 'Qwen 2511 심리스 이력은 재개할 수 없습니다. Qwen 2.1로 새 작업을 생성하세요.'
        progress_record_path = current_job_root/'pipeline-progress.json'
        if progress_record_path.exists():
            current_status_record['pipeline'] = json.loads(progress_record_path.read_text())
        if current_status_record.get('pipeline',{}).get('total') == 5:
            current_pipeline_record = current_status_record['pipeline']
            current_status_record['progress'] = {'stage':current_status_record['status'],'label':current_pipeline_record['stage'],'step':current_pipeline_record.get('completed',0),'total':current_pipeline_record['total'],'percent':round(current_pipeline_record.get('completed',0)*100/current_pipeline_record['total']),'unit':'단계'}
        current_status_record['previews'] = {current_file_name:f'{self.route_prefix_value}/jobs/{current_job_root.name}/{current_file_name}' for current_file_name in ('grid-input.png','split-preview.png','sample-grid.png','center-tile.png','repair-input.png','repair-mask.png','repair-composite.png','grid-edited.png','result.png','tiled-preview.png') if (current_job_root/current_file_name).is_file()}
        if current_status_record['status'] == 'completed':
            current_status_record['repeated_image'] = f'{self.route_prefix_value}/jobs/{current_job_root.name}/tiled-preview.png'
        return current_status_record
