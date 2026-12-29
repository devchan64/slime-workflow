"""기존 이력만 조회해 재개 확인값에 같은 입력의 작업 상태를 묶는다."""
import hashlib
import json
import re

from generators.minimax_h3_image.sampling import saved_sampler
from workflow.common.gpu_job_contract import (
    WORKER_COMPLETED_STATE, WORKER_QUEUED_STATE, WORKER_REQUEST_FILENAME,
    WORKER_RUNNING_STATE, WORKER_STATUS_FILENAME,
)
from workflow.domains.image.three_reference_generation import verify_reference_snapshots

IMAGE_JOB_NAME_PATTERN = re.compile(r'\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}-[a-f0-9]{8}')
DUPLICATE_STATUS_LABELS = {
    WORKER_QUEUED_STATE: '대기', WORKER_RUNNING_STATE: '실행', WORKER_COMPLETED_STATE: '완료',
}
IMAGE_GENERATION_FIELDS = ('prompt', 'seed', 'width', 'height', 'steps', 'output_size', 'model_id', 'model_version')


def read_history_record(record_file_path):
    if record_file_path.is_symlink() or not record_file_path.is_file():
        raise ValueError('이력 파일을 확인할 수 없습니다.')
    return json.loads(record_file_path.read_text(encoding='utf-8'))


def image_generation_parameters(saved_image_request):
    return (saved_sampler(saved_image_request), *(saved_image_request.get(field_name_key)
                                                  for field_name_key in IMAGE_GENERATION_FIELDS))


def find_duplicate_images(image_job_path):
    """관련 없는 손상된 이력은 건너뛴다. 대상 입력 검증 오류는 호출자에게 전달한다."""
    target_image_request = read_history_record(image_job_path / WORKER_REQUEST_FILENAME)
    target_image_parameters = image_generation_parameters(target_image_request)
    target_reference_hashes = verify_reference_snapshots(image_job_path, target_image_request)
    matching_image_jobs = []
    for candidate_job_path in image_job_path.parent.iterdir():
        if (candidate_job_path == image_job_path or not IMAGE_JOB_NAME_PATTERN.fullmatch(candidate_job_path.name)
                or candidate_job_path.is_symlink() or not candidate_job_path.is_dir()):
            continue
        try:
            candidate_job_state = read_history_record(candidate_job_path / WORKER_STATUS_FILENAME)['status']
            if candidate_job_state not in DUPLICATE_STATUS_LABELS:
                continue
            candidate_job_request = read_history_record(candidate_job_path / WORKER_REQUEST_FILENAME)
            if (image_generation_parameters(candidate_job_request) == target_image_parameters
                    and verify_reference_snapshots(candidate_job_path, candidate_job_request) == target_reference_hashes):
                matching_image_jobs.append((candidate_job_path.name, candidate_job_state))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            continue
    return sorted(matching_image_jobs, reverse=True)


def reviewed_image_fingerprint(original_resume_fingerprint, matching_image_jobs):
    if not matching_image_jobs:
        return original_resume_fingerprint
    return hashlib.sha256(json.dumps([original_resume_fingerprint, matching_image_jobs]).encode()).hexdigest()


def duplicate_image_warning(matching_image_jobs):
    if not matching_image_jobs:
        return None
    matching_job_summary = ', '.join(f'{job_identifier_value} ({DUPLICATE_STATUS_LABELS[job_status_value]})'
                                     for job_identifier_value, job_status_value in matching_image_jobs[:3])
    return f'동일한 입력의 작업 {len(matching_image_jobs)}건이 있습니다. {matching_job_summary}. 재개하면 다시 생성합니다.'
