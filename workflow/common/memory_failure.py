"""기존 GPU 대기열의 RAM 보호 오류를 공용 실패 코드로 변환한다."""

# 이전 GPU 큐에는 메모리 보호 오류를 구분하는 별도 코드가 없다.
HOST_MEMORY_GUARD_PREFIX = '시스템 RAM 보호:'
HOST_MEMORY_MONITOR_PREFIX = '시스템 RAM 감시 실패:'
MEMORY_GUARD_ERROR_PREFIXES = (HOST_MEMORY_GUARD_PREFIX, HOST_MEMORY_MONITOR_PREFIX)

HOST_MEMORY_GUARD_CODE = 'host_memory_guard'
HOST_MEMORY_MONITOR_FAILED_CODE = 'host_memory_monitor_failed'


def host_memory_failure_code(error):
    if not isinstance(error, str):
        return None
    if error.startswith(HOST_MEMORY_GUARD_PREFIX):
        return HOST_MEMORY_GUARD_CODE
    if error.startswith(HOST_MEMORY_MONITOR_PREFIX):
        return HOST_MEMORY_MONITOR_FAILED_CODE
    return None
