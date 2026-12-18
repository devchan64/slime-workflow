"""캐릭터 PNG 한 장을 GPU 작업으로 접수한다."""
import io
import json
import re
import secrets
from urllib.parse import urlsplit

from PIL import Image

from workflow.common.history_summaries import validate_history_tag
from workflow.common.management_transport import send_management_json_response
from workflow.common.model_prepare_process import inspect_registered_preparation, start_registered_preparation
from workflow.common.queue_generation_telemetry import merge_generation_worker_metrics
from workflow.common.reference_video_generation import ReferenceVideoGenerationManager
from workflow.domains.image.image_generation import ImageGenerationManager
from workflow.domains.image.three_reference_generation import REFERENCE_IMAGE_LIMIT, decode_reference_image
from .assets import JOBS, MODELS, ROOT, SERVICE, missing_files, runtime_ready, validate


def inspect_model():
    missing = missing_files()
    total = sum(len(model['files']) for model in MODELS.values())
    runtime = runtime_ready()
    state = inspect_registered_preparation(ROOT, SERVICE)
    return dict(ready=not missing, generation_ready=not missing and runtime and state != 'running',
                preparation_status=state, missing=missing,
                message=f'모델 파일 {total-len(missing)}/{total} · ' +
                        ('ROCm 실행 환경 설치됨' if runtime else 'See-through 실행 환경 설치 필요'))


def validate_request(payload):
    if (not isinstance(payload, dict) or payload.get('action') != 'generate'
            or set(payload) - {'action', 'images', 'seed', 'history_tag', 'profile_unet', 'steps'}
            or not isinstance(payload.get('images'), list) or len(payload['images']) != 1):
        raise ValueError('캐릭터 PNG 한 장과 요청 항목을 확인하세요.')
    if type(payload.get('profile_unet', False)) is not bool:
        raise ValueError('profile_unet은 참 또는 거짓이어야 합니다.')
    steps = payload.get('steps', 120)
    if type(steps) is not int or steps not in (60, 80, 100, 120):
        raise ValueError('총 스텝은 60, 80, 100 또는 120이어야 합니다.')
    seed = payload['seed'] if 'seed' in payload else secrets.randbelow(2**31)
    if type(seed) is not int or not 0 <= seed <= 2147483647:
        raise ValueError('시드는 0~2147483647 정수여야 합니다.')
    data = decode_reference_image(payload['images'][0], preserve_alpha=True)
    if len(data) > REFERENCE_IMAGE_LIMIT:
        raise ValueError('캐릭터 PNG는 3MB 이하여야 합니다.')
    with Image.open(io.BytesIO(data)) as image:
        if image.is_animated or (image.mode == 'RGBA' and not image.getchannel('A').getbbox()):
            raise ValueError('캐릭터가 보이는 정지 PNG 한 장을 선택하세요.')
        width, height = image.size
    return dict(payload, seed=seed, history_tag=validate_history_tag(payload.get('history_tag', '')),
                width=width, height=height, frames=1, steps=steps, resolution=1024)


class SeeThroughManager(ReferenceVideoGenerationManager):
    def __init__(self):
        super().__init__('/'+SERVICE, JOBS, 'workflow/generators/see_through/worker.py',
                         validate_request, validate, inspect_model)

    def validate_generation_resume(self, selected_job_directory, recover_interrupted_value=True):
        import base64
        saved = super().validate_generation_resume(selected_job_directory, recover_interrupted_value)
        if saved.get('references') != ['reference-1.png'] or not {'seed', 'steps'} <= saved.keys():
            raise ValueError('재개할 See-through 입력과 시드, 스텝을 확인하세요.')
        payload = {key:saved[key] for key in ('action', 'seed', 'steps', 'history_tag', 'profile_unet') if key in saved}
        payload['images'] = [base64.b64encode((selected_job_directory/'reference-1.png').read_bytes()).decode('ascii')]
        checked = validate_request(payload)
        if any(saved.get(key) != checked[key] for key in ('width', 'height', 'frames', 'resolution')):
            raise ValueError('저장된 See-through 입력 크기 또는 프레임 설정이 다릅니다.')
        return saved

    def select_generation_service(self, saved_request_record=None):
        return SERVICE

    def handle_image_request(self, handler):
        if (handler.command == 'POST' and urlsplit(handler.path).path == '/'+SERVICE+'/jobs'
                and getattr(handler, 'management_command_payload', None) == {'action': 'prepare'}):
            send_management_json_response(handler, 200, start_registered_preparation(ROOT, SERVICE))
            return True
        return super().handle_image_request(handler)

    def read_generation_status_record(self, current_job_root, fallback_status_record=None, include_log_value=False):
        status = ImageGenerationManager.read_generation_status_record(
            self, current_job_root, fallback_status_record, include_log_value)
        pointer = current_job_root / 'current-attempt.json'
        if status['status'] != 'running' or not pointer.is_file() or pointer.is_symlink():
            return status
        attempt = json.loads(pointer.read_text())['id']
        if not re.fullmatch('[a-f0-9]{32}', attempt):
            raise ValueError('See-through 실행 시도 ID 오류')
        path = current_job_root / 'attempts' / attempt / 'metrics.json'
        if path.resolve() != path or not path.is_file():
            return status
        metrics = json.loads(path.read_text())
        if not merge_generation_worker_metrics(status, metrics):
            return status
        event = {'generation.stage':metrics['stage'], 'generation.step':metrics['step'],
                 'generation.step.total':metrics['step_total'], 'generation.updated_at':metrics['updated_at']}
        estimate = metrics.get('inference_estimate')
        if estimate and metrics['stage'] == 'inference':
            event.update({'generation.estimate.'+key:estimate[key] for key in ('basis','sample_count','scope')})
            event['generation.estimate.remaining_seconds'] = estimate['remaining']
            event['generation.estimate.completion_time'] = estimate['completion']
        status['progress_event'] = event
        return status
