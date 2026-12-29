"""H3 Image requests use the common image history and GPU queue."""
from workflow.common.generation_storage import resolve_generation_index
import json
from pathlib import Path
from urllib.parse import urlsplit
from workflow.domains.minimax_h3_image.resume_duplicates import (
    IMAGE_JOB_NAME_PATTERN, duplicate_image_warning, find_duplicate_images, reviewed_image_fingerprint,
)

from generators.minimax_h3_image.residency import IMAGE_WORKER_PATH
from generators.minimax_h3_image.contracts import STORAGE, PYTHON, inspect_runtime, validate_request
from workflow.domains.image.image_generation import ImageGenerationManager, MANAGER_HISTORY_ROOT
from workflow.common.management_transport import send_management_json_response


class MiniMaxH3ImageManager(ImageGenerationManager):
    def __init__(self):
        super().__init__(reference_upload_enabled=True)
        self.route_prefix_value = '/minimax-h3-image'
        self.job_storage_root = STORAGE

    def select_generation_runner(self, saved_request_record=None):
        return IMAGE_WORKER_PATH

    def select_generation_python(self, saved_request_record=None):
        return PYTHON

    def select_generation_service(self, saved_request_record=None):
        return 'minimax-h3-image'

    def history_storage_path(self):
        return resolve_generation_index(MANAGER_HISTORY_ROOT, 'minimax-h3-image', self.job_storage_root)

    def validate_generation_request(self, request):
        return validate_request(request)

    def validate_generation_runtime(self, saved_request_record=None):
        state = inspect_runtime()
        if not state['generation_ready']:
            raise ValueError(state['message'])

    def _resume_directory(self, directory):
        directory = Path(directory)
        root = Path(self.job_storage_root)
        if (root.is_symlink() or directory.is_symlink() or not directory.is_dir()
                or not IMAGE_JOB_NAME_PATTERN.fullmatch(directory.name)
                or directory.parent.resolve() != root.resolve()):
            raise ValueError('MiniMax 이미지 재개 작업 경로 오류')
        return directory

    def _resume_command(self, directory):
        from workflow.domains.image.image_generation import WORKFLOW_ROOT_PATH
        return [str(self.select_generation_python()), str(WORKFLOW_ROOT_PATH / self.select_generation_runner()), '--job-dir', str(directory)]

    def _validate_resume_input(self, directory):
        from workflow.domains.minimax_h3_image.input_restore import load_saved_input
        if any((directory / name).exists() or (directory / name).is_symlink()
               for name in ('result.png', 'raw-result.png', 'result.json')):
            raise ValueError('기존 결과 파일을 보존하기 위해 이 작업은 재개할 수 없습니다.')
        try:
            load_saved_input(self.job_storage_root, directory.name)
        except (KeyError, IndexError) as error:
            raise ValueError('저장된 입력이 불완전하여 재개할 수 없습니다.') from error
        self.validate_generation_runtime()

    def preview_generation_resume(self, directory):
        from workflow.common.gpu_job_queue import preview_gpu_resume_records
        directory = self._resume_directory(directory)
        result = preview_gpu_resume_records(directory, self.select_generation_service(), self._resume_command(directory),
                                             lambda _request: self._validate_resume_input(directory))
        matching_image_jobs = find_duplicate_images(directory)
        result['expected_resume_fingerprint'] = reviewed_image_fingerprint(
            result['expected_resume_fingerprint'], matching_image_jobs)
        if matching_image_jobs:
            result['duplicate_warning'] = duplicate_image_warning(matching_image_jobs)
        return {'id': directory.name, 'service': 'minimax-h3-image', **result,
                'note': '저장된 입력·참조·상태와 실행 명령을 확인했습니다. GPU 가용성은 별도입니다.'}

    def resume_reviewed_generation_job(self, directory, fingerprint):
        from workflow.common.gpu_job_queue import fingerprint_resume_job_records, resume_gpu_generation
        directory = self._resume_directory(directory)
        command = self._resume_command(directory)
        original_resume_fingerprint = fingerprint_resume_job_records(directory)

        def validate_reviewed_image(current_job_path):
            self._validate_resume_input(current_job_path)
            if reviewed_image_fingerprint(original_resume_fingerprint, find_duplicate_images(current_job_path)) != fingerprint:
                raise ValueError('재개 기록 또는 동일 입력 작업 상태가 변경됐습니다. 다시 검토하세요.')

        return resume_gpu_generation(directory, expected_resume_fingerprint=original_resume_fingerprint,
                                     expected_resume_service=self.select_generation_service(),
                                     expected_resume_command=command,
                                     resume_validation_callback=validate_reviewed_image)

    def validate_generation_resume(self, selected_job_directory):
        current_job_path = self._resume_directory(selected_job_directory)
        self._validate_resume_input(current_job_path)
        if find_duplicate_images(current_job_path):
            raise ValueError('동일 입력 작업이 있습니다. 생성 재개 검토에서 확인하세요.')

    def enrich_generation_status(self, job_root, status):
        path = job_root / 'request.json'
        if path.is_symlink() or not path.is_file():
            raise ValueError('저장된 입력을 확인할 수 없습니다.')
        return {**status, 'id': job_root.name, 'request': json.loads(path.read_text(encoding='utf-8'))}

    def handle_image_request(self, handler):
        path = urlsplit(handler.path).path
        if handler.command == 'POST' and path in (self.route_prefix_value + '/building-review/send', self.route_prefix_value + '/building-review/read'):
            try:
                from workflow.domains.minimax_h3_image.building_candidates import send_candidate, read_candidate
                payload = getattr(handler, 'management_command_payload', None)
                if not isinstance(payload, dict):
                    raise ValueError('요청을 확인하세요.')
                candidate_root = self.job_storage_root.parent / 'building-review-candidates'
                result = send_candidate(self.job_storage_root, candidate_root, payload.get('id')) if path.endswith('/send') else read_candidate(candidate_root, payload.get('id'), payload.get('sha256'))
                send_management_json_response(handler, 200, result)
            except (ValueError, TypeError, OSError, json.JSONDecodeError) as error:
                send_management_json_response(handler, 400, {'error': str(error)})
            return True
        if handler.command == 'GET' and urlsplit(handler.path).path == self.route_prefix_value + '/model-status':
            send_management_json_response(handler, 200, inspect_runtime())
            return True
        if handler.command == 'POST' and urlsplit(handler.path).path == self.route_prefix_value + '/preview':
            try:
                payload = getattr(handler, 'management_command_payload', None)
                if payload is None:
                    size = int(handler.headers.get('Content-Length', '0'))
                    if not 0 < size <= 40200000:
                        raise ValueError('요청 크기 오류')
                    from workflow.common.management_gateway import parse_management_request_json
                    payload = parse_management_request_json(handler.rfile.read(size))
                result = validate_request(payload)
                send_management_json_response(handler, 200, {'prompt': result['prompt'], 'prompt_sha256': result['prompt_sha256']})
            except (ValueError, TypeError, UnicodeError) as error:
                send_management_json_response(handler, 400, {'error': str(error)})
            return True
        return super().handle_image_request(handler)
