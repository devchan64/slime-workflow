"""생성기 작업과 이력 색인을 서비스별로 함께 전환한다."""
import re
from workflow.domains.animationgpt.contract import SERVICE as ANIMATIONGPT_SERVICE
from workflow.generators.sam2.contract import SERVICE as SAM2_SERVICE

from generators.music.service_constants import AUDIO_SERVICE_NAMES

HISTORY_JOBS = 'jobs'
HISTORY_INDEX = 'index'
HISTORY_DIRECTORY = '.local/generation-history'
MIGRATION_DIRECTORY = '_migration'
PENDING_SUFFIX = '.pending'
LEGACY_INDEX_NAME = 'manager-current'
LEGACY_ROOT = '.tmp'
LEGACY_JOBS_DIRECTORY = LEGACY_ROOT + '/test'
ARCHIVED_QWEN_LAYERED = 'qwen-image-layered'
ARCHIVED_WAN_CONTROL = 'wan22-fun-control'

GENERATION_SERVICE_NAMES = (ANIMATIONGPT_SERVICE, SAM2_SERVICE, 'minimax-h3-image', 'minimax-h3-i2v', 'minimax-h3-ref2va',
                            'kimodo', 'dwpose', 'prompt-translation', *AUDIO_SERVICE_NAMES)
# 기존 이력만 보관하는 서비스는 실행·미디어 허용 목록에 추가하지 않는다.
ARCHIVED_HISTORY_NAMES = ('see-through', ARCHIVED_QWEN_LAYERED, 'flux-image', 'flux-building', 'flux-character', 'flux-expression',
                          'flux-mannequin', 'flux-seamless', 'wan21-t2v', 'wan21-i2v',
                          'wan22-animate2', 'wan22-i2v', 'wan22-vace', ARCHIVED_WAN_CONTROL)


def legacy_generation_paths(workflow_root_path, generation_service_name):
    if generation_service_name not in GENERATION_SERVICE_NAMES + ARCHIVED_HISTORY_NAMES:
        raise ValueError('등록된 생성기 이력 경로가 아닙니다.')
    legacy_directory_name = generation_service_name + ('-generator' if generation_service_name.startswith('flux-') else '')
    return (workflow_root_path/LEGACY_JOBS_DIRECTORY/legacy_directory_name,
            workflow_root_path / LEGACY_ROOT / LEGACY_INDEX_NAME / generation_service_name)


def resolve_generation_paths(workflow_root_path, generation_service_name):
    legacy_job_root, legacy_index_root = legacy_generation_paths(workflow_root_path, generation_service_name)
    generation_history_root = workflow_root_path/HISTORY_DIRECTORY
    service_history_root = generation_history_root/generation_service_name
    if generation_history_root.resolve() != generation_history_root.absolute() or service_history_root.is_symlink():
        raise ValueError('생성 이력 루트에 심볼릭 링크가 있습니다.')
    if (generation_history_root/MIGRATION_DIRECTORY/(generation_service_name+PENDING_SUFFIX)).exists():
        raise ValueError(f'생성 이력 이관 중: {generation_service_name}')
    # 미전환 설치만 기존 쌍을 사용한다. 초기화로 새 jobs가 비어도 이전 자료를 합치지 않는다.
    if (generation_history_root/MIGRATION_DIRECTORY/(generation_service_name+'.json')).exists() and not service_history_root.is_dir():
        raise ValueError(f'이관한 생성 이력 루트 누락: {generation_service_name}')
    if not service_history_root.exists() and (
            any(current_entry_path.is_dir() for current_entry_path in legacy_job_root.glob('*'))
            or any(legacy_index_root.glob('*.json'))):
        selected_history_paths = (legacy_job_root, legacy_index_root)
    else:
        selected_history_paths = (service_history_root/HISTORY_JOBS, service_history_root/HISTORY_INDEX)
    for current_history_path in selected_history_paths:
        if current_history_path.resolve() != current_history_path.absolute():
            raise ValueError('생성 이력 루트에 심볼릭 링크가 있습니다.')
    return selected_history_paths


def resolve_generation_index(manager_history_root, generation_service_name, current_job_root):
    """작업 경로를 별도로 지정한 관리자는 운영 색인을 읽거나 초기화할 수 없다."""
    if generation_service_name not in GENERATION_SERVICE_NAMES or manager_history_root.name != LEGACY_INDEX_NAME:
        return manager_history_root/generation_service_name
    registered_job_root, registered_index_root = resolve_generation_paths(
        manager_history_root.parents[1], generation_service_name)
    if current_job_root == registered_job_root:
        return registered_index_root
    return current_job_root.parent/(current_job_root.name + '-index')/generation_service_name


def resolve_queue_storage(workflow_root_path, generation_service_name):
    if generation_service_name in GENERATION_SERVICE_NAMES:
        return resolve_generation_paths(workflow_root_path, generation_service_name)[0]
    if generation_service_name not in ('review-capture', 'minimax-h3-experiment'):
        raise ValueError('미등록 대기열 서비스')
    return workflow_root_path/LEGACY_JOBS_DIRECTORY/generation_service_name


def managed_generation_path(workflow_root_path, current_file_path):
    """등록된 생성기의 jobs 내부만 허용한다. 호출부에서 파일 종류와 작업 ID를 검증한다."""
    generation_history_root = workflow_root_path/HISTORY_DIRECTORY
    if not current_file_path.is_relative_to(generation_history_root):
        return False
    relative_path_parts = current_file_path.relative_to(generation_history_root).parts
    return (len(relative_path_parts) >= 3 and relative_path_parts[0] in GENERATION_SERVICE_NAMES
            and re.fullmatch(r'\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d-[a-f0-9]{8}', relative_path_parts[2]) is not None
            and relative_path_parts[1] == HISTORY_JOBS and '..' not in relative_path_parts
            and current_file_path.resolve() == current_file_path)
