"""원본 오류를 노출하지 않고 확인된 실패 사유를 표시한다."""
from workflow.common.gpu_job_contract import WORKER_FAILED_STATE

# 이전 GPU 큐에는 메모리 보호 오류를 구분하는 별도 코드가 없다.
HOST_MEMORY_GUARD_PREFIX = '시스템 RAM 보호:'
HOST_MEMORY_MONITOR_PREFIX = '시스템 RAM 감시 실패:'
MEMORY_GUARD_ERROR_PREFIXES = (HOST_MEMORY_GUARD_PREFIX, HOST_MEMORY_MONITOR_PREFIX)

HOST_MEMORY_GUARD_CODE = 'host_memory_guard'
HOST_MEMORY_MONITOR_FAILED_CODE = 'host_memory_monitor_failed'
GPU_OUT_OF_MEMORY_CODE = 'gpu_out_of_memory'
UNCLASSIFIED_FAILURE_CODE = 'unclassified_failure'
GPU_MEMORY_PREFIXES = (
    'cuda out of memory',
    'cuda error: out of memory',
    'hip out of memory',
    'hip error: out of memory',
    'torch.cuda.outofmemoryerror: cuda out of memory',
    'torch.outofmemoryerror: cuda out of memory',
    'torch.outofmemoryerror: hip out of memory',
)

# 대화 실행기가 기록하는 고정 오류만 사용자 안내로 변환한다.
CONVERSATION_FAILURE_MESSAGES = {
    'Hermes 모델이 준비 또는 사용 중이어서 작업을 시작하지 못했습니다. 준비와 기존 작업의 종료를 확인한 뒤 새 요청을 검토하세요.':
        '모델이 준비 또는 사용 중이어서 작업을 시작하지 못했습니다. 준비 또는 기존 작업이 끝난 뒤 다시 요청하세요.',
    '공용 회귀 실행기가 변경되어 독립 검증을 실행할 수 없습니다.':
        '공용 회귀 실행기가 변경되어 독립 검증을 실행하지 못했습니다.',
    '최종 독립 회귀 검증에 실패했습니다. verification.log를 확인하세요.':
        '작업의 최종 독립 검증에 실패했습니다. 작업 상세에서 검증 결과를 확인하세요.',
}


def observe_hermes_failure_reason(current_status_value, current_error_value):
    if current_status_value != WORKER_FAILED_STATE or not isinstance(current_error_value, str):
        return {}
    if current_error_value.startswith(HOST_MEMORY_GUARD_PREFIX):
        return {'failure_code': HOST_MEMORY_GUARD_CODE, 'failure_reason': '시스템 메모리 보호로 작업이 중단됐습니다. 메모리 여유를 확인한 후 다시 요청하세요.'}
    if current_error_value.startswith(HOST_MEMORY_MONITOR_PREFIX):
        return {'failure_code': HOST_MEMORY_MONITOR_FAILED_CODE, 'failure_reason': '시스템 메모리를 감시할 수 없어 작업이 중단됐습니다. 관리도구의 상세 기록을 확인하세요.'}
    current_error_text=current_error_value.casefold()
    if current_error_text.startswith(GPU_MEMORY_PREFIXES):
        return {'failure_code':GPU_OUT_OF_MEMORY_CODE,'failure_reason':'GPU 메모리 부족으로 작업이 실패했습니다. 다른 GPU 작업과 메모리 상태를 확인한 뒤 재개를 검토하세요.'}
    return {}


def summarize_conversation_failure(current_status_record):
    """대화에는 확인된 사유만 표시하며 종료 코드는 원인과 구분한다."""
    if current_status_record.get('status') != WORKER_FAILED_STATE:
        return None
    current_error_value = current_status_record.get('error')
    current_failure_record = observe_hermes_failure_reason(WORKER_FAILED_STATE, current_error_value)
    if current_failure_record:
        return current_failure_record['failure_reason']
    if isinstance(current_error_value, str) and current_error_value in CONVERSATION_FAILURE_MESSAGES:
        return CONVERSATION_FAILURE_MESSAGES[current_error_value]
    current_exit_code = current_status_record.get('exit_code')
    if type(current_exit_code) is int and current_exit_code != 0:
        return f'종료 코드: {current_exit_code}. 구체적인 실패 원인은 확인되지 않았습니다.'
    return None


def observe_hermes_generator_failure(current_status_value, current_error_value):
    """검증된 원인만 분류하고 미분류 실패는 원 서비스 확인을 안내한다."""
    current_failure_record = observe_hermes_failure_reason(current_status_value, current_error_value)
    if current_failure_record or current_status_value != WORKER_FAILED_STATE:
        return current_failure_record
    return {'failure_code':UNCLASSIFIED_FAILURE_CODE, 'failure_reason':'실패 원인을 확인하지 못했습니다. 원 서비스의 작업 상태와 상세 로그를 확인하세요.'}
