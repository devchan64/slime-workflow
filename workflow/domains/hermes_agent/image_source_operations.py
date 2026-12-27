"""기존 이미지 생성기의 원본 작업을 복구 없이 관측한다."""
from workflow.common.gpu_job_contract import MINIMAX_IMAGE_SERVICE, WORKER_COMPLETED_STATE, WORKER_STATUS_FILENAME
from .generator_results import (
    GENERATOR_RESULT_AVAILABLE,
    GENERATOR_RESULT_NOT_READY,
    GENERATOR_RESULT_UNAVAILABLE,
    KNOWN_GENERATOR_STATUSES,
    UNKNOWN_GENERATOR_STATUS,
)
from importlib import import_module
from pathlib import Path
from workflow.common.source_history_catalog import SOURCE_HISTORY_SERVICE_ALIASES
from workflow.common.management_gateway import MANAGEMENT_SERVICE_ROUTES
from workflow.domains.hermes_agent.delegation_store import read_bounded_delegation_record,validate_service_job_identifier
from workflow.domains.hermes_agent.failure_observer import observe_hermes_generator_failure

IMAGE_FILENAME = 'result.png'
IMAGE_ROUTE = '{base}/jobs/{job_id}/{filename}'
IMAGE_SOURCE_SERVICES = (MINIMAX_IMAGE_SERVICE,)
IMAGE_SOURCE_MANAGER_RECORDS={
    MINIMAX_IMAGE_SERVICE:('workflow.domains.minimax_h3_image.generation','MiniMaxH3ImageManager'),
}


def resolve_image_source_service(current_service_name,current_job_identifier):
    if not isinstance(current_service_name,str) or current_service_name not in IMAGE_SOURCE_SERVICES or not validate_service_job_identifier(current_service_name,current_job_identifier):raise ValueError('이미지 원본 서비스 또는 작업 ID 오류')
    current_owner_name=SOURCE_HISTORY_SERVICE_ALIASES.get(current_service_name,current_service_name)
    if current_owner_name not in IMAGE_SOURCE_MANAGER_RECORDS:raise ValueError('이미지 원본 소유 서비스 오류')
    return current_owner_name


def make_image_source_manager(current_owner_name):
    current_module_name,current_class_name=IMAGE_SOURCE_MANAGER_RECORDS[current_owner_name]
    return getattr(import_module(current_module_name),current_class_name)()


def _image_url(owner, job_id):
    return IMAGE_ROUTE.format(base=MANAGEMENT_SERVICE_ROUTES[owner], job_id=job_id, filename=IMAGE_FILENAME)


def _image_result_status(status, image):
    """이미지 파일이 먼저 생겨도 작업 완료 전에는 결과로 공개하지 않는다."""
    if status != WORKER_COMPLETED_STATE:
        return GENERATOR_RESULT_NOT_READY
    return GENERATOR_RESULT_AVAILABLE if image else GENERATOR_RESULT_UNAVAILABLE


def read_hermes_image_source_job(current_service_name,current_job_identifier):
    current_owner_name=resolve_image_source_service(current_service_name,current_job_identifier)
    current_manager_value=make_image_source_manager(current_owner_name)
    current_storage_root=Path(current_manager_value.job_storage_root)
    current_job_root=current_storage_root/current_job_identifier
    if current_storage_root.is_symlink() or not current_storage_root.is_dir() or current_job_root.is_symlink() or not current_job_root.is_dir() or current_job_root.resolve().parent!=current_storage_root.resolve():raise ValueError('이미지 원본 작업 경로 오류')
    current_status_path=current_job_root/WORKER_STATUS_FILENAME
    current_status_record=read_bounded_delegation_record(current_status_path)
    if not isinstance(current_status_record,dict):raise ValueError('이미지 원본 상태 형식 오류')
    current_status_value=current_status_record.get('status')
    if current_status_value not in KNOWN_GENERATOR_STATUSES:current_status_value = UNKNOWN_GENERATOR_STATUS
    image = current_job_root / IMAGE_FILENAME
    image_url = None
    if current_status_value == WORKER_COMPLETED_STATE and not image.is_symlink() and image.is_file():
        image_url = _image_url(current_owner_name, current_job_identifier)
    if read_bounded_delegation_record(current_status_path) != current_status_record:
        raise ValueError('이미지 상태가 조회 중 변경되었습니다.')
    return {
        'source_service': current_owner_name,
        'status': current_status_value,
        'image': image_url,
        'result_status': _image_result_status(current_status_value, image_url),
        'note': '기록과 조회 시점의 파일 존재만 확인합니다. 이미지 내용·품질과 프로세스 생존은 별도 확인하세요.',
        **observe_hermes_generator_failure(current_status_value, current_status_record.get('error')),
    }


def validate_hermes_image_source_response(current_service_name,current_job_identifier,current_response_value):
    current_owner_name=resolve_image_source_service(current_service_name,current_job_identifier)
    if not isinstance(current_response_value,dict) or current_response_value.get('service')!=current_service_name or current_response_value.get('job_id')!=current_job_identifier or not isinstance(current_response_value.get('job'),dict):raise ValueError('이미지 원본 상태 응답 불일치')
    current_job_record=current_response_value['job']
    if current_job_record.get('source_service')!=current_owner_name or current_job_record.get('status') not in KNOWN_GENERATOR_STATUSES:raise ValueError('이미지 소유 서비스 또는 상태 오류')
    current_expected_path=_image_url(current_owner_name, current_job_identifier)
    current_image_path=current_job_record.get('image')
    if current_image_path is not None and (current_job_record['status'] != WORKER_COMPLETED_STATE or current_image_path!=current_expected_path):raise ValueError('이미지 결과 경로 오류')
    current_expected_status = _image_result_status(current_job_record['status'], current_image_path)
    if current_job_record.get('result_status')!=current_expected_status:raise ValueError('이미지 결과 상태 오류')
    return current_job_record
