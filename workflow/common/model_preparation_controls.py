"""모델 준비 상태와 서비스별 게이트웨이 명령을 연결한다."""
from generators.music.service_constants import SOUND_EFFECT_SERVICE
from workflow.common.generation_commands import HISTORY_COMMAND_NAME
from workflow.common.gpu_job_contract import (
    MINIMAX_IMAGE_SERVICE,
    WORKER_CANCELLED_STATE,
    WORKER_COMPLETED_STATE,
    WORKER_FAILED_STATE,
    WORKER_QUEUED_STATE,
    WORKER_RUNNING_STATE,
)
from workflow.common.management_commands import (
    DOWNLOAD_STATUS_COMMAND,
    MODEL_PREPARATION_RUNNING,
    MODEL_PREPARATION_UNKNOWN,
    MODEL_STATUS_COMMAND,
    PREPARATION_COMMAND_NAME,
)
from workflow.common.model_license_contract import LICENSE_STATUS_INVALID, LICENSE_STATUS_MISSING

PREPARATION_LABELS = {
    WORKER_QUEUED_STATE: '대기 중',
    WORKER_RUNNING_STATE: '진행 중',
    WORKER_COMPLETED_STATE: '완료',
    WORKER_FAILED_STATE: '실패',
    WORKER_CANCELLED_STATE: '취소됨',
}
PREPARATION_BLOCKED = '현재 서비스 정책상 모델 다운로드가 중단되었습니다.'


def _recent_preparation(history: dict) -> dict | None:
    """진행 중인 준비 요청을 우선하고 없으면 이력의 첫 준비 요청을 사용한다."""
    preparations = [
        job for job in history.get('records', [])
        if job.get('request', {}).get('action') == PREPARATION_COMMAND_NAME
    ]
    active = [
        job for job in preparations
        if job.get('status', {}).get('status') in (WORKER_QUEUED_STATE, WORKER_RUNNING_STATE)
    ]
    return (active or preparations or [None])[0]


def _audio_preparation_status(service: str, generation: dict, execute) -> dict:
    """파일 준비와 생성 가능 여부를 구분한다. 실행 중인 다운로드 상태는 과거 이력으로 덮지 않는다."""
    files = execute(service, DOWNLOAD_STATUS_COMMAND, {})
    generation_ready = generation['ready']
    available = files['ready'] or generation.get('artifacts_ready', False) or generation_ready
    result = {
        **files,
        'generation_ready': generation_ready,
        'ready': available and files.get('license_status') not in (LICENSE_STATUS_MISSING, LICENSE_STATUS_INVALID),
        'message': files['message'] + ' · ' + generation['message'],
    }
    job = _recent_preparation(execute(service, HISTORY_COMMAND_NAME, {}))
    if job:
        state = job.get('status', {}).get('status', MODEL_PREPARATION_UNKNOWN)
        label = PREPARATION_LABELS.get(state, state)
        result['message'] += f' · 최근 모델 준비: {label}'
        if result.get('preparation_status') != MODEL_PREPARATION_RUNNING:
            result['preparation_status'] = state
    return result


def execute_model_preparation_command(current_service_name, current_command_name, current_payload_record, execute_remote_management_command):
    """준비 금지 정책은 원격 요청 전에 확인하고 서비스별 상태 응답을 공용 형식으로 변환한다."""
    from workflow.common.management_gateway import (
        DOWNLOAD_MODEL_COMMAND, MANAGEMENT_SERVICE_COMMANDS, inspect_registered_model_operation,
    )

    commands = MANAGEMENT_SERVICE_COMMANDS.get(current_service_name, ())
    allowed = inspect_registered_model_operation(current_service_name, commands, PREPARATION_COMMAND_NAME) is not None
    if current_command_name == PREPARATION_COMMAND_NAME:
        if not allowed:
            raise ValueError(PREPARATION_BLOCKED)
        if current_service_name == SOUND_EFFECT_SERVICE:
            return execute_remote_management_command(current_service_name, DOWNLOAD_MODEL_COMMAND, {})

    result = execute_remote_management_command(current_service_name, current_command_name, current_payload_record)
    if current_command_name != MODEL_STATUS_COMMAND:
        return result
    if current_service_name == MINIMAX_IMAGE_SERVICE:
        return {**result, 'can_prepare': False,
                'prepare_blocked_reason': '이 모델은 워크플로 화면에서 다운로드할 수 없습니다. 설치된 파일 상태를 확인하세요.'}
    if not allowed:
        result = {**result, 'generation_ready': False, 'can_prepare': False, 'prepare_blocked_reason': PREPARATION_BLOCKED}
    if current_service_name == SOUND_EFFECT_SERVICE:
        return _audio_preparation_status(current_service_name, result, execute_remote_management_command)
    return result
